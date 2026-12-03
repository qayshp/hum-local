"""Compare Android 2.27.0 pass timing against synthetic, already assigned sample ranges."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import struct

from unicorn import UcError

from verify_native_coverage import NativeCheckup, SESSION_START, ZONE_NAMES, expect
from verify_native_stored import LIB_SHA256


KPI_FROM_PROCESSORS = 0x26B5A0
COMPUTE_PROCESSED_BRUSHING = 0x244248
TO_PROCESSED_BRUSHING = 0x1AFDC8
SAMPLE = struct.pack("<8fIB3x", 10, 5, 0, 15, 25, 35, 45, 55, 0, 0)


def vector(process, payload):
    if not payload:
        return bytes(24)
    start = process.allocate(len(payload))
    process.cpu.mem_write(start, payload)
    end = start + len(payload)
    return struct.pack("<QQQ", start, end, end)


def processed_passes(process, sample_count, assignments, supplied_duration_ms):
    """Construct the native input after classification, with invented ranges and empty KPI inputs."""
    ranges = bytearray()
    zones = bytearray()
    for start, end, zone in assignments:
        ranges.extend(struct.pack("<QQ", start, end))
        zones.extend(struct.pack("<I", ZONE_NAMES.index(zone)))
    built = process.allocate(0xA0)
    process.cpu.mem_write(built, struct.pack("<Q", SESSION_START)
                          + vector(process, SAMPLE * sample_count)
                          + vector(process, bytes(ranges))
                          + vector(process, bytes(zones)))

    # Zero-valued angle and speed settings are the test inputs to the original
    # constructor. No conclusion is drawn about the stock app's KPI ratings.
    kpi_angle = process.allocate(0x1D8)
    kpi_speed = process.allocate(0x400)
    kpi = process.allocate(0x800)
    process.call(KPI_FROM_PROCESSORS, kpi, kpi_angle, kpi_speed)
    typed = process.allocate(0xD0)
    process.call(COMPUTE_PROCESSED_BRUSHING, kpi, built, 0, supplied_duration_ms or 0,
                 int(supplied_duration_ms is not None), result=typed)

    start_s, duration_ms = struct.unpack("<Qq", process.cpu.mem_read(typed, 16))
    generic = process.call(TO_PROCESSED_BRUSHING, 0, 0, typed, 0)
    serialized = json.loads(process.to_json(generic))
    expect("native JSON schema version", serialized["version"], 1)
    expect("separate session timestamp", start_s, SESSION_START)
    passes = {zone: [(item["pass_datetime"], item["effective_time"]) for item in serialized[zone]["passes"]]
              for zone in ZONE_NAMES if serialized[zone]["passes"]}
    return duration_ms, passes


def verify(process):
    lower = "LoMolLeOcc"
    upper = "UpMolLeOcc"
    repeated = [(1, 3, lower), (3, 5, upper), (6, 7, lower)]
    expected = {lower: [(5, 10), (30, 5)], upper: [(15, 10)]}
    cases = (
        ("no-assigned-pass", 8, [], None, 0, {}),
        ("single-sample-at-start", 2, [(0, 1, upper)], None, 500, {upper: [(0, 5)]}),
        ("unassigned-gaps-and-repeated-zone", 10, repeated, None, 3500, expected),
        ("explicit-longer-session", 10, repeated, 6500, 6500, expected),
        ("explicit-shorter-session", 10, repeated, 1250, 1250, expected),
    )
    for name, count, assignments, supplied, expected_duration, expected_passes in cases:
        duration, passes = processed_passes(process, count, assignments, supplied)
        expect(f"{name} session duration", duration, expected_duration)
        expect(f"{name} saved pass offset and duration in tenths of a second", passes, expected_passes)
        print(json.dumps({"case": name, "duration_ms": duration, "passes_start_and_length_ds": passes}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="libkml_jni.so from the Android 2.27.0 ARM64 split")
    args = parser.parse_args()
    try:
        with args.library.open("rb") as stream:
            expect("Android 2.27.0 library SHA-256", file_digest(stream, "sha256").hexdigest(), LIB_SHA256)
            stream.seek(0)
            verify(NativeCheckup(stream))
    except (OSError, UcError, ValueError) as error:
        parser.exit(1, f"Could not verify native pass timing: {error}\n")


if __name__ == "__main__":
    main()
