from dataclasses import asdict
from unittest import SkipTest, TestCase
from unittest.mock import Mock, call, patch

try:
    from hum_local import coach
except ModuleNotFoundError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    raise SkipTest("Tk is not installed") from exc

from hum_local import motor


class GardenCoachIntegration(TestCase):
    def setUp(self):
        try:
            self.root = coach.tk.Tk()
        except coach.tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()

    def test_garden_follows_motor_active_time_and_resets_for_next_session(self):
        now = 1000.0
        driver = motor.MotorCoach()

        with patch.object(coach, "monotonic", side_effect=lambda: now):
            window = coach.CoachWindow(self.root, demo=False, garden=True)
            self.assertIsNotNone(window.garden)
            window.receive(dict(event="begin"))

            def advance(when, packet=None):
                nonlocal now
                now = when
                if packet is None:
                    events = driver.tick(now)
                else:
                    status = motor.decode_motor_status(bytes.fromhex(packet))
                    events = driver.update(status, now)
                for event in events:
                    window.receive(dict(event="coach", **asdict(event)))
                window.refresh()

            def assert_progress(*progress):
                self.assertEqual(window.garden.progress, progress)

            assert_progress(0, 0, 0, 0)
            advance(1000, "210101")
            self.assertIn(motor.QUADRANTS[0].lower(), window.heading.get().lower())
            advance(1015)
            assert_progress(0.5, 0, 0, 0)

            advance(1015, "210100")
            advance(1065)
            assert_progress(0.5, 0, 0, 0)
            self.assertEqual(window.clock.get(), "0:15")

            advance(1065, "210101")
            advance(1080)
            assert_progress(1, 0, 0, 0)
            self.assertIn(motor.QUADRANTS[1].lower(), window.heading.get().lower())
            advance(1095)
            assert_progress(1, 0.5, 0, 0)

            advance(1110)
            self.assertIn(motor.QUADRANTS[2].lower(), window.heading.get().lower())
            advance(1140)
            self.assertIn(motor.QUADRANTS[3].lower(), window.heading.get().lower())
            advance(1170)
            assert_progress(1, 1, 1, 1)
            advance(1171, "210000")
            assert_progress(1, 1, 1, 1)

            advance(1200, "210101")
            assert_progress(0, 0, 0, 0)
            self.assertEqual(window.clock.get(), "0:00")
            advance(1206)
            assert_progress(0.2, 0, 0, 0)

    def test_standard_coach_keeps_its_existing_quadrant_widgets(self):
        window = coach.CoachWindow(self.root, demo=False)
        self.assertIsNone(window.garden)
        self.assertEqual(set(window.cells), set(motor.QUADRANTS))

    def test_spoken_cues_follow_observed_events_in_both_views(self):
        for garden in (False, True):
            with self.subTest(garden=garden):
                self.assert_spoken_cues(garden)

    def assert_spoken_cues(self, garden):
        player = Mock()
        player.poll.return_value = None
        with patch.object(coach, "WindowsSpeech", return_value=player), patch.object(coach, "platform", "win32"):
            window = coach.CoachWindow(self.root, demo=False, garden=garden)
        driver = motor.MotorCoach()
        on = motor.MotorStatus(True, True)
        paused = motor.MotorStatus(True, False)
        off = motor.MotorStatus(False, False)

        def send(events):
            for event in events:
                window.receive(dict(event="coach", **asdict(event)))

        send(driver.update(on, 0))
        window.receive(dict(event="begin"))  # A notification may arrive before listener readiness.
        self.assertEqual(player.mock_calls, [])
        window.spoken_cues.set(True)
        window.toggle_speech()
        player.start.assert_called_once_with()
        player.say.assert_called_once_with("Brush your upper right.")

        send(driver.update(paused, 10))
        player.stop.assert_called_once_with()
        send(driver.update(on, 20))
        self.assertEqual(window.heading.get(), "Brush your upper right")
        send(driver.update(paused, 40))  # Exact next boundary, before any periodic tick.
        send(driver.tick(160))
        player.say.assert_called_once()
        self.assertEqual(window.heading.get(), "Paused")
        send(driver.update(on, 160))
        send(driver.tick(190))
        send(driver.tick(220))
        send(driver.update(off, 250))  # Reaches the target on the same packet as the stop.
        self.assertEqual(player.say.call_args_list, [call("Brush your upper right."), call("Brush your upper left."),
                          call("Brush your lower left."), call("Brush your lower right."), call("Two minutes complete!")])
        self.assertEqual(player.stop.call_count, 2)  # Completion stays audible after a normal stop.

        send(driver.update(on, 260))
        send(driver.disconnect(381))  # No completion cue from an interrupted observation.
        self.assertEqual(player.say.call_count, 6)
        self.assertEqual(player.stop.call_count, 4)
        window.receive(dict(event="end", connected=False))
        window.reset("Connecting…")
        self.assertEqual(player.stop.call_count, 6)
        send(driver.update(on, 400))
        self.assertEqual(player.say.call_args, call("Brush your upper right."))
        window.spoken_cues.set(False)
        window.toggle_speech()
        send(driver.tick(430))
        self.assertEqual(player.say.call_count, 7)

    def test_speech_failure_leaves_visual_guidance_available(self):
        player = Mock()
        player.poll.return_value = "Windows speech is unavailable."
        with patch.object(coach, "WindowsSpeech", return_value=player), patch.object(coach, "platform", "win32"):
            window = coach.CoachWindow(self.root, demo=False, speak=True)
        driver = motor.MotorCoach()
        for event in driver.update(motor.MotorStatus(True, True), 0):
            window.receive(dict(event="coach", **asdict(event)))
        self.assertFalse(window.spoken_cues.get())
        self.assertEqual(window.speech_status.get(), "Windows speech is unavailable.")
        self.assertEqual(window.heading.get(), "Brush your upper right")
