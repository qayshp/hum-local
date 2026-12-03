"""Replay an invented Hum recording through the original Android ARM64 scorer."""

import argparse
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import struct
import sys
from time import monotonic_ns, time_ns
from zlib import crc32

from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_CODE, UcError
from unicorn import arm64_const as arm

from verify_native_clusters import NativeClusters
from verify_native_coverage import NativeCheckup, ZONE_NAMES, expect
from verify_native_stored import BASE, CALLS, LIB_SHA256
from hum_local.stored_file import decode_stored_file
from hum_local.surfaces import default_checkup

sys.path.insert(0, str(Path(__file__).resolve().parent / "bluetooth-lab"))
from stock_classic_fixture import stock_classic_frame


VERSIONS = {
    LIB_SHA256: "2.27.0",
    "0e3bcb052798346c2db9a4380b043711fb7f6182b2b6dedef69432a74b26f13f": "2.16.0",
}
CREATE_PROCESSOR = 0x2293E4
PROCESS_BRUSHING = 0x22F880
GET_PROCESSED = 0x22E2C4
TO_GENERIC = 0x1AFDC8
GET_RNN_RESULT = 0x43572C
ONCE_TRAMPOLINE = CALLS + 0x11000
MODEL_SIZE = 400_000
MODEL_INPUTS = 26
MODEL_HIDDEN = 150
MODEL_WINDOW = 12
MODEL_BIAS = 8.0
NATIVE_DURATION_MS = 15_500
EARLY_PASSES = ((0, 40), (45, 30))
LATE_PASSES = ((80, 25), (110, 45))
EXPECTED_PASSES = {
    3: {"LoMolRiOcc": EARLY_PASSES, "UpIncInt": LATE_PASSES},
    15: {"UpIncInt": EARLY_PASSES, "UpIncExt": LATE_PASSES},
}


