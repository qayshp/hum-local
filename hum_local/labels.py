"""Join observer-confirmed surface intervals to an existing Hum IMU capture."""

import argparse
import csv
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import sys
import tempfile

from .legacy_history import ZONES
from .sensors import decode_raw


@dataclass
class Interval:
    start_s: float
    end_s: float
    actual_zone: str
    prompted_zone: str | None
    samples: int = 0
    unknown_packets: int = 0
    segments: int = 0
    first_elapsed_s: float | None = None
    last_elapsed_s: float | None = None


def intervals_from(path):
    intervals = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        required = {"start_s", "end_s", "actual_zone"}
        if (len(fields) != len(set(fields)) or not required.issubset(fields)
                or set(fields) - required - {"prompted_zone"}):
            raise ValueError("Expected CSV columns start_s,end_s,actual_zone and optional prompted_zone.")
        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError("wrong column count")
                start, end = float(row["start_s"]), float(row["end_s"])
                actual = row["actual_zone"].strip()
                prompt = row.get("prompted_zone", "").strip() or None
                if not (0 <= start < end < math.inf):
                    raise ValueError("expected finite 0 <= start_s < end_s")
                if intervals and start < intervals[-1].end_s:
                    raise ValueError("intervals must be ordered and cannot overlap")
                if actual not in ZONES or (prompt is not None and prompt not in ZONES):
                    raise ValueError("unknown surface code")
                intervals.append(Interval(start, end, actual, prompt))
            except ValueError as error:
                raise ValueError(f"Interval CSV line {reader.line_num}: {error}") from error
    if not intervals:
        raise ValueError("The interval CSV contains no confirmed observations.")
    return intervals


def emit(stream, **row):
    print(json.dumps(row, separators=(",", ":"), allow_nan=False), file=stream)


def check_scales(row):
    factors = row.get("factors")
    if not isinstance(factors, dict) or set(factors) != {"accel", "gyro", "magnetometer"}:
        raise ValueError("invalid sensor scale fields")
    if not all(type(x) in (int, float) and math.isfinite(x) and x != 0 for x in factors.values()):
        raise ValueError("invalid sensor scale factor")
    if row.get("hand") not in ("left", "right"):
        raise ValueError("invalid handedness for scale metadata")
    return factors


def write_labels(capture, output, intervals, session):
    index = 0
    profile = None
    previous_elapsed = -1.0
    previous_tick = None
    scales_seen = False
    unknown_packets = 0
    with capture.open(encoding="utf-8-sig") as source:
        for number, line in enumerate(source, 1):
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("expected a JSON object")
                alias = row.get("profile")
                if not isinstance(alias, str) or not alias.strip():
                    raise ValueError("missing profile")
                if profile is not None and profile != alias:
                    raise ValueError("capture mixes profiles")
                profile = alias
                if row.get("event") == "sensor_scales":
                    if scales_seen or previous_elapsed >= 0:
                        raise ValueError("scale metadata must appear once before the first packet")
                    emit(output, event="sensor_scales", session=session, profile=alias,
                         factors=check_scales(row), hand=row["hand"])
                    scales_seen = True
                    continue
                if "event" in row or not isinstance(row.get("hex"), str):
                    raise ValueError("expected a packet from the imu command")
                elapsed = row.get("elapsed_s")
                if (type(elapsed) not in (float, int) or not math.isfinite(elapsed)
                        or elapsed < 0 or elapsed < previous_elapsed):
                    raise ValueError("expected nonnegative, nondecreasing finite elapsed_s")
                previous_elapsed = elapsed
                packet = bytes.fromhex(row["hex"])
                while index < len(intervals) and elapsed >= intervals[index].end_s:
                    index += 1
                    previous_tick = None
                active = index < len(intervals) and elapsed >= intervals[index].start_s
                if len(packet) != 20:
                    if "tick" in row or "accel" in row or "gyro" in row:
                        raise ValueError("decoded sample fields accompany a malformed packet")
                    unknown_packets += 1
                    if active:
                        intervals[index].unknown_packets += 1
                        previous_tick = None
                    continue
                sample = decode_raw(packet)
                raw = {"tick": sample.tick, "accel": list(sample.accel), "gyro": list(sample.gyro),
                       "magnetometer": list(sample.magnetometer)}
                if any(key in row and row[key] != value for key, value in raw.items()):
                    raise ValueError("stored IMU values disagree with the packet bytes")
                if not active:
                    continue
                item = intervals[index]
                if (previous_tick is None or sample.tick != (previous_tick + 1) % 65536
                        or elapsed - item.last_elapsed_s > 0.25):
                    item.segments += 1
                if item.samples == 0:
                    item.first_elapsed_s = elapsed
                item.samples += 1
                item.last_elapsed_s = elapsed
                previous_tick = sample.tick
                prompt = {"prompted_zone": item.prompted_zone} if item.prompted_zone else {}
                emit(output, event="sample", session=session, profile=alias, interval=index + 1,
                     segment=item.segments, elapsed_s=elapsed, **raw,
                     actual_zone=item.actual_zone, **prompt)
            except (ValueError, OverflowError) as error:
                raise ValueError(f"Capture line {number}: {error}") from error
    total = sum(item.samples for item in intervals)
    if not total:
        raise ValueError("No valid IMU packets fell within the confirmed intervals.")
    for i, item in enumerate(intervals, 1):
        emit(output, event="interval_summary", session=session, profile=profile, interval=i,
             **asdict(item))
    return {"session": session, "profile": profile, "labeled_samples": total,
            "intervals": len(intervals), "unknown_packets_in_capture": unknown_packets}


def annotate(capture: Path, labels: Path, destination: Path, session: str):
    if not session.strip():
        raise ValueError("Supply a stable session ID for this capture.")
    if destination.exists():
        raise FileExistsError(f"Choose a new output path. {destination} already exists.")
    intervals = intervals_from(labels)
    output = tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".hum-labels-",
                                         delete=False, mode="w", encoding="utf-8")
    temporary = Path(output.name)
    try:
        with output:
            report = write_labels(capture, output, intervals, session)
        if os.name == "nt":
            os.rename(temporary, destination)  # On Windows this fails if the target exists.
        else:
            os.link(temporary, destination)  # Atomic publish without replacing an existing file.
    finally:
        temporary.unlink(missing_ok=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="JSONL from hum-local imu")
    parser.add_argument("intervals", type=Path, help="observer's interval CSV")
    parser.add_argument("--session", required=True, help="stable identifier for the original brushing")
    parser.add_argument("--out", required=True, type=Path, help="new labeled JSONL file")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(annotate(args.capture, args.intervals, args.out, args.session)))
    except (OSError, ValueError, csv.Error) as error:
        print(f"hum-local labels: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
