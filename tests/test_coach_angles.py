"""HE1 angle practice with invented packets, a disposable roster and no radio."""

import asyncio
from contextlib import asynccontextmanager, redirect_stderr
from io import StringIO
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, SkipTest
from unittest.mock import AsyncMock, Mock, patch

from hum_local.angle_guidance import AngleGuide
from hum_local.coach_angles import AngleSession, demo_angles, watch_angles
from hum_local.motor import MotorStatus
from hum_local.protocol import Advertisement, characteristic


MOTOR = characteristic(4, 2)
RAW = characteristic(1, 1)
CONTROL = characteristic(1, 4)
ON = MotorStatus(True, True)
PAUSE = MotorStatus(True, False)
END = MotorStatus(False, False)


class FakeBrush:
    def __init__(self):
        self.is_connected = True
        self.channels = {uuid: SimpleNamespace(uuid=uuid, properties=props) for uuid, props in (
            (MOTOR, ["notify", "write"]), (RAW, ["notify"]), (CONTROL, ["write"]))}
        self.services = SimpleNamespace(get_characteristic=self.channels.get)
        self.listeners = {}
        self.writes = []
        self.reject = set()

    async def start_notify(self, channel, listener):
        self.listeners[channel.uuid] = listener

    async def stop_notify(self, channel):
        del self.listeners[channel.uuid]

    def send(self, channel, packet):
        self.listeners[channel](self.channels[channel], packet)

    async def write_gatt_char(self, channel, data, *, response):
        self.writes.append(data.hex())
        if data.hex() in self.reject:
            raise OSError("Synthetic failed control")
        if data == b"C":
            self.send(MOTOR, data + struct.pack("<3f", 0.488296, 61.037018, 1))
        elif data == b"0":
            self.send(MOTOR, data + b"Unit-1234")
        elif channel.uuid != CONTROL:
            raise AssertionError("Unexpected operation")


async def wait_for(predicate):
    async with asyncio.timeout(5):
        while not predicate():
            await asyncio.sleep(0.01)


class AnglePracticeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.brush = FakeBrush()
        self.changed = []
        self.show = lambda *cue: self.changed.append(cue)

    async def test_real_demo_pipeline_reaches_all_targets_and_withholds_still_feedback(self):
        with patch("hum_local.coach_angles.asyncio.sleep", new=AsyncMock()):
            await demo_angles(self.show)
        self.assertEqual(set(range(16)), {i for _, i, _ in self.changed if i is not None})
        self.assertEqual(self.changed[-1], (120000, None, "Two minutes complete!"))
        self.assertTrue({"fits", "check", "still"} <= {s for _, _, s in self.changed})
        self.assertFalse(any(s == "fits" for t, _, s in self.changed if t < 3000))
        self.assertTrue(all(index == t // 7500 for t, index, _ in self.changed[:-1]))

    def test_motor_gates_early_late_and_unavailable_motion(self):
        guide = Mock()
        guide.advance.return_value = "waiting"
        guide.feed.return_value = "fits"
        run = AngleSession(guide, self.show)
        run.update(1, motor=MotorStatus(False, True))
        run.motion(1.1, None, b"x")
        self.assertFalse(self.changed)
        run.update(2, motor=ON)
        run.motion(2.1, None, b"x")
        guide.feed.assert_not_called()
        run.status(2.2, "imu", "enabled", "")
        run.status(2.3, "capture", "ready", "")
        self.assertEqual(self.changed[-1], (0, 0, "waiting"))
        run.motion(2.5, None, b"x")
        self.assertEqual(self.changed[-1], (500, 0, "fits"))
        run.update(5, motor=PAUSE)
        run.motion(6, None, b"x")
        run.update(8)
        self.assertEqual(self.changed[-1], (3000, None, "Paused"))
        guide.reset.assert_called_once_with()
        run.update(10, motor=ON)
        run.update(14.499)
        self.assertEqual(self.changed[-1], (7499, 0, "waiting"))
        run.update(14.5)
        self.assertEqual(self.changed[-1], (7500, 1, "waiting"))
        run.update(15, motor=END)
        run.motion(16, None, b"x")
        self.assertEqual(self.changed[-1], (8000, None, "Brushing finished"))
        guide.feed.assert_called_once_with(b"x", 2500, "UpMolLeExt", True)
        self.assertTrue(run.stop.is_set())

    def test_real_guide_clears_fit_after_silence_pause_or_target_change(self):
        run = AngleSession(AngleGuide(0.488296, 61.037018), self.show)
        run.status(0, "imu", "enabled", "")
        run.update(0, motor=ON)

        def swing(start):
            # A small side-to-side rotation around gravity keeps roll and pitch at zero.
            for tick in range(25):
                gz = 325 if tick < 13 else -325
                packet = struct.pack("<H9h", tick, 0, 0, 2048, 0, 0, gz, 0, 0, 0)
                run.motion(start + tick / 50, None, packet)
            self.assertEqual(self.changed[-1][1:], (5, "fits"))

        swing(37.5)
        run.update(38.24)
        self.assertEqual(self.changed[-1][2], "waiting")
        swing(39)
        run.update(39.5, motor=PAUSE)
        run.update(40.5, motor=ON)
        self.assertEqual(self.changed[-1][2], "waiting")
        swing(45.5)
        run.update(46)
        self.assertEqual(self.changed[-1], (45000, 6, "waiting"))

    async def test_partial_enable_failure_keeps_timed_prompts_after_stream_cleanup(self):
        self.brush.reject.add("01003200")
        task = asyncio.create_task(watch_angles(self.brush, "left", self.show))
        await wait_for(lambda: self.changed)
        self.assertNotIn(RAW, self.brush.listeners)
        self.brush.send(MOTOR, bytes.fromhex("210101"))
        self.assertEqual(self.changed[-1][2], "timed")
        self.brush.send(MOTOR, bytes.fromhex("210000"))
        await asyncio.wait_for(task, 2)
        self.assertEqual(self.brush.writes, ["43", "01003200", "00003200"])
        self.assertFalse(self.brush.listeners)

    async def test_failed_enable_and_shutdown_warn_immediately_instead_of_practicing(self):
        self.brush.reject.update(("01003200", "00003200"))
        with self.assertRaisesRegex(RuntimeError, "shutdown unconfirmed"):
            await asyncio.wait_for(watch_angles(self.brush, "left", self.show), 2)
        self.assertEqual(self.brush.writes, ["43", "01003200", "00003200"])
        self.assertFalse(self.brush.listeners)
        self.assertFalse(self.changed)

    async def test_no_motor_aborts_before_starting_stream(self):
        start = self.brush.start_notify

        async def fail_second(channel, listener):
            await start(channel, listener)
            if self.brush.writes:
                raise OSError("Motor subscription lost")

        self.brush.start_notify = fail_second
        await asyncio.wait_for(watch_angles(self.brush, "right", self.show), 2)
        self.assertEqual(self.changed[-1][2], "Motor status unavailable")
        self.assertEqual(self.brush.writes, ["43"])
        self.assertFalse(self.brush.listeners)

    async def test_cancel_and_unconfirmed_shutdown(self):
        for reject in (False, True):
            self.brush = FakeBrush()
            self.changed.clear()
            if reject:
                self.brush.reject.add("00003201")
            task = asyncio.create_task(watch_angles(self.brush, "right", self.show))
            await wait_for(lambda: self.changed)
            task.cancel()
            with self.assertRaises(RuntimeError if reject else asyncio.CancelledError):
                await task
            self.assertEqual(self.brush.writes, ["43", "01003201", "00003201"])
            self.assertFalse(self.brush.listeners)

    async def test_link_loss_clears_feedback_and_stops_without_further_writes(self):
        task = asyncio.create_task(watch_angles(self.brush, "right", self.show))
        await wait_for(lambda: self.changed)
        self.brush.send(MOTOR, bytes.fromhex("210101"))
        self.brush.is_connected = False
        await asyncio.wait_for(task, 2)
        self.assertEqual(self.changed[-1][1:], (None, "Brush disconnected • Stream stop unconfirmed"))
        self.assertEqual(self.brush.writes, ["43", "01003201"])


class AngleWindowTests(IsolatedAsyncioTestCase):
    def setUp(self):
        try:
            from hum_local import coach
        except ModuleNotFoundError as exc:
            if exc.name in {"tkinter", "_tkinter"}:
                raise SkipTest("Tk is not installed") from exc
            raise
        self.coach = coach

    def test_disallow_log_or_speech_with_angle_practice(self):
        for args in (["--archive", "unused"], ["--identifier", "unused", "--out", "unused"], ["--speak"]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                self.coach.main(["--angles", "right", *args])

    async def test_select_from_family_coach_verify_handle_and_keep_session_private(self):
        coach = self.coach
        try:
            root = coach.tk.Tk()
        except coach.tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        root.withdraw()
        folder = Path(self.enterContext(TemporaryDirectory())) / "family"
        args = SimpleNamespace(demo=False, identifier=None, family=folder, archive=None, out=None, profile=None)
        brush = FakeBrush()
        device = SimpleNamespace(address="invented")
        roster = Mock()
        roster.person_for.return_value = "Invented"
        window = coach.CoachWindow(root, False, interactive=True, family_mode=True)
        rows = [(dict(name="Test", identifier=device.address), device)]

        @asynccontextmanager
        async def connect(_):
            yield brush

        with (
            patch.object(coach.tk, "Tk", return_value=root),
            patch.object(coach, "CoachWindow", return_value=window),
            patch.object(coach, "Family", return_value=roster),
            patch.object(coach, "discover_devices", AsyncMock(return_value=rows)),
            patch.object(coach.transport, "find_for_inventory", AsyncMock(
                return_value=(device, Advertisement(6, False, 0), None))) as find,
            patch.object(coach.device_info, "read_versions", AsyncMock(return_value=dict(mode="normal"))),
            patch.object(coach, "connect_device", connect),
        ):
            task = asyncio.create_task(coach.display(args))
            try:
                await wait_for(lambda: window.selector.cget("values") and window.selector.instate(["readonly"]))
                self.assertIsNone(window.angle_hand)
                window.selector.current(0)
                window.selector.event_generate("<<ComboboxSelected>>")
                window.mode_picker.current(2)
                window.mode_picker.event_generate("<<ComboboxSelected>>")
                await wait_for(lambda: window.angle_hand == "left")
                self.assertIn("No session saved", window.caption.cget("text"))
                window.connect_button.invoke()
                await wait_for(lambda: window.heading.get().startswith("Ready"))
                find.assert_awaited_once_with(device.address)
                roster.verify.assert_called_once_with(device.address, "Unit-1234")
                self.assertTrue(window.mode_picker.instate(["disabled"]))
                brush.send(MOTOR, bytes.fromhex("210101"))
                self.assertEqual(window.heading.get(), "Target 1 of 16 • 8 s left")
                self.assertEqual(window.target.get(), "Upper left molars, outer")
                brush.send(MOTOR, bytes.fromhex("210100"))
                self.assertEqual(window.heading.get(), "Paused")
                brush.send(MOTOR, bytes.fromhex("210000"))
                await wait_for(lambda: window.connect_button.cget("text") == "Connect")
                self.assertEqual(brush.writes, ["30", "43", "01003200", "00003200"])
                self.assertFalse(folder.exists())
                window.mode_picker.current(0)
                window.mode_picker.event_generate("<<ComboboxSelected>>")
                await wait_for(lambda: window.angle_hand is None)
                self.assertEqual(window.quadrants.winfo_manager(), "pack")
            finally:
                window.close()
                await task
