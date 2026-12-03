"""Replay the repository's synthetic coverage cases using the Android 2.27.0 library."""

import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
from time import monotonic

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc, UcError
from unicorn import arm64_const as arm

from verify_native_stored import BASE, CALLS, DATA, LIB_SHA256, STOP


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "native-coverage-default.json"
FIXTURE = ROOT / "tests" / "fixtures" / "native-processed-v1.json"
SESSION_START = 1700000000
SESSION_DURATION_MS = 120000
ZONE_NAMES = (
    "LoMolLeOcc", "LoMolLeExt", "LoMolLeInt", "LoMolRiOcc", "LoMolRiExt", "LoMolRiInt",
    "LoIncExt", "LoIncInt", "UpMolLeOcc", "UpMolLeExt", "UpMolLeInt", "UpMolRiOcc",
    "UpMolRiExt", "UpMolRiInt", "UpIncExt", "UpIncInt",
)


def expect(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


class NativeLibrary:
    """Load the verified Android library into an isolated ARM64 process."""

    def __init__(self, library):
        self.cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.cpu.mem_map(BASE, 0x620000)
        self.cpu.mem_map(CALLS, 0x600000)
        self.cpu.reg_write(arm.UC_ARM64_REG_TPIDR_EL0, DATA)
        self.cpu.reg_write(arm.UC_ARM64_REG_SP, DATA + 0x540000)
        self.heap = DATA + 0x8000
        self.allocations = {}
        imports = {}
        elf = ELFFile(library)
        for segment in elf.iter_segments():
            if segment["p_type"] == "PT_LOAD":
                self.cpu.mem_write(BASE + segment["p_vaddr"], segment.data())
        symbols = elf.get_section_by_name(".dynsym")
        for section in (".rela.dyn", ".rela.plt"):
            for relocation in elf.get_section_by_name(section).iter_relocations():
                addend = relocation["r_addend"]
                if relocation["r_info_type"] == 1027:  # R_AARCH64_RELATIVE
                    address = BASE + addend
                else:
                    symbol = symbols.get_symbol(relocation["r_info_sym"])
                    if symbol["st_shndx"] == "SHN_UNDEF":
                        address = imports.setdefault(symbol.name, CALLS + 4 * len(imports))
                    else:
                        address = BASE + symbol["st_value"] + addend
                self.cpu.mem_write(BASE + relocation["r_offset"], struct.pack("<Q", address))
        self.imports_by_address = {address: name for name, address in imports.items()}
        self.cpu.hook_add(UC_HOOK_CODE, self.libc, begin=CALLS, end=CALLS + 4 * len(imports) - 1)

    def allocate(self, size):
        address = self.heap
        self.heap += (max(1, size) + 15) & ~15
        if self.heap >= DATA + 0x500000:
            raise ValueError("Fixture exceeded the emulated process heap")
        self.allocations[address] = size
        return address

    def libc(self, cpu, address, _size, _context):
        name = self.imports_by_address[address]
        a, b, size = (cpu.reg_read(reg) for reg in (
            arm.UC_ARM64_REG_X0, arm.UC_ARM64_REG_X1, arm.UC_ARM64_REG_X2))
        if name == "malloc":
            result = self.allocate(a)
        elif name == "realloc":
            result = self.allocate(b)
            if a:
                cpu.mem_write(result, bytes(cpu.mem_read(a, min(b, self.allocations[a]))))
        elif name in ("memcpy", "memmove"):
            cpu.mem_write(a, bytes(cpu.mem_read(b, size)))
            result = a
        elif name == "memset":
            cpu.mem_write(a, bytes([b & 255]) * size)
            result = a
        elif name == "memcmp":
            first, second = bytes(cpu.mem_read(a, size)), bytes(cpu.mem_read(b, size))
            result = (first > second) - (first < second)
        elif name == "strlen":
            result = bytes(cpu.mem_read(a, 65536)).index(0)
        elif name == "free":
            result = 0  # Fixed corpus uses a bounded arena discarded at process exit.
        else:
            raise ValueError(f"Unexpected native import {name}")
        cpu.reg_write(arm.UC_ARM64_REG_X0, result)
        cpu.reg_write(arm.UC_ARM64_REG_PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

    def call(self, entry, *arguments, result=0, instruction_limit=1_500_000):
        for index, value in enumerate(arguments):
            self.cpu.reg_write(getattr(arm, f"UC_ARM64_REG_X{index}"), value)
        self.cpu.reg_write(arm.UC_ARM64_REG_X8, result)
        self.cpu.reg_write(arm.UC_ARM64_REG_LR, STOP)
        self.cpu.emu_start(BASE + entry, STOP, count=instruction_limit)
        expect(f"return from {entry:#x}", self.cpu.reg_read(arm.UC_ARM64_REG_PC), STOP)
        return self.cpu.reg_read(arm.UC_ARM64_REG_X0)


class NativeCheckup(NativeLibrary):
    """Invoke the original serializer and public checkup API."""

    def __init__(self, library):
        super().__init__(library)
        config = self.call(0x1A1B08, 0, 0)  # new CheckupCalculatorConfig()
        self.calculator = self.call(0x1DBABC, 0, 0, config, 0)

    def to_json(self, brushing):
        output = DATA + 0x3000
        self.call(0x49722C, brushing, result=output)
        string = bytes(self.cpu.mem_read(output, 24))
        if string[0] & 1:  # libc++ allocated string
            size, address = struct.unpack_from("<QQ", string, 8)
            return bytes(self.cpu.mem_read(address, size))
        return string[1:1 + (string[0] >> 1)]

    def empty_brushing(self):
        typed = DATA + 0x4000
        self.call(0x230368, typed, SESSION_START, 0, SESSION_DURATION_MS)
        generic = self.call(0x1AFDC8, 0, 0, typed, 0)  # ProcessedBrushing16.toProcessedBrushing
        return json.loads(self.to_json(generic))

    def from_json(self, value):
        source, result = DATA + 0x5000, DATA + 0x6000
        encoded = json.dumps(value, separators=(",", ":")).encode()
        if len(encoded) >= result - source:
            raise ValueError("Unexpectedly large synthetic brushing")
        self.cpu.mem_write(source, encoded)
        self.call(0x496B60, source, len(encoded), SESSION_START, SESSION_DURATION_MS, result=result)
        return result

    def percentage(self, owner, getter):
        percentage = self.call(getter, 0, 0, owner, 0)
        return self.call(0x19E8A0, 0, 0, percentage, 0)  # Percentage.value

    def checkup(self, brushing, *, start=SESSION_START, duration_ms=SESSION_DURATION_MS):
        result = self.call(0x1DC00C, 0, 0, self.calculator, 0, brushing, 0)
        expect("session start", self.call(0x1A7278, 0, 0, result, 0), start)
        expect("session duration", self.call(0x1A7280, 0, 0, result, 0), duration_ms)
        vector = self.call(0x1A7760, 0, 0, result, 0)  # getCheckupByZoneVector
        expect("zone count", self.call(0x200110, 0, 0, vector, 0), len(ZONE_NAMES))
        percentages = {}
        for index in range(len(ZONE_NAMES)):
            pair = self.call(0x201AD0, 0, 0, vector, 0, index)
            code = self.call(0x1FE90C, 0, 0, pair, 0)
            zone = self.call(0x1FE938, 0, 0, pair, 0)
            percentages[ZONE_NAMES[code]] = self.percentage(zone, 0x1A2014)
        return self.percentage(result, 0x1A6900), percentages


def verify_cases(process, evidence, fixture):
    empty = process.empty_brushing()
    for case in evidence["cases"]:
        name = case["case"]
        data = copy.deepcopy(empty)
        if name == "custom-expected":
            data["LoMolLeOcc"]["expected_time"] = 100
        start = {"decisecond-epoch": 17000000000, "unix-seconds": 1700000000}.get(name, 0)
        for index, (zone, duration) in enumerate(case["passes_ds"]):
            data[zone]["passes"].append({"pass_datetime": start + index * 60, "effective_time": duration})
        brushing = process.from_json(data)
        serialized = process.to_json(brushing)
        if name == "two":
            expect("native two-pass fixture", serialized, fixture)
        if name == "custom-expected":
            data["LoMolLeOcc"]["expected_time"] = 50
        if name == "decisecond-epoch":
            data["LoMolLeOcc"]["passes"][0]["pass_datetime"] = -179869184
        expect(f"{name} serialization", json.loads(serialized), data)
        mouth, zones = process.checkup(brushing)
        expect(f"{name} mouth", mouth, case["mouth_percent"])
        expected = {zone: case["nonzero_zone_percent"].get(zone, 0) for zone in ZONE_NAMES}
        expect(f"{name} zones", zones, expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="libkml_jni.so from the Android 2.27.0 arm64 split")
    args = parser.parse_args()
    start = monotonic()
    try:
        evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        fixture = FIXTURE.read_bytes().rstrip(b"\r\n")
        with args.library.open("rb") as library:
            digest = hashlib.file_digest(library, "sha256").hexdigest()
            expect("Android library SHA-256", digest, LIB_SHA256)
            library.seek(0)
            verify_cases(NativeCheckup(library), evidence, fixture)
    except (OSError, ValueError, IndexError, KeyError, UcError) as exc:
        parser.exit(1, f"Coverage verification failed: {exc}\n")
    print(f"Verified {len(evidence['cases'])} native checkups, 16 zones per case, "
          f"and the native two-pass fixture in {monotonic() - start:.1f}s.")


if __name__ == "__main__":
    main()
