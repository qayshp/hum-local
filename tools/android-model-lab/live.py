"""Replay Hum Electric motion packets through the archived Android live scorer."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import subprocess
from zipfile import BadZipFile

from replay import AndroidReplay, archived_code, replay_arguments, write_report
from ble import GUIDED_SEQUENCE
from hum_local.iphone_motion import MOTION_TICK_MS, decode_iphone_capture
from hum_local.legacy_history import ZONES
from hum_local.live_orientation import LiveOrientation, WINDOW_SAMPLES
from hum_local.sensors import decode_raw
from hum_local.surfaces import default_checkup, surface_times


MAX_INPUT_BYTES = 2_000_000
MAX_SAMPLES = 15_000
MAX_ELAPSED_MS = 300_000
FIXTURES = ("moving", "retargeted", "stationary", "paused", "boundary", "still-guided", "tilt-sweep")


def sweep_axes(index):
    """Four rolls and three pitch cycles in 120 seconds, zero yaw and no translation."""
    t = index * MOTION_TICK_MS / 1000
    roll = math.radians(12 * t)
    phase = 2 * math.pi * t / 40
    pitch = math.radians(35 * math.sin(phase))
    pitch_rate = 35 * math.cos(phase) * 2 * math.pi / 40
    gravity = (-math.sin(pitch), math.cos(pitch) * math.sin(roll), math.cos(pitch) * math.cos(roll))
    rates = (12, pitch_rate * math.cos(roll), -pitch_rate * math.sin(roll))
    return [round(axis * 2048) for axis in gravity] + [round(rate * 1000 / 61.037018) for rate in rates]


def synthetic_motion(fixture):
    """Generate a labeled input schedule and invented 50 Hz motion for the lab."""
    samples = []
    targets = ("UpIncExt", "UpMolRiInt", "LoMolLeOcc", "UpIncInt")
    full_plan = fixture in ("still-guided", "tilt-sweep")
    for index in range(6000 if full_plan else 1200):
        segment = index // 300
        rhythm = 2 * math.pi * index / 25
        tilt = 0.85 * math.sin(2 * math.pi * index / 180 + segment)
        accel = (180 * math.sin(rhythm), 1950 * math.sin(tilt), 1950 * math.cos(tilt))
        gyro = (280 * math.cos(rhythm), 560 * math.sin(rhythm), 220 * math.cos(rhythm + segment))
        axes = [round(value) for value in (*accel, *gyro)]
        if fixture in ("stationary", "still-guided"):
            axes = [0, 0, 2048, 0, 0, 0]
        paused = fixture == "paused" or 450 <= index < 520
        if full_plan:
            if fixture == "tilt-sweep":
                axes = sweep_axes(index)
            target = GUIDED_SEQUENCE[index // 375]
            paused = False
        elif fixture == "boundary":
            # Alternate 13:12 and 12:13 splits inside each 25-packet window.
            window, offset = divmod(index, WINDOW_SAMPLES)
            target = "UpIncInt" if offset < 13 - window % 2 else "LoMolRiExt"
        else:
            target = "LoMolRiExt" if fixture == "retargeted" else targets[segment]
        tick = (65515 + index) & 0xFFFF
        raw = struct.pack("<H9h", tick, *axes, 0, 0, 0)
        samples.append({
            "elapsed_ms": index * MOTION_TICK_MS,
            "target_zone": target,
            "paused": paused,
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
    capture = decode_iphone_capture(read_motion_packet(path))
    guided = capture.version == 2
    if guided:
        if target is not None:
            raise CaptureTargetError("Omit --target-zone for a guided iPhone capture to use its recorded targets.")
    elif target not in ZONES:
        raise CaptureTargetError("Version 1 --iphone-motion requires --target-zone from the controlled brushing trial.")

    samples = [{"elapsed_ms": sample.sensor_elapsed_ms, "target_zone": sample.target_zone if guided else target,
                "paused": sample.paused, "raw_hex": sample.raw_hex} for sample in capture.samples]
    provenance = {"source": "iPhone guided motion capture" if guided else "iPhone motion capture",
                  "capture_sha256": capture.capture_sha256,
                  "capture_stop_confirmed": capture.stop_confirmed}
    if guided:
        samples, guidance = guided_samples(samples)
        provenance.update(guidance)
    else:
        provenance["target_zone"] = target
    motion = {"version": 1, "accelerometer_scale": capture.accelerometer_scale,
              "gyroscope_scale": capture.gyroscope_scale, "samples": samples}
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


def final_times(processed):
    """Keep an unavailable result separate from a measured zero."""
    if processed is None:
        return None
    return {"default_percent": default_checkup(processed)["coverage_percent"],
            "effective_ms": {row.zone: row.effective_ms for row in surface_times(processed)}}


def compare_surfaces(result, source):
    """Validate paired runs and compare motion, target matches and final assignments."""
    motion = json.loads(source)
    samples = validate_motion(motion)
    verify_updates(result, source, samples)
    probe, updates = result["comparison"], result["updates"]
    expected = list(range(WINDOW_SAMPLES - 1, len(samples), WINDOW_SAMPLES))
    if (set(probe["fixed"]) != set(ZONES)
            or [u["sample_index"] for u in updates] != expected
            or [a["sample_index"] for a in probe["angles"]] != expected):
        raise ValueError("Surface comparison requires 16 runs and matching 25-sample windows.")
    matches = {i: [] for i in expected}
    for zone, run in probe["fixed"].items():
        previous = -1
        for index in run["accepted_indices"]:
            if (type(index) is not int or index not in matches or index <= previous
                    or samples[index]["paused"]):
                raise ValueError("Invalid or paused fixed-target credit.")
            matches[index].append(zone)
            previous = index

    # Compare only the uninterrupted prefix. After missing ticks the portable
    # filter resets while this archived engine continues on packet count.
    estimator = LiveOrientation(motion["accelerometer_scale"], motion["gyroscope_scale"])
    last_tick = None
    errors = []
    for i, sample in enumerate(samples):
        raw = decode_raw(bytes.fromhex(sample["raw_hex"]))
        if last_tick is not None and raw.tick != (last_tick + 1) % 65536:
            break
        last_tick = raw.tick
        estimate = estimator.add(raw)
        if estimate is not None:
            observed = updates[i // WINDOW_SAMPLES]["orientation_degrees"]
            if all(observed[axis] is not None for axis in ("roll", "pitch", "yaw")):
                errors.append(max(abs((getattr(estimate, axis) - observed[axis] + 180) % 360 - 180)
                                  for axis in ("roll", "pitch", "yaw")))

    counts = Counter()
    active = changed = different = modal = mixed = 0
    for update, angles in zip(updates, probe["angles"], strict=True):
        i = update["sample_index"]
        window = samples[i + 1 - WINDOW_SAMPLES:i + 1]
        votes = Counter(s["target_zone"] for s in window)
        modal += votes[update["reported_zone"]] == max(votes.values())
        different += update["target_zone"] != update["reported_zone"]
        choices = angles["nearest"], angles["nearest_reversed"]
        if any(zone is not None and zone not in ZONES for zone in choices):
            raise ValueError("Unexpected closest surface.")
        update["angle_matches"] = matches[i]
        update["nearest"], update["nearest_reversed"] = choices
        if any(s["paused"] for s in window):
            mixed += any(not s["paused"] for s in window)
            continue
        active += 1
        counts[len(matches[i])] += 1
        changed += choices[0] != choices[1]
    return {
        "callbacks": len(updates), "modal_prompt": modal, "different_from_last_prompt": different,
        "all_running_windows": active, "mixed_pause_windows": mixed,
        "matching_prompt_histogram": {str(n): counts[n] for n in sorted(counts)},
        "nearest_changed_on_reversal": changed,
        "aligned_orientation_windows": len(errors), "max_angle_error_degrees": max(errors, default=None),
        "guided": final_times(probe["guided"]), "free": final_times(probe["free"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    replay_arguments(parser)
    input_source = parser.add_mutually_exclusive_group()
    input_source.add_argument("--motion", type=Path, help="version 1 motion JSON")
    input_source.add_argument("--iphone-motion", type=Path, help="original Hum Coach motion capture from the iPhone")
    input_source.add_argument("--fixture", choices=FIXTURES, default=FIXTURES[0],
                              help="invented motion or control to replay (default is moving)")
    parser.add_argument("--target-zone", choices=ZONES, help="explicit surface label for a version 1 iPhone capture")
    parser.add_argument("--compare-surfaces", action="store_true",
                        help="also test every prompt, reverse the angle candidates and compare free brushing")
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
        if args.compare_surfaces:
            result = guest.replay(args.lab_apk, (base, library, source), live=True, compare_surfaces=True)
            result["surface_summary"] = compare_surfaces(result, source)
        else:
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
