"""Capture motor notifications and the raw 50 Hz sensor stream on one connected handle."""

import asyncio
from contextlib import AsyncExitStack
from datetime import datetime, timezone
from math import isfinite, isnan
from time import monotonic

from .motor import decode_motor_status
from .protocol import characteristic
from .sensors import decode_raw, raw_stream_command


def host_clock_anchor(clock=monotonic, utc_now=None) -> tuple[float, datetime, float]:
    """Bracket one host UTC reading and return its monotonic midpoint and half-width in seconds."""
    before = clock()
    stamp = datetime.now(timezone.utc) if utc_now is None else utc_now()
    after = clock()
    width = after - before
    if not isfinite(before) or not isfinite(width) or width < 0:
        raise ValueError("The monotonic readings must be finite and ordered.")
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("The wall-clock reading must be timezone-aware.")
    half_width = width / 2
    return before + half_width, stamp.astimezone(timezone.utc), half_width


async def capture_live(client, *, seconds, right_handed, on_motor, on_imu, on_status,
                       on_tick=None, origin=None, io_timeout=5.0, stop_event=None):
    """Deliver synchronous callbacks on the BLE event loop, with host arrival time in seconds.

    on_motor(elapsed, MotorStatus, bytes) receives recognized motor notifications.
    on_imu(elapsed, ImuSample | None, bytes) receives every raw packet, even when the
    motor is off or its state is unknown. None marks an undecodable packet.
    on_status(elapsed, channel, state, detail) reports motor/imu setup, first data,
    failures and capture lifecycle. on_tick(elapsed) is optional. origin uses the
    time.monotonic() clock and defaults to entry. seconds counts from ready.

    Own the two notification subscriptions exclusively until this function returns.
    Run parameter queries (such as reading calibration) before starting capture.
    A missing channel permits a partial capture. Losing both during setup raises
    ValueError. Link loss is reported via status. An asyncio.Event or cancellation
    can stop an open-ended capture. BLE operations each get an io_timeout budget.
    """
    if isnan(seconds) or seconds <= 0 or not isfinite(io_timeout) or io_timeout <= 0:
        raise ValueError("Specify a positive duration and a finite positive BLE timeout.")
    origin = monotonic() if origin is None else origin
    if not isfinite(origin):
        raise ValueError("The monotonic time origin must be finite.")
    callback_failure = asyncio.get_running_loop().create_future()
    listening = set()
    received = set()

    def deliver(callback, *values):
        try:
            callback(*values)
        except Exception as error:
            # A synchronous Bleak callback cannot propagate through an awaiting task.
            if not callback_failure.done():
                callback_failure.set_result(error)

    def status(channel, state, detail=""):
        deliver(on_status, monotonic() - origin, channel, state, detail)

    def first_packet(channel, elapsed):
        if channel not in received:
            received.add(channel)
            deliver(on_status, elapsed, channel, "receiving", "First valid notification")

    def motor_packet(_, value):
        if "motor" not in listening or callback_failure.done():
            return
        elapsed = monotonic() - origin
        packet = bytes(value)
        motor = decode_motor_status(packet)
        if motor is not None:
            first_packet("motor", elapsed)
            deliver(on_motor, elapsed, motor, packet)

    def imu_packet(_, value):
        if "imu" not in listening or callback_failure.done():
            return
        elapsed = monotonic() - origin
        packet = bytes(value)
        try:
            sample = decode_raw(packet)
        except ValueError:
            sample = None
        else:
            first_packet("imu", elapsed)
        deliver(on_imu, elapsed, sample, packet)

    async def bounded(action, *args, **kwargs):
        async with asyncio.timeout(io_timeout):
            return await action(*args, **kwargs)

    async def cleanup(channel, action, *args, **kwargs):
        if not client.is_connected:
            return False
        try:
            await bounded(action, *args, **kwargs)
        except Exception as error:
            status(channel, "cleanup_failed", f"{action.__name__}: {error!r}")
            return False
        return True

    async def disable_raw(target, packet, *, response):
        written = await cleanup("imu", client.write_gatt_char, target, packet, response=response)
        if not written:
            status("imu", "stream_disable", "unconfirmed")
        else:
            status("imu", "stream_disable", "write_acknowledged" if response else "write_sent")

    motor = client.services.get_characteristic(characteristic(4, 2))
    raw = client.services.get_characteristic(characteristic(1, 1))
    control = client.services.get_characteristic(characteristic(1, 4))
    notify = {"notify", "indicate"}
    writable = {"write", "write-without-response"}
    reason = "failed"
    try:
        async with AsyncExitStack() as resources:
            try:
                for channel, target, receive in (("motor", motor, motor_packet), ("imu", raw, imu_packet)):
                    if stop_event is not None and stop_event.is_set():
                        break
                    if not client.is_connected:
                        break
                    if target is None or not notify.intersection(target.properties):
                        status(channel, "unavailable", "Notification characteristic unavailable")
                        continue
                    if channel == "imu" and (control is None or not writable.intersection(control.properties)):
                        status(channel, "unavailable", "Sensor stream control unavailable")
                        continue
                    subscriptions = await resources.enter_async_context(AsyncExitStack())
                    # Registration or enable may reach the handle even if the host times out.
                    subscriptions.push_async_callback(cleanup, channel, client.stop_notify, target)
                    listening.add(channel)
                    try:
                        await bounded(client.start_notify, target, receive)
                        if channel == "imu":
                            response = "write" in control.properties
                            stop = raw_stream_command(enabled=False, right_handed=right_handed)
                            subscriptions.push_async_callback(disable_raw, control, stop, response=response)
                            start = raw_stream_command(enabled=True, right_handed=right_handed)
                            await bounded(client.write_gatt_char, control, start, response=response)
                    except Exception as error:
                        listening.discard(channel)
                        status(channel, "unavailable", repr(error))
                        await subscriptions.aclose()
                    else:
                        status(channel, "subscribed" if channel == "motor" else "enabled")
                    if callback_failure.done():
                        raise callback_failure.result()

                if client.is_connected and not (stop_event is not None and stop_event.is_set()):
                    if not listening:
                        raise ValueError("Neither the motor nor the raw IMU channel is available.")
                    status("capture", "ready", ", ".join(sorted(listening)))
                deadline = monotonic() + seconds
                while client.is_connected:
                    if callback_failure.done():
                        raise callback_failure.result()
                    if stop_event is not None and stop_event.is_set():
                        reason = "stopped"
                        break
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        reason = "duration"
                        break
                    if on_tick is not None:
                        deliver(on_tick, monotonic() - origin)
                    await asyncio.wait((callback_failure,), timeout=min(0.1, remaining))
                else:
                    reason = "disconnected"
                    status("capture", "disconnected")
            finally:
                listening.clear()
    except asyncio.CancelledError:
        reason = "cancelled"
        raise
    finally:
        listening.clear()
        status("capture", "ended", reason)
    if callback_failure.done():
        raise callback_failure.result()
