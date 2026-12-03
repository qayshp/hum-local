"""Join observer-confirmed surfaces to a Classic file with explicit time uncertainty."""

import argparse
from bisect import bisect_right
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile

from .labels import emit, intervals_from
from .stored_file import ACCELERATION_FIELDS, ANGLE_FIELDS, decode_stored_file


def _seconds(value: str | int | float | Decimal) -> Decimal:
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Times must be finite numbers of seconds.") from error
    if not result.is_finite() or not math.isfinite(float(result)):
        raise ValueError("Times must be finite numbers of seconds.")
    return result


def _rows(record, observations, low, high, guard):
    ranges = [(_seconds(item.start_s), _seconds(item.end_s), item) for item in observations]
    ends = [end for _, end, _ in ranges]
    period = Decimal(record.sample_period_ms) / 1000
    for index, sample in enumerate(record.samples):
        earliest = low + index * period
        latest = high + (index + 1) * period
        position = bisect_right(ends, earliest)
        label = {}
        if not sample.active:
            state = "paused"
        elif position == len(ranges) or latest <= ranges[position][0]:
            state = "unobserved"
        else:
            start, end, observation = ranges[position]
            if earliest >= start + guard and latest <= end - guard:
                state = "labeled"
                label["actual_zone"] = observation.actual_zone
                if observation.prompted_zone is not None:
                    label["prompted_zone"] = observation.prompted_zone
            else:
                state = "ambiguous"
        yield dict(event="sample", index=index, state=state, active=sample.active,
                   stored_start_ms=index * record.sample_period_ms,
                   stored_end_ms=(index + 1) * record.sample_period_ms,
                   earliest_host_start_s=float(earliest), latest_host_end_s=float(latest),
                   angles_degrees=sample.angles_degrees, scaled_channels=sample.scaled_channels,
                   **label)


def join_stored_labels(
    frame: Path, observer_csv: Path, destination: Path, *,
    offset_min_s: str | float, offset_max_s: str | float, guard_s: str | float = "0",
) -> dict:
    """Assign a zone only when every allowed alignment puts the whole sample inside one interval."""
    low, high, guard = map(_seconds, (offset_min_s, offset_max_s, guard_s))
    if low > high or guard < 0:
        raise ValueError("Expected offset_min_s <= offset_max_s and guard_s >= 0.")
    with frame.open("rb") as stream:
        data = stream.read(10251)
    record = decode_stored_file(data)
    if record.family != "Classic" or record.header_status != 0:
        raise ValueError("Expected a complete Classic session with status zero.")
    observations = intervals_from(observer_csv)

    if destination.exists():
        raise FileExistsError(f"Choose a new output path. {destination} already exists.")
    output = tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".hum-stored-labels-",
                                         delete=False, mode="w", encoding="utf-8")
    temporary = Path(output.name)
    meta = dict(frame_sha256=hashlib.sha256(data).hexdigest(), family=record.family,
                version=record.version, timestamp_seconds=record.timestamp_seconds,
                period_ms=record.sample_period_ms, offset_min_s=float(low), offset_max_s=float(high),
                guard_s=float(guard))
    counts = dict(labeled=0, paused=0, ambiguous=0, unobserved=0)
    try:
        with output:
            emit(output, event="stored_label_join", **meta, angles=ANGLE_FIELDS,
                 variability=ACCELERATION_FIELDS)
            for row in _rows(record, observations, low, high, guard):
                counts[row["state"]] += 1
                emit(output, **row)
            report = dict(**meta, samples=counts,
                          milliseconds={state: count * record.sample_period_ms
                                        for state, count in counts.items()})
            emit(output, event="summary", **report)
        if os.name == "nt":
            os.rename(temporary, destination)
        else:
            os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path, help="the original CRC-bearing .brush file")
    parser.add_argument("observer_csv", type=Path, help="independently observed intervals on the host clock")
    parser.add_argument("--offset-min", required=True, help="earliest host time of stored sample zero, in seconds")
    parser.add_argument("--offset-max", required=True, help="latest host time of stored sample zero, in seconds")
    parser.add_argument("--guard", default="0", help="seconds excluded on each edge of observed intervals")
    parser.add_argument("--out", required=True, type=Path, help="new JSON Lines file")
    args = parser.parse_args(argv)
    try:
        report = join_stored_labels(args.frame, args.observer_csv, args.out,
                                    offset_min_s=args.offset_min, offset_max_s=args.offset_max,
                                    guard_s=args.guard)
    except (OSError, ValueError, csv.Error) as error:
        print(f"hum-local stored labels: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
