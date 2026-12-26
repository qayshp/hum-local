"""One motor-timed HE1 practice session with transient angle feedback."""

import asyncio
from math import cos, pi, radians, sin
import struct
from time import monotonic

from .angle_guidance import AngleGuide, GUIDED_SEQUENCE
from .live_capture import capture_live
from .motor import MotorStatus, TARGET_SECONDS
from .sensors import read_scale_factors
from .surfaces import SurfaceTime


GOAL_MS = 1000 * TARGET_SECONDS
AREA_MS = GOAL_MS // len(GUIDED_SEQUENCE)
TARGETS = tuple(SurfaceTime(zone, None, None, None).surface for zone in GUIDED_SEQUENCE)
FEEDBACK = {
    "waiting": "Waiting for fresh motion",
    "uncertain": "Angle unclear",
    "still": "Try a brushing motion",
    "check": "Check your angle",
    "fits": "Angle fits the prompt",
    "timed": "Timed only • Motion unavailable",
}


class AngleSession:
    """Use host arrival times for prompts. Motion never advances the clock."""

    def __init__(self, guide, show):
        self.guide = guide
        self.show = show
        self.stop = asyncio.Event()
        self.elapsed = 0
        self.since = None
        self.started = False
        self.timed_only = False
        self.enabled = False
        self.cleanup_failed = False

    def finish(self, message):
        self.stop.set()
        self.guide.reset()
        self.show(self.elapsed, None, message)

    def status(self, _, channel, state, detail):
        if state == "cleanup_failed" or (state == "stream_disable" and detail == "unconfirmed"):
            self.cleanup_failed = True
            self.stop.set()
        elif channel == "motor" and state == "unavailable":
            self.finish("Motor status unavailable")
        elif channel == "imu" and state == "unavailable":
            self.timed_only = True
            self.guide.reset()
        elif channel == "imu" and state == "enabled":
            self.enabled = True
        elif channel == "capture" and state == "ready" and not self.started:
            self.show(0, None, "Ready • Start your brush")
        elif channel == "capture" and state == "disconnected":
            self.finish("Brush disconnected")

    def motor(self, elapsed, status, _packet):
        self.update(elapsed, motor=status)

    def motion(self, elapsed, _sample, packet):
        if self.enabled:
            self.update(elapsed, packet=packet)

    def update(self, elapsed, *, motor=None, packet=None):
        if self.stop.is_set():
            return
        now = round(elapsed * 1000)
        if self.since is not None:
            self.elapsed = min(GOAL_MS, self.elapsed + now - self.since)
            self.since = now
            if self.elapsed >= GOAL_MS:
                self.finish("Two minutes complete!")
                return
        if motor is not None:
            if motor.motor_on and motor.session_active:
                self.started = True
                self.since = now
            elif self.started:
                self.since = None
                if not motor.session_active:
                    self.finish("Brushing finished")
                else:
                    self.guide.reset()
                    self.show(self.elapsed, None, "Paused")
        if self.since is None:
            return
        index = self.elapsed // AREA_MS
        zone = GUIDED_SEQUENCE[index]
        if self.timed_only:
            feedback = "timed"
        elif packet is None:
            feedback = self.guide.advance(now, zone, True)
        else:
            feedback = self.guide.feed(packet, now, zone, True)
        self.show(self.elapsed, index, feedback)


async def watch_angles(client, hand, show):
    """Requires a previously confirmed HE1. Leave the recording queue alone."""
    async with asyncio.timeout(10):
        scales = await read_scale_factors(client)
    session = AngleSession(AngleGuide(scales.accel, scales.gyro), show)
    try:
        await capture_live(client, seconds=300, right_handed=hand == "right",
                           on_motor=session.motor, on_imu=session.motion, on_status=session.status,
                           on_tick=session.update, stop_event=session.stop)
        if not session.stop.is_set():
            session.finish("Practice timed out")
    finally:
        if session.cleanup_failed:
            if client.is_connected:
                raise RuntimeError("Stream shutdown unconfirmed • Disconnect the brush")
            session.finish("Brush disconnected • Stream stop unconfirmed")


async def demo_angles(show):
    """Replay invented IMU packets in sensor time, accelerated 4× on screen."""
    session = AngleSession(AngleGuide(0.488296, 61.037018), show)
    session.update(0, motor=MotorStatus(True, True))
    start = monotonic()
    for index in range(6000):
        seconds = index / 50
        # Rotate the handle about its long axis with a short stationary opening.
        t = max(0, seconds - 3)
        roll = radians(18 * t + 2 * sin(2 * pi * t))
        gx = round((18 + 4 * pi * cos(2 * pi * t)) * 1000 / 61.037018) if t else 0
        packet = struct.pack("<H9h", index, 0, round(2048 * sin(roll)), round(2048 * cos(roll)),
                             gx, 0, 0, 0, 0, 0)
        session.update(seconds, packet=packet)
        if index % 10 == 9:
            await asyncio.sleep(max(0, start + (seconds + 0.02) / 4 - monotonic()))
    session.update(TARGET_SECONDS, motor=MotorStatus(False, False))
