"""Estimate handle orientation from 50 Hz motion, independently of any prompt.

Roll and pitch use gravity as a reference. Yaw is relative to the initial pose
and can drift. None of these angles identifies a tooth surface on its own.
"""

from dataclasses import dataclass
from math import asin, atan2, cos, degrees, hypot, radians, sin

from .sensors import ImuSample


WINDOW_SAMPLES = 25
_SEED_SAMPLES = 15
_HZ = 50


@dataclass(frozen=True, slots=True)
class OrientationWindow:
    """Mean Euler angles in degrees over 25 consecutive ticks, endpoints inclusive."""

    first_tick: int
    last_tick: int
    roll: float
    pitch: float
    yaw: float


def _wrap(angle):
    return (angle + 180) % 360 - 180


def _initial_pose(samples, accel_scale):
    # Seed tilt with the mean gravity vector. There is no heading reference.
    a, b, c = (sum(s.accel[i] for s in samples[:_SEED_SAMPLES]) * accel_scale / _SEED_SAMPLES
               for i in range(3))
    if not hypot(a, b, c):
        return None
    r = atan2(b, c) / 2
    p = -atan2(a, hypot(b, c)) / 2
    return cos(r) * cos(p), sin(r) * cos(p), cos(r) * sin(p), -sin(r) * sin(p)


def _euler(q):
    w, x, y, z = q
    tilt = 2 * (w * y - x * z)
    if abs(tilt) >= 1:
        # At vertical pitch, roll and yaw share an axis. Choose zero yaw.
        return _wrap(degrees(2 * atan2(x, w))), (90.0 if tilt > 0 else -90.0), 0.0
    roll = atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    yaw = atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return degrees(roll), degrees(asin(tilt)), degrees(yaw)


class LiveOrientation:
    """Streaming Mahony filter for HE1 packets with positive sensitivity factors.

    Supply the handle's acceleration and gyroscope factors in mg/count and
    millidegrees/s per count. Call reset() at session or connection boundaries
    and when intentionally dropping paused motion. No magnetometer is used.
    """

    def __init__(self, accel_scale: float, gyro_scale: float):
        if any(type(scale) not in (int, float) or not 0 < scale <= 1000
               for scale in (accel_scale, gyro_scale)):
            raise ValueError("Invalid acceleration or gyroscope scale.")
        self._accel_scale = accel_scale
        self._gyro_scale = radians(gyro_scale / 1000)
        self.reset()

    def reset(self) -> None:
        """Discard both the partial window and the continuous filter state."""
        self._samples: list[ImuSample] = []
        self._last_tick = None
        self._pose = None
        self._integral = (0.0, 0.0, 0.0)

    def add(self, sample: ImuSample) -> OrientationWindow | None:
        """Emit one estimate per complete window once gravity can seed tilt.

        A gap, duplicate or backward tick starts a new run at this sample.
        Normal 16-bit wrap preserves the filter. Never fill missing packets.
        """
        if (type(sample.tick) is not int or not 0 <= sample.tick <= 65535
                or any(len(axes) != 3 or any(type(v) is not int or not -32768 <= v <= 32767 for v in axes)
                       for axes in (sample.accel, sample.gyro))):
            self.reset()
            raise ValueError("Expected a 16-bit tick and signed 16-bit IMU counts.")
        if self._last_tick is not None and sample.tick != (self._last_tick + 1) % 65536:
            self.reset()
        self._last_tick = sample.tick
        self._samples.append(sample)
        if len(self._samples) < WINDOW_SAMPLES:
            return None
        samples, self._samples = self._samples, []
        if self._pose is None:
            self._pose = _initial_pose(samples, self._accel_scale)
            if self._pose is None:
                return None

        # Unwrap each axis within this window before averaging across ±180°.
        previous = None
        totals = [0.0, 0.0, 0.0]
        for packet in samples:
            angles = self._update(packet)
            if previous is not None:
                angles = tuple(old + _wrap(new - old) for old, new in zip(previous, angles))
            for i, angle in enumerate(angles):
                totals[i] += angle
            previous = angles
        roll, pitch, yaw = (value / WINDOW_SAMPLES for value in totals)
        return OrientationWindow(samples[0].tick, sample.tick, _wrap(roll), pitch, _wrap(yaw))

    def _update(self, sample):
        w, x, y, z = self._pose
        rate = tuple(value * self._gyro_scale for value in sample.gyro)
        magnitude = hypot(*sample.accel)
        if magnitude:
            # Mahony feedback uses measured gravity crossed with half the
            # predicted gravity vector. The common acceleration scale cancels.
            a, b, c = (value / magnitude for value in sample.accel)
            u, v, t = x * z - w * y, w * x + y * z, w * w + z * z - 0.5
            error = (b * t - c * v, c * u - a * t, a * v - b * u)
            # Proportional gain 1 and integral gain 0.1 for the half error.
            self._integral = tuple(i + 0.1 * e / _HZ for i, e in zip(self._integral, error))
            rate = tuple(g + i + e for g, i, e in zip(rate, self._integral, error))

        # Integrate q' = q * (0, angular velocity) / 2 and restore unit length.
        dx, dy, dz = (g / (2 * _HZ) for g in rate)
        updated = (w - x * dx - y * dy - z * dz,
                   x + w * dx + y * dz - z * dy,
                   y + w * dy + z * dx - x * dz,
                   z + w * dz + x * dy - y * dx)
        norm = hypot(*updated)
        self._pose = tuple(value / norm for value in updated)
        return _euler(self._pose)
