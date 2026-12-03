"""Decode device-parameter status and time observed motor-on intervals."""

from dataclasses import dataclass
from math import isfinite


# Practice prompts in the order this local coach suggests them.
QUADRANTS = ("Upper right", "Upper left", "Lower left", "Lower right")
QUADRANT_SECONDS = 30
TARGET_SECONDS = len(QUADRANTS) * QUADRANT_SECONDS


@dataclass(frozen=True)
class MotorStatus:
    session_active: bool
    motor_on: bool


def decode_motor_status(value: bytes) -> MotorStatus | None:
    """Decode the value of a DEVICE_PARAMETERS notification (excluding ATT framing)."""
    if len(value) < 3 or value[0] != 0x21:
        return None
    return MotorStatus(session_active=bool(value[1]), motor_on=bool(value[2]))


@dataclass(frozen=True)
class CoachEvent:
    kind: str
    elapsed_seconds: float
    prompt: str | None = None


class MotorCoach:
    """Track one connected handle. Supply seconds from the same monotonic clock."""

    def __init__(self):
        self._now: float | None = None
        self._elapsed: float | None = None
        self._motor_on = False
        self._stage = -1

    def _advance(self, now: float) -> None:
        if not isfinite(now) or (self._now is not None and now < self._now):
            raise ValueError("use a finite, nondecreasing monotonic timestamp")
        if self._elapsed is not None and self._motor_on and self._now is not None:
            self._elapsed += now - self._now
        self._now = now

    def _cue(self) -> list[CoachEvent]:
        if self._elapsed is None:
            return []
        stage = min(int(self._elapsed // QUADRANT_SECONDS), len(QUADRANTS))
        if stage <= self._stage:
            return []
        self._stage = stage
        if stage == len(QUADRANTS):
            return [CoachEvent("target_reached", self._elapsed)]
        return [CoachEvent("prompt", self._elapsed, QUADRANTS[stage])]

    def _finish(self, kind: str) -> list[CoachEvent]:
        if self._elapsed is None:
            return []
        event = CoachEvent(kind, self._elapsed)
        self._elapsed = None
        self._motor_on = False
        self._stage = -1
        return [event]

    def update(self, status: MotorStatus, now: float) -> list[CoachEvent]:
        self._advance(now)
        was_on = self._motor_on
        self._motor_on = status.motor_on
        events = []
        if status.motor_on:
            if self._elapsed is None:
                self._elapsed = 0.0
                events.append(CoachEvent("started", 0.0))
            elif not was_on:
                events.append(CoachEvent("resumed", self._elapsed))
            return events + self._cue()
        if self._elapsed is None:
            return []

        # Report a time target crossed just before a pause or stop, even if
        # no periodic tick occurred. Quadrant prompts only apply while on.
        if self._elapsed >= TARGET_SECONDS:
            events.extend(self._cue())
        if not status.session_active:
            return events + self._finish("ended")
        if was_on:
            events.append(CoachEvent("paused", self._elapsed))
        return events

    def tick(self, now: float) -> list[CoachEvent]:
        """Emit the currently due prompt during a gap between motor notifications."""
        self._advance(now)
        return self._cue() if self._motor_on else []

    def disconnect(self, now: float) -> list[CoachEvent]:
        """Close the observed interval at loss of connection and mark it incomplete."""
        self._advance(now)
        return self._finish("interrupted")
