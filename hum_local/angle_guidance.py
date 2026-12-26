"""Compare a requested HE1 surface with handle tilt. No location or score."""

from math import ceil, floor, isfinite

from .angle_map import GUIDED_SEQUENCE, ROWS
from .live_orientation import LiveOrientation, WINDOW_SAMPLES
from .sensors import decode_raw


def _expand(row):
    values = []
    for pair in row.split():
        end, mask = (int(value, 16) for value in pair.split(":"))
        if not len(values) < end <= 180 or not 0 <= mask < 65536:
            raise ValueError("Invalid HE1 sweep run.")
        values.extend([mask] * (end - len(values)))
    if len(values) != 180:
        raise ValueError("Incomplete HE1 sweep row.")
    return tuple(values)


_GRID = tuple(map(_expand, ROWS))


def angle_fit(zone: str, roll: float, pitch: float) -> bool | None:
    """Return the consensus of nearby measured samples, abstaining at edges."""
    if (zone not in GUIDED_SEQUENCE or not isfinite(roll) or not isfinite(pitch)
            or abs(pitch) > 87.95):
        return None
    bit = 1 << GUIDED_SEQUENCE.index(zone)
    x = (roll + 180) % 360 / 2
    y = (pitch + 88) / 2
    # Include the measured grid tolerances (0.15° roll and 0.05° pitch).
    # A reading exactly on a grid line must agree with cells on both sides.
    votes = set()
    # Round outward when the reading lies exactly on a tolerance boundary.
    dx, dy = .075 + 1e-10, .025 + 1e-10
    for i in range(max(0, floor(y - dy)), min(88, ceil(y + dy)) + 1):
        for j in range(floor(x - dx), ceil(x + dx) + 1):
            votes.add(bool(_GRID[i][j % 180] & bit))
    return votes.pop() if len(votes) == 1 else None


def _moving(rates):
    """An experimental stillness screen. Smooth rotation alone can fail it."""
    means = [sum(axis) / WINDOW_SAMPLES for axis in zip(*rates)]
    squared = [sum(v * v for v in row) for row in rates]
    variance = sum(sum((v - m) ** 2 for v, m in zip(row, means)) for row in rates)
    return (sum(squared) >= 9 * WINDOW_SAMPLES and variance >= WINDOW_SAMPLES
            and sum(s >= 9 for s in squared) >= 5)


class AngleGuide:
    """One stream of prompt-specific cues. Use a new guide for each handle."""

    def __init__(self, accel_scale: float, gyro_scale: float):
        self._pose = LiveOrientation(accel_scale, gyro_scale)
        self._scale = gyro_scale / 1000
        self.reset()

    def reset(self):
        self._pose.reset()
        self._rates = []
        self._gravity = False
        self._last_tick = self._last_ms = self._prompt = None
        self._status = "waiting"

    def advance(self, elapsed_ms: int, prompt: str | None, active: bool) -> str:
        """Clear feedback on a timer transition, silence, pause or clock reversal."""
        if (type(elapsed_ms) is not int or elapsed_ms < 0
                or not active or prompt not in GUIDED_SEQUENCE or prompt != self._prompt
                or (self._last_ms is not None and not 0 <= elapsed_ms - self._last_ms <= 250)):
            self.reset()
        return self._status

    def feed(self, packet: bytes, elapsed_ms: int, prompt: str | None, active: bool) -> str:
        """Evaluate only complete 25-tick windows under one active prompt."""
        if (type(elapsed_ms) is not int or elapsed_ms < 0
                or (self._last_ms is not None and elapsed_ms < self._last_ms)):
            self.reset()
            return "waiting"
        self.advance(elapsed_ms, prompt, active)
        if not active or prompt not in GUIDED_SEQUENCE:
            return "waiting"
        try:
            sample = decode_raw(packet)
        except ValueError:
            self.reset()
            return "waiting"
        if self._last_tick is not None and sample.tick != (self._last_tick + 1) % 65536:
            self.reset()
        self._prompt, self._last_ms, self._last_tick = prompt, elapsed_ms, sample.tick
        self._gravity |= any(sample.accel)
        self._rates.append(tuple(v * self._scale for v in sample.gyro))
        pose = self._pose.add(sample)
        if len(self._rates) == WINDOW_SAMPLES:
            rates, self._rates = self._rates, []
            self._status = "uncertain"
            if pose is not None and self._gravity:
                if not _moving(rates):
                    self._status = "still"
                else:
                    compatible = angle_fit(prompt, pose.roll, pose.pitch)
                    if compatible is not None:
                        self._status = "fits" if compatible else "check"
            self._gravity = False
        return self._status
