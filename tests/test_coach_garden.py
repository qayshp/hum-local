from dataclasses import asdict
from unittest import SkipTest, TestCase
from unittest.mock import patch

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
