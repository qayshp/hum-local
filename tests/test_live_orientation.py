"""Synthetic handle poses and angular velocities, independent of a brush or APK."""

from math import atan, degrees, radians
import unittest

from hum_local.live_orientation import LiveOrientation, OrientationWindow
from hum_local.sensors import ImuSample


def packet(tick, accel=(0, 0, 1000), gyro=(0, 0, 0)):
    return ImuSample(tick % 65536, accel, gyro, (0, 0, 0))


def estimates(stream, start, count, **kwargs):
    return [window for tick in range(start, start + count)
            if (window := stream.add(packet(tick, **kwargs))) is not None]


class LiveOrientationTests(unittest.TestCase):
    def setUp(self):
        self.stream = LiveOrientation(accel_scale=1, gyro_scale=100)

    def test_nonoverlapping_windows_across_tick_wrap(self):
        self.assertEqual(estimates(self.stream, 65525, 74), [
            OrientationWindow(65525, 13, 0, 0, 0),
            OrientationWindow(14, 38, 0, 0, 0),
        ])

    def test_tilt_from_gravity(self):
        for gravity, roll, pitch in (
            ((0, 1000, 0), 90, 0),
            ((0, -1000, 0), -90, 0),
            ((1000, 0, 1000), 0, -45),
            ((-1000, 0, 1000), 0, 45),
            ((500, 300, 400), 36.86989765, -45),
        ):
            with self.subTest(gravity=gravity):
                self.stream.reset()
                window, = estimates(self.stream, 0, 25, accel=gravity)
                self.assertAlmostEqual(window.roll, roll)
                self.assertAlmostEqual(window.pitch, pitch)
                self.assertAlmostEqual(window.yaw, 0)

    def test_angular_velocity_and_continuous_yaw_through_wrap(self):
        # Constant 240 degrees/sec about gravity. A normalized quaternion
        # Euler step advances by 2 atan(rate * dt / 2) at each tick.
        step = degrees(2 * atan(radians(240) / 100))
        first, second = estimates(self.stream, 0, 50, gyro=(0, 0, 2400))
        self.assertAlmostEqual(first.yaw, 13 * step)
        self.assertAlmostEqual(second.yaw, 38 * step - 360)
        self.assertAlmostEqual(second.pitch, 0)
        self.assertAlmostEqual(second.roll, 0)

    def test_gravity_feedback_corrects_tilt(self):
        estimates(self.stream, 0, 25)
        windows = estimates(self.stream, 25, 200, accel=(0, 1000, 0))
        self.assertTrue(0 < windows[0].roll < windows[-1].roll < 90)

    def test_missing_gravity_before_and_after_initialization(self):
        self.assertEqual(estimates(self.stream, 0, 15, accel=(0, 0, 0)), [])
        self.assertEqual(estimates(self.stream, 15, 10), [])
        initial, = estimates(self.stream, 25, 25, accel=(0, 1000, 0))
        continued, = estimates(self.stream, 50, 25, accel=(0, 0, 0))
        self.assertAlmostEqual(initial.roll, 90)
        self.assertAlmostEqual(continued.roll, 90)

    def test_missing_duplicate_or_backward_tick_restarts_pose_and_window(self):
        for tick in (51, 49, 12):
            with self.subTest(tick=tick):
                self.stream.reset()
                estimates(self.stream, 1, 49, gyro=(0, 0, 2400))
                self.assertEqual(estimates(self.stream, tick, 24), [])
                self.assertEqual(self.stream.add(packet(tick + 24)), OrientationWindow(tick, tick + 24, 0, 0, 0))

    def test_explicit_reset_between_consecutive_samples(self):
        estimates(self.stream, 0, 49, accel=(0, 1000, 0))
        self.stream.reset()
        self.assertEqual(estimates(self.stream, 49, 25), [OrientationWindow(49, 73, 0, 0, 0)])

    def test_invalid_packets_discard_partial_state(self):
        for sample in (ImuSample(-1, (0, 0, 0), (0, 0, 0), (0, 0, 0)),
                       packet(24, accel=(0, 32768, 0)), packet(24, gyro=(0, 0, float("nan")))):
            estimates(self.stream, 0, 24)
            with self.assertRaises(ValueError):
                self.stream.add(sample)
            self.assertIsNone(self.stream.add(packet(24)))

    def test_invalid_scales(self):
        for value in (0, -1, 1001, True, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                LiveOrientation(value, 1)
            with self.assertRaises(ValueError):
                LiveOrientation(1, value)
