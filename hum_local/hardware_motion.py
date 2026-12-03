"""Record both live channels with one host clock during a disposable brush trial."""

from dataclasses import asdict
from datetime import timedelta
from time import monotonic

from bleak.exc import BleakError

from .labels import emit
from .live_capture import capture_live, host_clock_anchor
from .motor import MotorCoach
from .protocol import characteristic
from .sensors import read_scale_factors


async def observe_with_motion(client, directory, hand, seconds, session, summary):
    """Save motor status and raw IMU packets before the history probe reconnects."""
    try:
        scales = await read_scale_factors(client)
    except (BleakError, OSError, ValueError) as error:
        scales = None
        summary["scales_unavailable"] = str(error) or type(error).__name__

    with (
        (directory / "motor.jsonl").open("x", encoding="utf-8", buffering=1) as motor_log,
        (directory / "motion.jsonl").open("x", encoding="utf-8", buffering=1) as motion_log,
    ):
        origin, utc_origin, half_width = host_clock_anchor(monotonic)
        summary.update(clock_origin_utc=utc_origin.isoformat(), clock_anchor_half_width_s=half_width)
        coach = MotorCoach()
        channels = set()
        motor_on = False
        previous_sample = None
        last_motor_time = 0.0

        def timestamp(elapsed):
            return (utc_origin + timedelta(seconds=elapsed)).isoformat(timespec="microseconds")

        def send_motor(event, elapsed, **fields):
            row = dict(event=event, profile="trial", utc=timestamp(elapsed), elapsed_s=elapsed, **fields)
            emit(motor_log, **row)
            session(row)

        def coach_events(elapsed, events):
            for event in events:
                send_motor("coach", elapsed, **asdict(event))

        def motor(elapsed, status, packet):
            nonlocal motor_on, previous_sample, last_motor_time
            send_motor("packet", elapsed, uuid=characteristic(4, 2), hex=packet.hex())
            session.check_motor_state(status)
            if motor_on != status.motor_on:
                previous_sample = None
            motor_on = status.motor_on
            last_motor_time = elapsed
            coach_events(elapsed, coach.update(status, elapsed))

        def imu(elapsed, sample, packet):
            nonlocal previous_sample
            row = dict(profile="trial", utc=timestamp(elapsed), elapsed_s=elapsed, hex=packet.hex())
            if sample is None:
                summary["unknown_packets"] += 1
                previous_sample = None
            else:
                row.update(asdict(sample))
                summary["valid_samples"] += 1
                if motor_on and session.start is not None and session.end is None:
                    summary["motor_on_samples"] += 1
                    summary.setdefault("first_motor_on_sample_s", elapsed)
                    summary["last_motor_on_sample_s"] = elapsed
                    if previous_sample is not None:
                        last_elapsed, last_tick = previous_sample
                        if elapsed - last_elapsed > 0.25 or sample.tick != (last_tick + 1) % 65536:
                            summary["motor_on_discontinuities"] += 1
                    previous_sample = elapsed, sample.tick
            emit(motion_log, **row)

        def status(elapsed, channel, state, detail):
            nonlocal last_motor_time
            send_motor("capture_status", elapsed, channel=channel, state=state, detail=detail)
            if (channel, state) in {("motor", "subscribed"), ("imu", "enabled")}:
                channels.add(channel)
            if state == "cleanup_failed":
                summary["cleanup_errors"].append({"channel": channel, "detail": detail})
            if channel == "imu" and state == "stream_disable":
                summary["stream_disable"] = detail
            if channel == "capture" and state == "ready":
                if channels == {"motor", "imu"}:
                    send_motor("begin", elapsed, channels=sorted(channels))
                else:
                    session.problem = "The paired trial needs both motor notifications and the raw IMU stream."
                    session.stop.set()
            elif channel == "capture" and state == "disconnected":
                last_motor_time = elapsed
                coach_events(elapsed, coach.disconnect(elapsed))
            elif channel == "capture" and state == "ended":
                summary["end_reason"] = detail

        def tick(elapsed):
            nonlocal last_motor_time
            last_motor_time = elapsed
            coach_events(elapsed, coach.tick(elapsed))

        if scales is not None:
            emit(motion_log, event="sensor_scales", profile="trial", hand=hand, factors=asdict(scales))
        try:
            await capture_live(client, seconds=seconds, right_handed=hand == "right", origin=origin,
                               on_motor=motor, on_imu=imu, on_status=status, on_tick=tick, stop_event=session.stop)
        finally:
            coach_events(last_motor_time, coach.disconnect(last_motor_time))
