"""Decode one reassembled Colgate file-transfer brushing (offline, no BLE writes)."""

from dataclasses import asdict, dataclass
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
from zlib import crc32


class StoredFileError(ValueError):
    """Invalid, incomplete or unsupported stored-brushing file."""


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
        raise StoredFileError(f"Unsupported file family {family_id}, version {version}")
    if payload_size < 9:
        raise StoredFileError("Incomplete nine-byte brushing header")
    timestamp, status, count, period = struct.unpack_from("<IBHH", data, 6)
    if period != 500:
        raise StoredFileError(f"Unsupported sample period {period} ms")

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
    result["timestamp_utc"] = datetime.fromtimestamp(value.timestamp_seconds, timezone.utc).isoformat()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
