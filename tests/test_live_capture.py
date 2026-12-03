import asyncio
import struct
import unittest
from time import monotonic
from types import SimpleNamespace

from hum_local.live_capture import capture_live
from hum_local.motor import MotorStatus
from hum_local.protocol import characteristic


MOTOR = characteristic(4, 2)
RAW = characteristic(1, 1)
CONTROL = characteristic(1, 4)


class Brush:
    def __init__(self):
        self.is_connected = True
        self.channels = {uuid: SimpleNamespace(uuid=uuid, properties=props) for uuid, props in (
            (MOTOR, ["indicate"]), (RAW, ["notify"]), (CONTROL, ["write-without-response"]))}
        self.services = SimpleNamespace(get_characteristic=self.channels.get)
        self.operations = []
        self.listeners = {}
        self.block_enable = False
        self.block_disable = False
        self.enabling = asyncio.Event()

    async def start_notify(self, target, callback):
        self.operations.append(("subscribe", target.uuid))
        self.listeners[target.uuid] = callback

    async def stop_notify(self, target):
        self.operations.append(("unsubscribe", target.uuid))
        self.listeners.pop(target.uuid, None)

    async def write_gatt_char(self, target, payload, *, response):
        self.operations.append(("write", target.uuid, payload, response))
        if payload[0]:
            self.enabling.set()
        if (payload[0] and self.block_enable) or (not payload[0] and self.block_disable):
            await asyncio.Event().wait()

    def notify(self, uuid, value):
        self.listeners[uuid](self.channels[uuid], value)


class LiveCaptureTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.brush = Brush()
        self.events = []
        self.ready = asyncio.Event()
        self.stop = asyncio.Event()
        self.origin = monotonic() - 3

    def status(self, elapsed, channel, state, detail):
        self.events.append((elapsed, channel, state, detail))
        if channel == "capture" and state == "ready":
            self.ready.set()

    def run_capture(self, **overrides):
        options = dict(seconds=2, right_handed=True, on_status=self.status,
                       on_motor=lambda *args: self.events.append((args[0], "motor_packet", *args[1:])),
                       on_imu=lambda *args: self.events.append((args[0], "imu_packet", *args[1:])),
                       on_tick=lambda t: self.events.append((t, "tick")), stop_event=self.stop,
                       origin=self.origin, io_timeout=0.1)
        options.update(overrides)
        return asyncio.create_task(capture_live(self.brush, **options))

    async def test_both_streams_share_clock_and_preserve_unknown_or_off_motion(self):
        capture = self.run_capture()
        await asyncio.wait_for(self.ready.wait(), 1)
        wire = bytearray(struct.pack("<H9h", 65535, 1, 2, 3, -4, 5, 6, 7, 8, 9))
        self.brush.notify(RAW, wire)
        wire[0] = 0
        self.brush.notify(MOTOR, b"\x22\x01\x00")   # Unrelated device parameter reply.
        self.brush.notify(MOTOR, b"\x21\x01\x01")
        self.brush.notify(MOTOR, b"\x21\x01\x00")
        self.brush.notify(RAW, b"cut")
        self.brush.notify(RAW, bytes(20))          # The raw device tick can wrap at 65536.
        late_callback = self.brush.listeners[RAW]
        self.stop.set()
        await asyncio.wait_for(capture, 1)
        late_callback(self.brush.channels[RAW], bytes(20))
        self.assertEqual(self.brush.operations, [
            ("subscribe", MOTOR), ("subscribe", RAW), ("write", CONTROL, b"\x01\x00\x32\x01", False),
            ("write", CONTROL, b"\x00\x00\x32\x01", False), ("unsubscribe", RAW), ("unsubscribe", MOTOR)])
        imu = [entry for entry in self.events if entry[1] == "imu_packet"]
        self.assertEqual([entry[2].tick if entry[2] else None for entry in imu], [65535, None, 0])
        self.assertEqual(imu[0][2].gyro, (-4, 5, 6))
        self.assertEqual(imu[0][3][:2], b"\xff\xff")
        self.assertEqual(imu[1][3], b"cut")
        motor = [entry for entry in self.events if entry[1] == "motor_packet"]
        self.assertEqual([entry[2] for entry in motor], [MotorStatus(True, True), MotorStatus(True, False)])
        times = [entry[0] for entry in self.events]
        self.assertGreaterEqual(times[0], 3.0)
        self.assertEqual(times, sorted(times))
        self.assertEqual(self.events[-1][1:], ("capture", "ended", "stopped"))

    async def test_missing_motor_can_still_capture_imu_and_left_hand_write_response(self):
        del self.brush.channels[MOTOR]
        self.brush.channels[CONTROL].properties = ["write"]
        capture = self.run_capture(right_handed=False)
        await asyncio.wait_for(self.ready.wait(), 1)
        self.brush.notify(RAW, bytes(20))
        self.stop.set()
        await capture
        self.assertIn(("write", CONTROL, b"\x01\x00\x32\x00", True), self.brush.operations)
        self.assertTrue(any(event[1:3] == ("motor", "unavailable") for event in self.events))
        self.assertTrue(any(event[1:] == ("capture", "ready", "imu") for event in self.events))

    async def test_partial_imu_enable_timeout_rolls_back_and_preserves_motor(self):
        self.brush.block_enable = True
        capture = self.run_capture(io_timeout=0.02)
        await asyncio.wait_for(self.ready.wait(), 1)
        self.assertNotIn(RAW, self.brush.listeners)
        self.brush.notify(MOTOR, b"\x21\x00\x00")
        self.stop.set()
        await capture
        self.assertTrue(any(event[1:] == ("capture", "ready", "motor") for event in self.events))
        self.assertIn(("write", CONTROL, b"\x00\x00\x32\x01", False), self.brush.operations)
        self.assertIn(("unsubscribe", MOTOR), self.brush.operations)

    async def test_cancel_during_enable_bounds_cleanup_and_releases_both_notifications(self):
        self.brush.block_enable = self.brush.block_disable = True
        capture = self.run_capture(io_timeout=0.05)
        await asyncio.wait_for(self.brush.enabling.wait(), 1)
        capture.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(capture, 1)
        self.assertEqual(self.brush.listeners, {})
        self.assertTrue(any(event[1:3] == ("imu", "cleanup_failed") for event in self.events))
        self.assertEqual(self.events[-1][1:], ("capture", "ended", "cancelled"))

    async def test_callback_error_reaches_consumer_and_cleans_up(self):
        def disk_full(*args):
            raise OSError("example full disk")
        capture = self.run_capture(on_imu=disk_full)
        await asyncio.wait_for(self.ready.wait(), 1)
        self.brush.notify(RAW, bytes(20))
        with self.assertRaisesRegex(OSError, "full disk"):
            await asyncio.wait_for(capture, 1)
        self.assertEqual(self.brush.listeners, {})
        self.assertEqual(self.events[-1][1:], ("capture", "ended", "failed"))

    async def test_link_loss_does_not_send_cleanup_to_disconnected_handle(self):
        capture = self.run_capture()
        await asyncio.wait_for(self.ready.wait(), 1)
        self.brush.is_connected = False
        await asyncio.wait_for(capture, 1)
        self.assertEqual([event[2] for event in self.events if event[1] == "capture"],
                         ["ready", "disconnected", "ended"])
        self.assertEqual(self.events[-1][3], "disconnected")
        self.assertEqual(len(self.brush.operations), 3)

    async def test_unavailable_channels_fail_and_preset_stop_avoids_setup(self):
        self.brush.channels.clear()
        with self.assertRaisesRegex(ValueError, "Neither"):
            await self.run_capture()
        self.assertEqual(self.events[-1][1:], ("capture", "ended", "failed"))
        self.stop.set()
        await self.run_capture()
        self.assertEqual(self.events[-1][1:], ("capture", "ended", "stopped"))
        self.assertFalse(self.brush.operations)
