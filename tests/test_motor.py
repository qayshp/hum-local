import unittest

from hum_local.motor import CoachEvent, MotorCoach, MotorStatus, decode_motor_status


class MotorTests(unittest.TestCase):
    def test_status_layout_and_boolean_semantics(self):
        for value in (b"", b"\x21", b"\x21\x01", b"\x20\x01\x01"):
            self.assertIsNone(decode_motor_status(value))
        self.assertEqual(decode_motor_status(bytes.fromhex("21 01 00")), MotorStatus(True, False))
        self.assertEqual(decode_motor_status(bytes.fromhex("21 00 01")), MotorStatus(False, True))
        self.assertEqual(decode_motor_status(bytes.fromhex("21 7f 02 ff")), MotorStatus(True, True))

    def test_pause_resume_prompt_and_target(self):
        coach = MotorCoach()
        on, paused, off = MotorStatus(True, True), MotorStatus(True, False), MotorStatus(False, False)
        self.assertEqual(coach.update(paused, 1), [])
        self.assertEqual(coach.update(on, 2), [
            CoachEvent("started", 0), CoachEvent("prompt", 0, "Upper right")])
        self.assertEqual(coach.update(on, 12), [])
        self.assertEqual(coach.update(paused, 22), [CoachEvent("paused", 20)])
        self.assertEqual(coach.tick(100), [])
        self.assertEqual(coach.update(on, 102), [CoachEvent("resumed", 20)])
        self.assertEqual(coach.tick(112), [CoachEvent("prompt", 30, "Upper left")])
        self.assertEqual(coach.tick(172), [CoachEvent("prompt", 90, "Lower right")])
        self.assertEqual(coach.tick(202), [CoachEvent("target_reached", 120)])
        self.assertEqual(coach.update(off, 204), [CoachEvent("ended", 122)])
        self.assertEqual(coach.update(off, 205), [])

    def test_callback_can_cross_target_without_tick(self):
        coach = MotorCoach()
        coach.update(MotorStatus(True, True), 5)
        self.assertEqual(coach.update(MotorStatus(False, False), 126), [
            CoachEvent("target_reached", 121), CoachEvent("ended", 121)])

    def test_disconnect_marks_partial_and_does_not_charge_gap(self):
        coach = MotorCoach()
        coach.update(MotorStatus(True, True), 20)
        self.assertEqual(coach.disconnect(25), [CoachEvent("interrupted", 5)])
        self.assertEqual(coach.disconnect(26), [])
        self.assertEqual(coach.tick(200), [])
        self.assertEqual(coach.update(MotorStatus(True, True), 201)[0], CoachEvent("started", 0))
        self.assertEqual(coach.update(MotorStatus(True, False), 211), [CoachEvent("paused", 10)])
        self.assertEqual(coach.disconnect(214), [CoachEvent("interrupted", 10)])

    def test_invalid_clock_does_not_change_session(self):
        coach = MotorCoach()
        coach.update(MotorStatus(True, True), 5)
        for when in (float("nan"), float("inf"), 4.5):
            with self.assertRaises(ValueError):
                coach.tick(when)
        self.assertEqual(coach.update(MotorStatus(False, False), 25), [CoachEvent("ended", 20)])