class NativeStoredReplay(NativeClusters, NativeCheckup):
    """Run the fixed fixture in the one-threaded native verification environment."""

    def __init__(self, library):
        self.thread_values = {}
        self.scores = []
        super().__init__(library)
        self.console = self.install_console(library)
        # Save LR, call the initializer in x1, restore LR and return 0.
        self.cpu.mem_write(ONCE_TRAMPOLINE, struct.pack(
            "<5I", 0xF81F0FFE, 0xD63F0020, 0xF84107FE, 0xD2800000, 0xD65F03C0,
        ))
        entry = BASE + GET_RNN_RESULT
        self.cpu.hook_add(UC_HOOK_CODE, self.observe_scores, begin=entry, end=entry)

    def put(self, data):
        address = self.allocate(len(data))
        self.cpu.mem_write(address, data)
        return address

    def install_console(self, library):
        elf = ELFFile(library)
        symbols = elf.get_section_by_name(".dynsym")
        files = {"stdout": self.allocate(8), "stderr": self.allocate(8)}
        slots = {name: self.put(struct.pack("<Q", address)) for name, address in files.items()}
        for relocation in elf.get_section_by_name(".rela.dyn").iter_relocations():
            symbol = symbols.get_symbol(relocation["r_info_sym"]).name
            if symbol in slots:
                self.cpu.mem_write(BASE + relocation["r_offset"], struct.pack("<Q", slots[symbol]))
        return {files["stdout"]: 1, files["stderr"]: 2}

    def libc(self, cpu, address, size, context):
        name = self.imports_by_address[address]
        first = cpu.reg_read(arm.UC_ARM64_REG_X0)
        second = cpu.reg_read(arm.UC_ARM64_REG_X1)
        if name == "calloc":
            # The arena supplies fresh zeroed memory and never reuses an allocation.
            result = self.allocate(first * second)
        elif name == "clock_gettime":
            clock = {0: time_ns, 1: monotonic_ns}.get(first)
            if clock is None:
                raise ValueError(f"Unexpected native clock {first}")
            cpu.mem_write(second, struct.pack("<qq", *divmod(clock(), 1_000_000_000)))
            result = 0
        elif name == "localtime_r":
            seconds, = struct.unpack("<q", cpu.mem_read(first, 8))
            stamp = datetime.fromtimestamp(seconds, timezone.utc)
            weekday = (stamp.weekday() + 1) % 7
            cpu.mem_write(second, struct.pack(
                "<9i4xqQ", stamp.second, stamp.minute, stamp.hour, stamp.day,
                stamp.month - 1, stamp.year - 1900, weekday,
                stamp.timetuple().tm_yday - 1, 0, 0, 0,
            ))
            result = second
        elif name == "pthread_once":
            state, = struct.unpack("<I", cpu.mem_read(first, 4))
            if state == 0:
                cpu.mem_write(first, struct.pack("<I", 2))
                cpu.reg_write(arm.UC_ARM64_REG_PC, ONCE_TRAMPOLINE)
                return
            expect("initialized pthread_once state", state, 2)
            result = 0
        elif name == "pthread_key_create":
            key = len(self.thread_values)
            self.thread_values[key] = 0
            cpu.mem_write(first, struct.pack("<I", key))
            result = 0
        elif name == "pthread_getspecific":
            result = self.thread_values[first]
        elif name == "pthread_setspecific":
            expect("allocated thread key", first in self.thread_values, True)
            self.thread_values[first] = second
            result = 0
        elif name == "pthread_mutexattr_init":
            cpu.mem_write(first, bytes(4))
            result = 0
        elif name == "pthread_mutexattr_settype":
            expect("known mutex type", second in (0, 1, 2), True)
            cpu.mem_write(first, struct.pack("<I", second))
            result = 0
        elif name == "pthread_mutex_init":
            cpu.mem_write(first, bytes(40))
            result = 0
        elif name in ("pthread_mutexattr_destroy", "__cxa_atexit"):
            # Mutexes and destructor registrations expire with the isolated arena.
            result = 0
        elif name == "fileno":
            result = self.console[first]
        elif name == "isatty":
            expect("log descriptor", first in self.console.values(), True)
            result = 0
        elif name == "__android_log_write":
            result = 1  # Sink for native diagnostic output from the fixed test.
        else:
            return super().libc(cpu, address, size, context)
        cpu.reg_write(arm.UC_ARM64_REG_X0, result)
        cpu.reg_write(arm.UC_ARM64_REG_PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

    def observe_scores(self, cpu, _address, _size, _context):
        # The native result getter returns the 16 floats stored at this offset.
        address = cpu.reg_read(arm.UC_ARM64_REG_X0) + 0x3B8
        self.scores.append(struct.unpack("<16f", cpu.mem_read(address, 64)))

    def replay(self, frame, weights, angle, speed, validator):
        stored = decode_stored_file(frame)
        begin = self.put(weights)
        end = begin + len(weights)
        model_vector = self.put(struct.pack("<QQQ", begin, end, end))
        processor_slot = self.allocate(8)
        self.call(CREATE_PROCESSOR, model_vector, self.put(angle), len(angle),
                  self.put(speed), len(speed), self.put(validator), len(validator),
                  result=processor_slot, instruction_limit=25_000_000)
        processor, = struct.unpack("<Q", self.cpu.mem_read(processor_slot, 8))
        if not processor:
            raise ValueError("Native processor construction returned a null pointer")

        # The Java reader strips the validated transport CRC before native parsing.
        raw = frame[:-4]
        wrapped = self.allocate(8)
        self.scores.clear()
        self.call(PROCESS_BRUSHING, processor, self.put(raw), len(raw), result=wrapped,
                  instruction_limit=40_000_000)
        if not any(self.cpu.mem_read(wrapped, 8)):
            raise ValueError("Native processing returned a null pointer")
        typed = self.call(GET_PROCESSED, wrapped)
        generic = self.call(TO_GENERIC, 0, 0, typed, 0)
        processed = json.loads(self.to_json(generic))
        overall, zones = self.checkup(generic, start=stored.timestamp_seconds,
                                     duration_ms=NATIVE_DURATION_MS)
        return processed, overall, zones


def fixture_weights(peak):
    model = bytearray(MODEL_SIZE)
    model[0] = 0x55
    struct.pack_into("<I", model, 1, len(model))
    model[9] = 3
    model[13:16] = bytes((MODEL_INPUTS, len(ZONE_NAMES), MODEL_HIDDEN))
    model[18] = MODEL_WINDOW
    # Recurrent and input matrices, gate biases, then input offsets and scales.
    gate_floats = 3 * MODEL_HIDDEN * (MODEL_HIDDEN + MODEL_INPUTS + 1)
    scale_offset = 64 + 4 * (gate_floats + MODEL_INPUTS)
    struct.pack_into("<26f", model, scale_offset, *([1.0] * MODEL_INPUTS))
    bias_offset = scale_offset + 4 * MODEL_INPUTS
    struct.pack_into("<f", model, bias_offset + 4 * peak, MODEL_BIAS)
    struct.pack_into("<I", model, 5, crc32(model))
    return bytes(model)


def fixture_configs():
    angles = {"version": 1, "revision": 0, "threshold": 1.0}
    speeds = {"version": 1, "revision": 0}
    for zone in ZONE_NAMES:
        angles[zone] = {"centers": [[0.0, 0.0]], "gains": [[1.0, 1.0]], "weight": [1]}
        speeds[zone] = {"min_stdx": 0.0, "max_stdx": 999.0}
    angle = json.dumps(angles).encode()
    return angle, json.dumps(speeds).encode(), angle


def verify_scores(scores, peak):
    expect("native inference windows", len(scores), 4)
    expected_peak = math.exp(MODEL_BIAS) / (math.exp(MODEL_BIAS) + len(ZONE_NAMES) - 1)
    for row in scores:
        expect("finite softmax probabilities", all(math.isfinite(value) for value in row), True)
        expect("winning index", max(range(len(row)), key=row.__getitem__), peak)
        expect("normalized softmax", math.isclose(sum(row), 1.0, abs_tol=1e-6), True)
        expect("winning probability", math.isclose(row[peak], expected_peak, abs_tol=1e-6), True)


def replay_case(native, frame, peak):
    processed, overall, zones = native.replay(frame, fixture_weights(peak), *fixture_configs())
    verify_scores(native.scores, peak)
    passes = {
        zone: tuple((entry["pass_datetime"], entry["effective_time"]) for entry in processed[zone]["passes"])
        for zone in ZONE_NAMES if processed[zone]["passes"]
    }
    expect("native pass assignments and timing", passes, EXPECTED_PASSES[peak])
    expect("native whole-mouth checkup", overall, 13)
    expect("native checkup in all 16 zones",
           zones, {zone: 100 if zone in passes else 0 for zone in ZONE_NAMES})
    local = default_checkup(processed)
    expect("Hum Local whole-mouth checkup", local["coverage_percent"], overall)
    expect("Hum Local checkup in all 16 zones", local["zone_percent"], zones)
    return {
        "inference_windows": len(native.scores),
        "winning_model_index": peak,
        "whole_mouth_coverage_percent": overall,
        "duration_ms": NATIVE_DURATION_MS,
        "zone_coverage_percent": zones,
        "processed": processed,
    }


def replay_library(library, frame):
    with library.open("rb") as stream:
        sha = file_digest(stream, "sha256").hexdigest()
        if sha not in VERSIONS:
            raise ValueError("Use libkml_jni.so from the archived Android 2.16.0 or 2.27.0 ARM64 APK")
        stream.seek(0)
        native = NativeStoredReplay(stream)
    return VERSIONS[sha], [replay_case(native, frame, peak) for peak in EXPECTED_PASSES]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("libraries", nargs="+", type=Path, help="original Android ARM64 libkml_jni.so")
    parser.add_argument("--frame", type=Path, help="optional copy of the fixed synthetic .brush file")
    args = parser.parse_args()
    try:
        frame = stock_classic_frame()
        if args.frame:
            with args.frame.open("rb") as stream:
                supplied = stream.read(len(frame) + 1)
            expect("input is the unmodified synthetic Bluetooth fixture", supplied == frame, True)
            frame = supplied
        results = {}
        for library in args.libraries:
            version, cases = replay_library(library, frame)
            if version in results:
                raise ValueError(f"Supply one library for Android {version}")
            if results:
                expect("matching results across the supplied libraries", cases, next(iter(results.values())))
            results[version] = cases
    except (OSError, UcError, ValueError) as error:
        parser.exit(1, f"Could not verify the native stored replay. {error}\n")
    print(json.dumps({
        "synthetic_frame_sha256": sha256(frame).hexdigest(),
        "android_versions": results,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
