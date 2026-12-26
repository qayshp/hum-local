"""Audit the portable HE1 map on a reverse sweep and fresh synthetic replays."""

from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import struct

from angle_map_data import GUIDED_SEQUENCE, rows, sources
from live import compare_surfaces, synthetic_motion
from replay import AndroidReplay, BASE_SHA, LIB_SHA, archived_code, replay_arguments, write_report
from hum_local.angle_guidance import angle_fit
from hum_local.live_orientation import LiveOrientation
from hum_local.sensors import decode_raw


def count(votes, actual, prediction):
    if prediction is None:
        votes["uncertain_fit" if actual else "uncertain_check"] += 1
    elif actual == prediction:
        votes["fits" if actual else "checks"] += 1
    else:
        votes["false_fit" if prediction else "false_check"] += 1


def spans(masks, bit):
    spans = []
    for index, mask in enumerate(masks):
        if mask & bit:
            angle = index * 2 - 180
            if not spans or spans[-1][1] < angle - 2:
                spans.append([angle, angle])
            else:
                spans[-1][1] = angle
    return spans


def evaluate_grid(folder):
    for path, content in sources(folder):
        if path.read_text(encoding="utf-8") != content:
            raise ValueError(f"{path.name} is out of date")
    grid = list(rows(folder))
    masks = [value for row in grid for value in row["masks"]]
    results = {z: Counter() for z in GUIDED_SEQUENCE}
    reverse = []
    for row in rows(folder, reverse=True):
        for r, p, mask in zip(row["rolls"], row["pitches"], row["masks"], strict=True):
            reverse.append(mask)
            for i, zone in enumerate(GUIDED_SEQUENCE):
                count(results[zone], bool(mask & (1 << i)), angle_fit(zone, r, p))
    zones = {}
    for i, zone in enumerate(GUIDED_SEQUENCE):
        bit = 1 << i
        zones[zone] = dict(accepted=sum(bool(m & bit) for m in masks), exclusive=masks.count(bit),
                           at_zero_pitch=spans(grid[44]["masks"], bit), reverse=results[zone])
    def digest(values):
        return sha256(b"".join(m.to_bytes(2, "little") for m in values)).hexdigest()
    same = [[a, b] for i, a in enumerate(GUIDED_SEQUENCE) for j, b in enumerate(GUIDED_SEQUENCE[:i])
            if all(bool(m & (1 << i)) == bool(m & (1 << j)) for m in masks + reverse)]
    return dict(archive_sha256=BASE_SHA, library_sha256=LIB_SHA, order=GUIDED_SEQUENCE,
                forward_poses=len(masks), reverse_poses=len(reverse),
                forward_masks_sha256=digest(masks), reverse_masks_sha256=digest(reverse),
                compatible_count_histogram=dict(sorted(Counter(m.bit_count() for m in masks).items())),
                identical_across_both=same, reverse=sum(results.values(), Counter()), zones=zones)


def compound_motion():
    """Vary both axes and rotation rates. A sensor exercise with no tooth labels."""
    motion = synthetic_motion("tilt-sweep")
    for i, sample in enumerate(motion["samples"]):
        t = i / 50
        roll = math.radians(23 * t + 9 * math.sin(5 * t))
        pitch = math.radians(71 * math.sin(.45 * t))
        gravity = -math.sin(pitch), math.cos(pitch) * math.sin(roll), math.cos(pitch) * math.cos(roll)
        dp = 71 * .45 * math.cos(.45 * t)
        gyro = 23 + 45 * math.cos(5 * t), dp * math.cos(roll), -dp * math.sin(roll)
        axes = [round(2048 * v) for v in gravity] + [round(1000 * v / motion["gyroscope_scale"]) for v in gyro]
        sample["raw_hex"] = struct.pack("<H9h", i, *axes, 0, 0, 0).hex()
    return motion


def evaluate_motion(args, model, motion):
    packet = json.dumps(motion, separators=(",", ":")).encode()
    guest = AndroidReplay(args.adb, args.adb_port, args.serial)
    result = guest.replay(args.lab_apk, (*model, packet), live=True, compare_surfaces=True)
    summary = compare_surfaces(result, packet)
    estimate = LiveOrientation(motion["accelerometer_scale"], motion["gyroscope_scale"])
    tally = Counter()
    for i, sample in enumerate(motion["samples"]):
        pose = estimate.add(decode_raw(bytes.fromhex(sample["raw_hex"])))
        if pose is None or any(s["paused"] for s in motion["samples"][i-24:i+1]):
            continue
        update = result["updates"][i // 25]
        for name in GUIDED_SEQUENCE:
            count(tally, name in update["angle_matches"], angle_fit(name, pose.roll, pose.pitch))
    if tally.total() != summary["all_running_windows"] * len(GUIDED_SEQUENCE):
        raise ValueError("Incomplete replay")
    return dict(input_sha256=sha256(packet).hexdigest(), windows=summary["all_running_windows"],
                angle_max_abs_error_deg=round(summary["max_angle_error_degrees"], 8), comparisons=tally)


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    replay_arguments(parser)
    parser.add_argument("--folder", type=Path, required=True, help="local angle_sweep.py results")
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("Choose a new report path")
    results = evaluate_grid(args.folder)
    model = archived_code(args.xapk)
    results["controls"] = {}
    for fixture in ("moving", "still-guided", "tilt-sweep", "compound"):
        motion = compound_motion() if fixture == "compound" else synthetic_motion(fixture)
        results["controls"][fixture] = evaluate_motion(args, model, motion)
    write_report(results, args.output)


if __name__ == "__main__":
    main()
