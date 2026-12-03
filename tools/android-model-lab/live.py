"""Replay Hum Electric motion packets through the archived Android live scorer."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import subprocess
from zipfile import BadZipFile

from replay import AndroidReplay, archived_code, replay_arguments, write_report
from hum_local.legacy_history import ZONES
from hum_local.sensors import decode_raw


MAX_INPUT_BYTES = 2_000_000
MAX_SAMPLES = 15_000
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
            "elapsed_ms": index * 20,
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


def load_motion(path, fixture):
    if path is None:
        packet = json.dumps(synthetic_motion(fixture), separators=(",", ":")).encode()
    else:
        with path.open("rb") as source:
            packet = source.read(MAX_INPUT_BYTES + 1)
    if len(packet) > MAX_INPUT_BYTES:
        raise ValueError("Motion input exceeds the replay limit.")
    motion = json.loads(packet)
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
        if (type(time) is not int or not last < time <= 300_000 or target not in ZONES
                or type(paused) is not bool or not isinstance(packet_hex, str) or len(packet_hex) != 40):
            raise ValueError("Invalid live sample time, target, pause or packet size.")
        decode_raw(bytes.fromhex(packet_hex))
        last = time
    return packet, samples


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
    input_source.add_argument("--fixture", choices=FIXTURES, default=FIXTURES[0],
                              help="invented motion or control to replay (default is moving)")
    args = parser.parse_args()
    try:
        if args.output and args.output.exists():
            raise FileExistsError("Choose a new output file for the replay.")
        source, samples = load_motion(args.motion, args.fixture)
        base, library = archived_code(args.xapk)
        guest = AndroidReplay(args.adb, args.adb_port, args.serial)
        result = guest.replay(args.lab_apk, (base, library, source), live=True)
        verify_updates(result, source, samples)
        if args.motion is None and not any(update["sample_index"] < len(samples) - 1
                                           for update in result["updates"]):
            raise ValueError("The synthetic replay produced no feedback before the last sample.")
        result["source"] = "synthetic motion" if args.motion is None else "provided motion"
        if args.motion is None:
            result["fixture"] = args.fixture
        write_report(result, args.output)
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"Could not replay the live motion. {error}\n")


if __name__ == "__main__":
    main()
