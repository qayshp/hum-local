"""Replay Hum Electric motion packets through the archived Android live scorer."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct
import subprocess
from zipfile import BadZipFile

from replay import AndroidReplay, archived_code, replay_arguments, write_report
from hum_local.legacy_history import ZONES
from hum_local.motor import decode_motor_status
from hum_local.sensors import decode_raw


MAX_INPUT_BYTES = 2_000_000
MAX_SAMPLES = 15_000
MAX_ELAPSED_MS = 300_000
MAX_IPHONE_EVENTS = 10_000
MAX_IPHONE_SAMPLES = 9_000
IPHONE_PACKET_HEX_LENGTHS = {"motion": (40, 40), "motor": (6, 1024)}
MOTION_TICK_MS = 20
LOWERCASE_HEX = re.compile(r"[0-9a-f]+")
FIXTURES = ("moving", "retargeted", "stationary", "paused")


def synthetic_motion(fixture):
    """Generate a labeled input schedule and invented 50 Hz motion for the lab."""
    samples = []
    targets = ("UpIncExt", "UpMolRiInt", "LoMolLeOcc", "UpIncInt")
    for index in range(1200):
        segment = index // 300
        rhythm = 2 * math.pi * index / 25
        tilt = 0.85 * math.sin(2 * math.pi * index / 180 + segment)
        accel = (180 * math.sin(rhythm), 1950 * math.sin(tilt), 1950 * math.cos(tilt))
        gyro = (280 * math.cos(rhythm), 560 * math.sin(rhythm), 220 * math.cos(rhythm + segment))
        axes = [round(value) for value in (*accel, *gyro)]
        if fixture == "stationary":
            axes = [0, 0, 2048, 0, 0, 0]
        tick = (65515 + index) & 0xFFFF
        raw = struct.pack("<H9h", tick, *axes, 0, 0, 0)
        samples.append({
            "elapsed_ms": index * MOTION_TICK_MS,
            "target_zone": "LoMolRiExt" if fixture == "retargeted" else targets[segment],
            "paused": fixture == "paused" or 450 <= index < 520,
            "raw_hex": raw.hex(),
        })
    return {
        "version": 1,
        "accelerometer_scale": 0.488296,
        "gyroscope_scale": 61.037018,
        "samples": samples,
    }


def read_motion_packet(path):
    with path.open("rb") as source:
        packet = source.read(MAX_INPUT_BYTES + 1)
    if len(packet) > MAX_INPUT_BYTES:
        raise ValueError("Motion input exceeds the replay limit.")
    return packet


def validate_motion(motion):
    if not isinstance(motion, dict) or type(motion.get("version")) is not int or motion["version"] != 1:
        raise ValueError("Expected version 1 live motion input.")
    for name in ("accelerometer_scale", "gyroscope_scale"):
        value = motion.get(name)
        if type(value) not in (float, int) or not 0 < value <= 1000:
            raise ValueError(f"Invalid value for {name}.")
    samples = motion.get("samples")
    if not isinstance(samples, list) or not 1 <= len(samples) <= MAX_SAMPLES:
        raise ValueError("Provide 1 to 15000 chronological motion samples.")
    last = -1
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("Expected a motion sample object.")
        time, target, paused, packet_hex = (sample.get(key) for key in
                                            ("elapsed_ms", "target_zone", "paused", "raw_hex"))
        if (type(time) is not int or not last < time <= MAX_ELAPSED_MS or target not in ZONES
                or type(paused) is not bool or not isinstance(packet_hex, str) or len(packet_hex) != 40):
            raise ValueError("Invalid live sample time, target, pause or packet size.")
        decode_raw(bytes.fromhex(packet_hex))
        last = time
    return samples


def load_motion(path, fixture):
    packet = (read_motion_packet(path) if path is not None
              else json.dumps(synthetic_motion(fixture), separators=(",", ":")).encode())
    return packet, validate_motion(json.loads(packet))


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("The iPhone capture repeats a JSON field.")
    return fields


class CaptureTargetError(ValueError):
    """The CLI target option does not match the capture's version."""


