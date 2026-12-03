"""Decode one reassembled Colgate file-transfer brushing (offline, no BLE writes)."""

from dataclasses import asdict, dataclass
import argparse
from datetime import datetime, timezone
from itertools import groupby
import json
from operator import attrgetter
from pathlib import Path
import struct
from zlib import crc32


class StoredFileError(ValueError):
    """Invalid, incomplete or unsupported stored-brushing file."""


class UnsupportedStoredFile(StoredFileError):
    """The framed brushing file uses a format that this decoder cannot interpret."""


ANGLE_FIELDS = ("roll", "pitch", "yaw")
ACCELERATION_FIELDS = ("std_acc_x", "std_acc_y", "std_acc_z",
                       "std_acc_x_plus_acc_y", "std_acc_y_plus_acc_z")


@dataclass(frozen=True)
class FeatureSample:
    active: bool
    angles_degrees: tuple[int, ...]
    scaled_channels: tuple[int, ...]
    secondary_flag: bool | None


@dataclass(frozen=True)
class StoredFile:
    family: str
    version: int
    timestamp_seconds: int
    header_status: int
    sample_count: int
    sample_period_ms: int
    sample_span_ms: int | None
    active_time_ms: int | None
    samples: tuple[FeatureSample, ...]


@dataclass(frozen=True)
class ActivityInterval:
    """Half-open interval in milliseconds from the first stored sample."""

    active: bool
    start_ms: int
    end_ms: int

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


@dataclass(frozen=True)
class ActivitySummary:
    active_bout_count: int
    longest_active_bout_ms: int
    inactive_time_ms: int
    internal_pause_count: int
    internal_pause_time_ms: int
    intervals: tuple[ActivityInterval, ...]


def summarize_activity(record: StoredFile) -> ActivitySummary | None:
    """Summarize native active/pause flags. Adopt and nonzero statuses lack this sequence."""
    if record.header_status != 0 or record.family not in ("Classic", "Glimmer"):
        return None

    intervals = []
    start_ms = 0
    for active, samples in groupby(record.samples, key=attrgetter("active")):
        end_ms = start_ms + sum(1 for _ in samples) * record.sample_period_ms
        intervals.append(ActivityInterval(active, start_ms, end_ms))
        start_ms = end_ms
    active_spans = [interval.duration_ms for interval in intervals if interval.active]
    inactive_time = sum(interval.duration_ms for interval in intervals if not interval.active)
    # Edge inactivity is real recorded time. An interruption needs activity on both sides.
    pauses = [interval.duration_ms for interval in intervals[1:-1] if not interval.active]
    return ActivitySummary(len(active_spans), max(active_spans, default=0), inactive_time,
                           len(pauses), sum(pauses), tuple(intervals))


def _features(body: bytes, count: int, mask_bytes: int) -> tuple[FeatureSample, ...]:
    blocks = (count + 7) // 8
    expected = count * 8 + blocks * mask_bytes
    if len(body) != expected:
        raise StoredFileError(f"Feature data has {len(body)} bytes, expected {expected}")

    samples = []
    offset = 0
    for first in range(0, count, 8):
        active_mask = body[offset]
        second_mask = body[offset + 1] if mask_bytes == 2 else None
        offset += mask_bytes
        for bit in range(min(8, count - first)):
            values = struct.unpack_from("<3b5B", body, offset)
            if any(abs(value) > 90 for value in values[:3]):
                raise StoredFileError(f"Angle outside encoded range in sample {first + bit}")
            mask = 1 << bit
            samples.append(FeatureSample(
                active=bool(active_mask & mask),
                angles_degrees=tuple(value * 2 for value in values[:3]),
                scaled_channels=tuple(value * 5 for value in values[3:]),
                secondary_flag=bool(second_mask & mask) if second_mask is not None else None,
            ))
            offset += 8
    return tuple(samples)


def decode_stored_file(data: bytes, *, with_crc: bool = True) -> StoredFile:
    """Accept header + payload + LE CRC32, or just the native file with with_crc=False."""
    if len(data) < 6:
        raise StoredFileError("A stored-brushing file starts with a six-byte generic header")
    family_id, version, payload_size = struct.unpack_from("<BBI", data)
    if payload_size > 10240:
        raise StoredFileError("Payload exceeds the app's 10240-byte file-transfer limit")
    end = 6 + payload_size
    if len(data) != end + (4 if with_crc else 0):
        raise StoredFileError("Length does not match header, payload and selected CRC mode")
    if with_crc and crc32(data[:end]) != int.from_bytes(data[end:], "little"):
        raise StoredFileError("Stored-brushing CRC32 mismatch")

    families = {(1, 2): "Classic", (3, 1): "Glimmer", (4, 1): "Adopt"}
    family = families.get((family_id, version))
    if family is None:
        raise UnsupportedStoredFile(f"Unsupported file family {family_id}, version {version}")
    if payload_size < 9:
        raise StoredFileError("Incomplete nine-byte brushing header")
    timestamp, status, count, period = struct.unpack_from("<IBHH", data, 6)

    samples = ()
    active_time = span = None
    body = data[15:end]
    if status == 0:
        span = count * period
        if family == "Adopt":
            if len(body) != (2 if count else 0):
                raise StoredFileError("Unexpected Adopt summary length")
            excluded_count = int.from_bytes(body, "little")
            if excluded_count > count:
                raise StoredFileError("Adopt duration would be negative")
            active_time = (count - excluded_count) * period
        else:
            samples = _features(body, count, 2 if family == "Glimmer" else 1)
            active_time = sum(sample.active for sample in samples) * period
    if period != 500:
        raise UnsupportedStoredFile(f"Unsupported sample period {period} ms")
    return StoredFile(family, version, timestamp, status, count, period, span, active_time, samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="binary file for one reassembled brushing")
    parser.add_argument("--without-crc", action="store_true", help="input contains the native header and payload only")
    parser.add_argument("--samples", action="store_true", help="include each decoded motion sample")
    args = parser.parse_args()
    try:
        with args.file.open("rb") as stream:
            packet = stream.read(10251)
        value = decode_stored_file(packet, with_crc=not args.without_crc)
    except (OSError, StoredFileError) as exc:
        parser.exit(1, f"Could not decode stored brushing: {exc}\n")
    result = asdict(value)
    if not args.samples:
        del result["samples"]
    summary = summarize_activity(value)
    result["activity"] = asdict(summary) if summary is not None else None
    if summary is not None:
        if args.samples:
            result["sample_fields"] = {"angles_degrees": ANGLE_FIELDS, "scaled_channels": ACCELERATION_FIELDS}
        else:
            del result["activity"]["intervals"]
    result["timestamp_utc"] = datetime.fromtimestamp(value.timestamp_seconds, timezone.utc).isoformat()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
