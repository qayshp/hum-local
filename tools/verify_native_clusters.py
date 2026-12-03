"""Replay how Android 2.27.0 prepares synthetic Classic samples for its model."""

import argparse
from hashlib import file_digest
import json
import math
from pathlib import Path
import struct

from unicorn import UcError
from unicorn import arm64_const as arm

from verify_native_coverage import NativeLibrary, expect
from verify_native_stored import LIB_SHA256, fixture
from hum_local.stored_file import decode_stored_file


# ARM64 virtual addresses in the one verified build.
PARSE_FILE = 0x46963C
COMPUTE_CLUSTERS = 0x265794
WINDOW_SIZE = 12  # Fixed test parameter. The production value comes from the configured GRU.
INPUT_SAMPLE = struct.Struct("<3b5B")
NATIVE_SAMPLE = struct.Struct("<8fIB3x")
MODEL_SAMPLE = struct.Struct("<26f")
CLUSTER = struct.Struct("<QQ")
CPP_VECTOR = struct.Struct("<QQQ")
YAW = 2


class NativeClusters(NativeLibrary):
    def libc(self, cpu, address, size, context):
        name = self.imports_by_address[address]
        if name in ("fmodf", "expf"):
            first = self.float_argument(arm.UC_ARM64_REG_S0)
            value = (math.fmod(first, self.float_argument(arm.UC_ARM64_REG_S1))
                     if name == "fmodf" else math.exp(first))
            cpu.reg_write(arm.UC_ARM64_REG_S0, struct.unpack("<I", struct.pack("<f", value))[0])
        else:
            if name in ("pthread_mutex_lock", "pthread_mutex_unlock", "pthread_cond_broadcast"):
                result = 0  # There is only one emulated thread.
            elif name == "syscall" and cpu.reg_read(arm.UC_ARM64_REG_X0) == 178:  # ARM64 gettid
                result = 1
            elif name == "newlocale" and cpu.mem_read(cpu.reg_read(arm.UC_ARM64_REG_X1), 2) == b"C\0":
                result = 1  # Opaque C locale for native runtime initialization in these fixtures.
            else:
                return super().libc(cpu, address, size, context)
            cpu.reg_write(arm.UC_ARM64_REG_X0, result)
        cpu.reg_write(arm.UC_ARM64_REG_PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

    def float_argument(self, register):
        return struct.unpack("<f", struct.pack("<I", self.cpu.reg_read(register)))[0]

    def vector(self, address, element):
        begin, end, capacity = CPP_VECTOR.unpack(self.cpu.mem_read(address, CPP_VECTOR.size))
        if not begin <= end <= capacity or (end - begin) % element.size:
            raise ValueError("Unexpected native vector layout")
        return list(element.iter_unpack(self.cpu.mem_read(begin, end - begin))) if end > begin else []

    def preprocess(self, data):
        source = self.allocate(len(data))
        self.cpu.mem_write(source, data)
        parsed = self.allocate(0x78)
        self.call(PARSE_FILE, source, len(data), result=parsed)
        samples = parsed + 16  # StoredBrushing owns the vector of StdFeatures here.
        expect("native activity masks", [row[8] == 0 for row in self.vector(samples, NATIVE_SAMPLE)],
               [sample.active for sample in decode_stored_file(data, with_crc=False).samples])
        output = self.allocate(0x48)
        self.call(COMPUTE_CLUSTERS, samples, WINDOW_SIZE, result=output)
        clusters = self.vector(output, CLUSTER)
        windows = self.vector(output + 0x18, CPP_VECTOR)
        model_windows = []
        for begin, end, capacity in windows:
            expect("model window byte length", end - begin, WINDOW_SIZE * MODEL_SAMPLE.size)
            if end > capacity:
                raise ValueError("Unexpected native model window layout")
            model_windows.append(list(MODEL_SAMPLE.iter_unpack(self.cpu.mem_read(begin, end - begin))))
        normalized = self.vector(output + 0x30, NATIVE_SAMPLE)
        expect("remaining pause flags", [row[8] for row in normalized], [0] * 32)
        return clusters, normalized, model_windows


def classic(case):
    entries = []
    for position in range(80):
        active = position < 16 or position >= 64
        change_yaw = (case == "internal_pause" and not active) or (case == "active_sample" and position == 65)
        yaw = 65 if change_yaw else 10
        roll = -25 if position < 10 or position >= 68 else 35
        entries.append((active, INPUT_SAMPLE.pack(roll, 5, yaw, 1, 5, 8, 11, 21)))
    edge = (False, INPUT_SAMPLE.pack(60, -30, -88, 99, 90, 80, 70, 60))
    if case == "leading_pause":
        entries = [edge] * 5 + entries
    if case == "trailing_pause":
        entries += [edge] * 6
    blocks = bytearray()
    for start in range(0, len(entries), 8):
        group = entries[start:start + 8]
        blocks.append(sum(int(active) << index for index, (active, _) in enumerate(group)))
        for _, sample in group:
            blocks.extend(sample)
    return fixture(1, 2, len(entries), blocks)


def verify(library):
    cases = {}
    for case in ("baseline", "internal_pause", "active_sample", "leading_pause", "trailing_pause"):
        data = classic(case)
        active_ms = decode_stored_file(data, with_crc=False).active_time_ms
        expect("decoded active time", active_ms, 16000)
        library.seek(0)
        clusters, normalized, windows = NativeClusters(library).preprocess(data)
        expect("cluster bounds", clusters, [(0, 9), (10, 19)])
        expect("model window count", len(windows), 2)
        cases[case] = normalized, windows
        print(json.dumps({"case": case, "active_ms": active_ms, "clusters": clusters,
                          "first_normalized_yaw": normalized[0][YAW],
                          "window_yaw": [[round(sample[YAW], 4) for sample in window] for window in windows]}))

    baseline = cases["baseline"]
    expect("baseline normalized yaw", [row[YAW] for row in baseline[0]], [0.0] * 32)
    expect("baseline first window yaw", [row[YAW] for row in baseline[1][0]], [0.0] * WINDOW_SIZE)
    internal = cases["internal_pause"]
    expect("internal pause normalized yaw", [row[YAW] for row in internal[0]], [-110.0] * 32)
    expect("internal pause first window yaw", [row[YAW] for row in internal[1][0]], [0.0] * 3 + [-110.0] * 9)
    expect("changed active sample in the model window", cases["active_sample"][1][1][10][YAW], 110.0)
    expect("leading pause in the first window", cases["leading_pause"][1][0][3][YAW], 98.0)
    expect("trailing pause leaves the normalized samples and windows identical", cases["trailing_pause"], baseline)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="libkml_jni.so from the Android 2.27.0 ARM64 split")
    args = parser.parse_args()
    try:
        with args.library.open("rb") as library:
            expect("Android 2.27.0 library SHA-256", file_digest(library, "sha256").hexdigest(), LIB_SHA256)
            verify(library)
    except (OSError, UcError, ValueError) as error:
        parser.exit(1, f"Could not verify native clustering: {error}\n")


if __name__ == "__main__":
    main()
