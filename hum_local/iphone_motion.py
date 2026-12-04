"""Read the original motion and motor observations saved by iPhone Hum Coach."""

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import re

from .legacy_history import ZONES
from .motor import decode_motor_status
from .sensors import ImuSample, decode_raw


MAX_CAPTURE_BYTES = 2_000_000
MAX_EVENTS = 10_000
MAX_SAMPLES = 9_000
MAX_ARRIVAL_MS = (1 << 63) - 1  # Int on supported iPhones.
MOTION_TICK_MS = 20
PACKET_HEX_LENGTHS = {"motion": (40, 40), "motor": (6, 1024)}
LOWERCASE_HEX = re.compile(r"[0-9a-f]+")


@dataclass(frozen=True, slots=True)
class CaptureSample:
    arrival_ms: int
    sensor_elapsed_ms: int
    target_zone: str | None
    raw_hex: str
    sample: ImuSample
    paused: bool
    motor_epoch: int
    event_index: int


@dataclass(frozen=True, slots=True)
class IPhoneCapture:
    version: int
    capture_sha256: str
    started_at_unix_s: float
    stop_confirmed: bool
    hand: str
    accelerometer_scale: float
    gyroscope_scale: float
    magnetometer_scale: float
    samples: tuple[CaptureSample, ...]
    surface_estimates: object | None = None


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("The iPhone capture repeats a JSON field.")
    return fields


def _motion_samples(events, guided):
    samples = []
    last_arrival = -1
    last_tick = None
    elapsed = 0
    paused = True
    motor_epoch = 0

    for event_index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError("Expected an iPhone motion or motor event.")
        arrival, kind, raw_hex = (event.get(name) for name in ("elapsed_ms", "kind", "raw_hex"))
        if type(arrival) is not int or not 0 <= arrival <= MAX_ARRIVAL_MS or arrival < last_arrival:
            raise ValueError("The iPhone capture contains invalid or out-of-order event times.")
        last_arrival = arrival
        if not isinstance(kind, str) or kind not in PACKET_HEX_LENGTHS:
            raise ValueError("Unknown iPhone capture event kind.")
        minimum, maximum = PACKET_HEX_LENGTHS[kind]
        if (not isinstance(raw_hex, str) or not minimum <= len(raw_hex) <= maximum
                or len(raw_hex) % 2 != 0 or not LOWERCASE_HEX.fullmatch(raw_hex)):
            raise ValueError("The iPhone event needs original packet bytes of the expected size in lowercase hexadecimal.")
        raw = bytes.fromhex(raw_hex)
        if kind == "motor":
            if guided and "target_zone" in event:
                raise ValueError("A recorded target belongs on an iPhone motion packet.")
            motor = decode_motor_status(raw)
            if motor is None:
                raise ValueError("The iPhone capture contains an invalid motor notification.")
            # A pause and resume between two motion callbacks must still split the motion window.
            next_paused = not (motor.session_active and motor.motor_on)
            if next_paused != paused:
                motor_epoch += 1
                paused = next_paused
            continue

        target = event.get("target_zone") if guided else None
        if target is not None and (not isinstance(target, str) or target not in ZONES):
            raise ValueError("The guided iPhone capture contains an invalid target surface.")
        sample = decode_raw(raw)
        if last_tick is not None:
            delta = (sample.tick - last_tick) & 0xFFFF
            if not 0 < delta <= 0x7FFF:
                raise ValueError("The iPhone capture contains a duplicate or out-of-order sensor tick.")
            elapsed += delta * MOTION_TICK_MS
        last_tick = sample.tick
        samples.append(CaptureSample(arrival, elapsed, target, raw_hex, sample, paused, motor_epoch, event_index))
    if not samples:
        raise ValueError("The iPhone capture contains no motion samples.")
    if len(samples) > MAX_SAMPLES:
        raise ValueError("The iPhone capture exceeds 9000 motion samples.")
    return tuple(samples)


def decode_iphone_capture(data: bytes) -> IPhoneCapture:
    """Validate a native v1 or v2 export while keeping both capture clocks."""
    if len(data) > MAX_CAPTURE_BYTES:
        raise ValueError("The iPhone motion input exceeds the capture limit.")
    try:
        capture = json.loads(data, object_pairs_hook=_unique_fields)
    except RecursionError as error:
        raise ValueError("The iPhone capture JSON is nested too deeply.") from error
    if (not isinstance(capture, dict) or capture.get("format") != "hum-local-motion-capture"
            or type(capture.get("version")) is not int or capture["version"] not in (1, 2)):
        raise ValueError("Expected a version 1 or 2 Hum Coach iPhone motion capture.")
    if type(capture.get("brush_model_code")) is not int or capture["brush_model_code"] != 6:
        raise ValueError("The iPhone capture must identify a Hum Electric HE1 brush.")
    started_at = capture.get("started_at_unix_s")
    if (type(started_at) not in (int, float) or (type(started_at) is float and not math.isfinite(started_at))
            or type(capture.get("left_handed")) is not bool or type(capture.get("stop_confirmed")) is not bool):
        raise ValueError("Invalid iPhone capture start time, handedness, or stop status.")
    for name in ("accelerometer_scale", "gyroscope_scale"):
        value = capture.get(name)
        if type(value) not in (float, int) or not 0 < value <= 1000:
            raise ValueError(f"Invalid value for {name}.")
    magnetometer = capture.get("magnetometer_scale")
    if type(magnetometer) not in (int, float) or not 0 <= magnetometer < math.inf:
        raise ValueError("Invalid iPhone capture magnetometer scale.")
    events = capture.get("events")
    if not isinstance(events, list) or not 1 <= len(events) <= MAX_EVENTS:
        raise ValueError("The iPhone capture needs a bounded, nonempty event list.")
    version = capture["version"]
    return IPhoneCapture(version, sha256(data).hexdigest(), started_at, capture["stop_confirmed"],
                         "left" if capture["left_handed"] else "right", capture["accelerometer_scale"],
                         capture["gyroscope_scale"], magnetometer, _motion_samples(events, version == 2),
                         capture.get("surface_estimates"))


def read_iphone_capture(path) -> IPhoneCapture:
    """Read a bounded capture without altering the original file."""
    with path.open("rb") as source:
        return decode_iphone_capture(source.read(MAX_CAPTURE_BYTES + 1))