def guided_samples(samples):
    """Keep the contiguous labeled part of a guided capture in its original order."""
    first = next((index for index, sample in enumerate(samples) if sample["target_zone"] is not None), len(samples))
    if first == len(samples):
        raise ValueError("The guided iPhone capture contains no motion with a recorded target.")
    end = len(samples)
    while samples[end - 1]["target_zone"] is None:
        end -= 1

    labeled = samples[first:end]
    origin = labeled[0]["elapsed_ms"]
    transitions = []
    for index, sample in enumerate(labeled):
        zone = sample["target_zone"]
        if zone is None:
            raise ValueError("A guided iPhone motion packet has no target between recorded prompts.")
        sample["elapsed_ms"] -= origin
        if not transitions or zone != transitions[-1]["target_zone"]:
            transitions.append({"sample_index": index, "elapsed_ms": sample["elapsed_ms"], "target_zone": zone})
    return labeled, {
        "skipped_unlabeled_samples": first + len(samples) - end,
        "target_zones": list(dict.fromkeys(step["target_zone"] for step in transitions)),
        "target_transitions": transitions,
    }


def load_iphone_motion(path, target=None):
    """Convert an iPhone motion capture to the Android replay input format."""
    captured_bytes = read_motion_packet(path)
    capture = json.loads(captured_bytes, object_pairs_hook=unique_fields)
    if (not isinstance(capture, dict) or capture.get("format") != "hum-local-motion-capture"
            or type(capture.get("version")) is not int or capture["version"] not in (1, 2)):
        raise ValueError("Expected a version 1 or 2 Hum Coach iPhone motion capture.")
    guided = capture["version"] == 2
    if guided:
        if target is not None:
            raise CaptureTargetError("Omit --target-zone for a guided iPhone capture to use its recorded targets.")
    elif target not in ZONES:
        raise CaptureTargetError("Version 1 --iphone-motion requires --target-zone from the controlled brushing trial.")
    if type(capture.get("brush_model_code")) is not int or capture["brush_model_code"] != 6:
        raise ValueError("The iPhone capture must identify a Hum Electric HE1 brush.")
    started_at = capture.get("started_at_unix_s")
    if (type(started_at) not in (int, float) or (type(started_at) is float and not math.isfinite(started_at))
            or type(capture.get("left_handed")) is not bool or type(capture.get("stop_confirmed")) is not bool):
        raise ValueError("Invalid iPhone capture start time, handedness, or stop status.")
    magnetometer = capture.get("magnetometer_scale")
    if type(magnetometer) not in (int, float) or not 0 <= magnetometer < math.inf:
        raise ValueError("Invalid iPhone capture magnetometer scale.")
    events = capture.get("events")
    if not isinstance(events, list) or not 1 <= len(events) <= MAX_IPHONE_EVENTS:
        raise ValueError("The iPhone capture needs a bounded, nonempty event list.")

    samples = []
    last_arrival = -1
    last_tick = None
    elapsed = 0
    paused = True
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Expected an iPhone motion or motor event.")
        arrival, kind, raw_hex = (event.get(name) for name in ("elapsed_ms", "kind", "raw_hex"))
        if type(arrival) is not int or arrival < 0 or arrival < last_arrival:
            raise ValueError("The iPhone capture contains invalid or out-of-order event times.")
        last_arrival = arrival
        if not isinstance(kind, str) or kind not in IPHONE_PACKET_HEX_LENGTHS:
            raise ValueError("Unknown iPhone capture event kind.")
        minimum, maximum = IPHONE_PACKET_HEX_LENGTHS[kind]
        if (not isinstance(raw_hex, str) or not minimum <= len(raw_hex) <= maximum
                or len(raw_hex) % 2 != 0 or not LOWERCASE_HEX.fullmatch(raw_hex)):
            raise ValueError("The iPhone event needs original packet bytes of the expected size in lowercase hexadecimal.")
        raw = bytes.fromhex(raw_hex)
        if kind == "motor":
            if guided and "target_zone" in event:
                raise ValueError("A recorded target belongs on an iPhone motion packet.")
            # Keep callback order, including ties in the host elapsed time.
            motor = decode_motor_status(raw)
            if motor is None:
                raise ValueError("The iPhone capture contains an invalid motor notification.")
            paused = not (motor.session_active and motor.motor_on)
        else:
            sample_target = event.get("target_zone") if guided else target
            if sample_target is not None and (not isinstance(sample_target, str) or sample_target not in ZONES):
                raise ValueError("The guided iPhone capture contains an invalid target surface.")
            tick = decode_raw(raw).tick
            if last_tick is not None:
                delta = (tick - last_tick) & 0xFFFF
                if not 0 < delta <= 0x7FFF:
                    raise ValueError("The iPhone capture contains a duplicate or out-of-order sensor tick.")
                elapsed += delta * MOTION_TICK_MS
            last_tick = tick
            samples.append({"elapsed_ms": elapsed, "target_zone": sample_target, "paused": paused, "raw_hex": raw_hex})

    if len(samples) > MAX_IPHONE_SAMPLES:
        raise ValueError("The iPhone capture exceeds 9000 motion samples.")
    provenance = {"source": "iPhone guided motion capture" if guided else "iPhone motion capture",
                  "capture_sha256": sha256(captured_bytes).hexdigest(),
                  "capture_stop_confirmed": capture["stop_confirmed"]}
    if guided:
        samples, guidance = guided_samples(samples)
        provenance.update(guidance)
    else:
        provenance["target_zone"] = target
    motion = {"version": 1, "accelerometer_scale": capture.get("accelerometer_scale"),
              "gyroscope_scale": capture.get("gyroscope_scale"), "samples": samples}
    validate_motion(motion)
    packet = json.dumps(motion, separators=(",", ":"), allow_nan=False).encode()
    if len(packet) > MAX_INPUT_BYTES:
        raise ValueError("Converted iPhone motion exceeds the replay limit.")
    return packet, samples, provenance


