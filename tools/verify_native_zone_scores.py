"""Replay zone-hint aggregation and score filtering on fictional Android 2.27.0 inputs."""

import argparse
from hashlib import file_digest
import json
from math import isnan
from pathlib import Path
import struct

from unicorn import UcError

from verify_native_coverage import NativeLibrary, expect
from verify_native_stored import LIB_SHA256


# ARM64 virtual addresses and C++ layouts in the verified Android build only.
GET_CLUSTER_HINTS = 0x2639AC
UPDATE_SCORES = 0x263D2C
VECTOR = struct.Struct("<QQQ")
CLUSTER = struct.Struct("<QQ")
ZONE = struct.Struct("<I")
SCORES = struct.Struct("<16f")
ENGAGED = b"\x01" + bytes(7)  # optional flag follows the 24-byte vector.


def put(native, data):
    address = native.allocate(len(data))
    native.cpu.mem_write(address, data)
    return address


def vector(native, data):
    if not data:
        return VECTOR.pack(0, 0, 0)
    begin = put(native, data)
    end = begin + len(data)
    return VECTOR.pack(begin, end, end)


def optional_vector(native, data):
    if data is None:
        return bytes(VECTOR.size + len(ENGAGED))
    return vector(native, data) + ENGAGED


def hints(native, choices):
    data = None if choices is None else b"".join(ZONE.pack(zone) for zone in choices)
    return optional_vector(native, data)


def cluster_hints(native, first_sample, end_sample, per_sample):
    cluster = put(native, CLUSTER.pack(first_sample, end_sample))
    input_hints = put(native, vector(native, b"".join(hints(native, row) for row in per_sample)))
    result = native.allocate(VECTOR.size + len(ENGAGED))
    native.call(GET_CLUSTER_HINTS, cluster, input_hints, result=result)
    record = native.cpu.mem_read(result, VECTOR.size + len(ENGAGED))
    if not record[VECTOR.size]:
        return None
    begin, end, capacity = VECTOR.unpack_from(record)
    if not begin <= end <= capacity or (end - begin) % ZONE.size or end - begin > 16 * ZONE.size:
        raise ValueError("Unexpected returned zone-hint vector")
    if end == begin:
        return ()
    return tuple(zone for (zone,) in ZONE.iter_unpack(native.cpu.mem_read(begin, end - begin)))


def filter_scores(native, rows, restrictions):
    raw = b"".join(SCORES.pack(*row) for row in rows)
    header = vector(native, raw)
    begin, _, _ = VECTOR.unpack(header)
    scores = put(native, header)
    data = None if restrictions is None else b"".join(hints(native, row) for row in restrictions)
    allowed = put(native, optional_vector(native, data))
    native.call(UPDATE_SCORES, scores, allowed)
    return tuple(SCORES.iter_unpack(native.cpu.mem_read(begin, len(raw))))


def test_scores(native):
    baseline_values = {2: 0.125, 5: 0.375, 9: 0.5}
    baseline = tuple(baseline_values.get(zone, 0.0) for zone in range(16))
    zeroes = (0.0,) * 16
    expect("absent restriction vector", filter_scores(native, (baseline,), None), (baseline,))
    unrestricted, excluded, subset, zero_mass = filter_scores(
        native, (baseline,) * 4, (None, (), (2, 5), (7,)))
    expect("absent cluster restriction", unrestricted, baseline)
    expect("empty cluster restriction", excluded, zeroes)
    expected_values = {2: 0.25, 5: 0.75}
    expected = tuple(expected_values.get(zone, 0.0) for zone in range(16))
    expect("subset restriction", subset, expected)
    expect("zero allowed mass produces NaN only for the allowed zone",
           tuple(index for index, score in enumerate(zero_mass) if isnan(score)), (7,))
    expect("zero allowed mass clears disallowed zones",
           tuple(score for index, score in enumerate(zero_mass) if index != 7), (0.0,) * 15)
    print(json.dumps({"score_cases": 5, "subset_zones": [2, 5], "subset_scores": [subset[2], subset[5]],
                      "zero_mass_nan_zones": [7]}))


def test_cluster_hints(native):
    per_sample = ((9,), (2, 5), None, (2,), (5,), (2, 5), (2, 5))
    expect("strict majority and exclusive end", cluster_hints(native, 1, 4, per_sample), (2,))
    expect("exact half with a missing sample yields no restriction", cluster_hints(native, 1, 5, per_sample), None)
    expect("several zones can each have a majority", cluster_hints(native, 4, 7, per_sample), (2, 5))
    print(json.dumps({"cluster_cases": 3, "majority_cutoff": "strictly greater than half",
                      "end_index": "exclusive", "multiple_majorities": True}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="libkml_jni.so from the Android 2.27.0 ARM64 split")
    args = parser.parse_args()
    try:
        with args.library.open("rb") as library:
            expect("Android 2.27.0 library SHA-256", file_digest(library, "sha256").hexdigest(), LIB_SHA256)
            library.seek(0)
            native = NativeLibrary(library)
            test_scores(native)
            test_cluster_hints(native)
    except (OSError, UcError, ValueError) as error:
        parser.exit(1, f"Could not verify native zone scores: {error}\n")


if __name__ == "__main__":
    main()