def verify_updates(result, source, samples):
    if (result["motion_sha256"] != sha256(source).hexdigest() or result["brush_model"] != "HE1"
            or result["sample_count"] != len(samples)
            or result["paused_sample_count"] != sum(sample["paused"] for sample in samples)):
        raise ValueError("The Android result did not match the motion input.")
    previous = -1
    for update in result["updates"]:
        index = update["sample_index"]
        if type(index) is not int or not previous < index < len(samples):
            raise ValueError("A live callback did not match an input sample.")
        sample = samples[index]
        expected = (sample["elapsed_ms"], sample["target_zone"], sample["paused"],
                    decode_raw(bytes.fromhex(sample["raw_hex"])).tick)
        observed = (update["elapsed_ms"], update["target_zone"], update["paused"], update["tick"])
        if observed != expected:
            raise ValueError("A live callback's details did not match its input sample.")
        zone, correct = update["reported_zone"], update["zone_correct"]
        if zone not in ZONES or type(correct) is not bool:
            raise ValueError("A live callback returned invalid zone feedback.")
        credit = not sample["paused"] and correct and zone == sample["target_zone"]
        if update["prompt_credit"] is not credit:
            raise ValueError("A live callback's prompt credit did not match its input and native result.")
        previous = index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    replay_arguments(parser)
    input_source = parser.add_mutually_exclusive_group()
    input_source.add_argument("--motion", type=Path, help="version 1 motion JSON")
    input_source.add_argument("--iphone-motion", type=Path, help="original Hum Coach motion capture from the iPhone")
    input_source.add_argument("--fixture", choices=FIXTURES, default=FIXTURES[0],
                              help="invented motion or control to replay (default is moving)")
    parser.add_argument("--target-zone", choices=ZONES, help="explicit surface label for a version 1 iPhone capture")
    args = parser.parse_args()
    if args.target_zone is not None and args.iphone_motion is None:
        parser.error("--target-zone requires --iphone-motion")
    try:
        if args.output and args.output.exists():
            raise FileExistsError("Choose a new output file for the replay.")
        synthetic = args.motion is None and args.iphone_motion is None
        if args.iphone_motion is not None:
            source, samples, provenance = load_iphone_motion(args.iphone_motion, args.target_zone)
        else:
            source, samples = load_motion(args.motion, args.fixture)
            provenance = {"source": "synthetic motion" if synthetic else "provided motion"}
            if synthetic:
                provenance["fixture"] = args.fixture
        base, library = archived_code(args.xapk)
        guest = AndroidReplay(args.adb, args.adb_port, args.serial)
        result = guest.replay(args.lab_apk, (base, library, source), live=True)
        verify_updates(result, source, samples)
        if synthetic and not any(update["sample_index"] < len(samples) - 1 for update in result["updates"]):
            raise ValueError("The synthetic replay produced no feedback before the last sample.")
        result.update(provenance)
        write_report(result, args.output)
    except CaptureTargetError as error:
        parser.error(str(error))
    except (OSError, ValueError, KeyError, RecursionError, BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"Could not replay the live motion. {error}\n")


if __name__ == "__main__":
    main()
