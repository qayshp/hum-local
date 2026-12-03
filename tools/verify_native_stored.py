"""Compare the Python decoder to the verified Android arm64 2.27.0 parser on three fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_LR,
                                  UC_ARM64_REG_TPIDR_EL0, UC_ARM64_REG_X0, UC_ARM64_REG_X1,
                                  UC_ARM64_REG_X2, UC_ARM64_REG_X8, UC_ARM64_REG_D0)
from hum_local.stored_file import ACCELERATION_FIELDS, ANGLE_FIELDS, decode_stored_file

LIB_SHA256 = "869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2"
BASE = 0x1000000
DATA = 0x2020000
STOP = 0x2010000
CALLS = 0x2000000


def verify_feature_writer(cpu, run, native_record, sample):
    """Let the native writer select the key and value for each field in a parsed sample."""
    writer, impl, iface, append_stub = (DATA + offset for offset in (0x5000, 0x5100, 0x5300, 0x5500))
    for slot, pointer in ((writer + 8, impl), (impl + 0x20, iface), (iface + 0x138, append_stub)):
        cpu.mem_write(slot, struct.pack("<Q", pointer))
    fields = []

    def capture_field(cpu, _address, _size, _context):
        view = cpu.reg_read(UC_ARM64_REG_X1)
        address, length = struct.unpack("<QQ", cpu.mem_read(view, 16))
        key = cpu.mem_read(address, length).decode("ascii")
        value = struct.unpack("<d", struct.pack("<Q", cpu.reg_read(UC_ARM64_REG_D0)))[0]
        fields.append((key, value))
        cpu.reg_write(UC_ARM64_REG_PC, cpu.reg_read(UC_ARM64_REG_LR))

    def append(cpu, _address, _size, _context):
        cpu.reg_write(UC_ARM64_REG_X0, 0)  # Avro destination accepted the record.
        cpu.reg_write(UC_ARM64_REG_PC, cpu.reg_read(UC_ARM64_REG_LR))

    setter = BASE + 0x23a624  # kml::avro::setRecordField(..., double)
    cpu.hook_add(UC_HOOK_CODE, capture_field, begin=setter, end=setter)
    cpu.hook_add(UC_HOOK_CODE, append, begin=append_stub, end=append_stub)
    cpu.reg_write(UC_ARM64_REG_X0, writer)
    cpu.reg_write(UC_ARM64_REG_X1, native_record)
    cpu.reg_write(UC_ARM64_REG_X2, 1)
    run(0x24cf84)  # StoredBrushingAvroBuilder::setFeatures
    assert fields == list(zip(ANGLE_FIELDS + ACCELERATION_FIELDS, sample.angles_degrees + sample.scaled_channels))
    return dict(fields)


def verify(library, native):
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    cpu.mem_map(BASE, 0x620000)
    cpu.mem_map(CALLS, 0x200000)
    cpu.reg_write(UC_ARM64_REG_TPIDR_EL0, DATA)
    cpu.reg_write(UC_ARM64_REG_SP, DATA + 0x140000)
    external = {}
    with library.open("rb") as stream:
        elf = ELFFile(stream)
        for seg in elf.iter_segments():
            if seg["p_type"] == "PT_LOAD":
                cpu.mem_write(BASE + seg["p_vaddr"], seg.data())
        sym = elf.get_section_by_name(".dynsym")
        for name in (".rela.dyn", ".rela.plt"):
            for rel in elf.get_section_by_name(name).iter_relocations():
                addend = rel['r_addend']
                if rel['r_info_type'] == 1027:  # RELATIVE
                    address = BASE + addend
                else:
                    symbol = sym.get_symbol(rel['r_info_sym'])
                    if symbol['st_shndx'] == 'SHN_UNDEF':
                        address = external.setdefault(symbol.name, CALLS + 4 * len(external))
                    else:
                        address = BASE + symbol['st_value'] + addend
                cpu.mem_write(BASE + rel['r_offset'], struct.pack("<Q", address))

    by_address = {address: name for name, address in external.items()}
    heap = DATA + 0x8000

    def os_call(cpu, address, _size, _context):
        nonlocal heap
        name = by_address[address]
        x0, x1, x2 = [cpu.reg_read(r) for r in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2)]
        if name == "malloc":
            value = heap
            heap += (x0 + 15) & ~15
        elif name in {"memcpy", "memmove"}:
            cpu.mem_write(x0, bytes(cpu.mem_read(x1, x2)))
            value = x0
        elif name == "free":
            value = 0
        else:
            raise RuntimeError(f"Unexpected external library call {name}")
        cpu.reg_write(UC_ARM64_REG_X0, value)
        cpu.reg_write(UC_ARM64_REG_PC, cpu.reg_read(UC_ARM64_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, os_call, begin=CALLS, end=CALLS + 4 * len(external) - 1)

    def run(entry):
        cpu.reg_write(UC_ARM64_REG_LR, STOP)
        cpu.emu_start(BASE + entry, STOP, count=100000)
        if cpu.reg_read(UC_ARM64_REG_PC) != STOP:
            raise RuntimeError("Native routine did not return")

    # AArch64 returns this C++ object through the indirect result register x8.
    result = DATA + 0x2000
    source = DATA + 0x4000
    cpu.mem_write(source, native)
    cpu.reg_write(UC_ARM64_REG_X0, source)
    cpu.reg_write(UC_ARM64_REG_X1, len(native))
    cpu.reg_write(UC_ARM64_REG_X8, result)
    run(0x46963c)
    first = bytes(cpu.mem_read(result, 0x78))
    timestamp, = struct.unpack_from("<Q", first)
    begin, end, _capacity = struct.unpack_from("<3Q", first, 16)
    count = (end - begin) // 40
    native_features = []
    for index in range(count):
        record = bytes(cpu.mem_read(begin + 40 * index, 40))
        fields = struct.unpack("<8fIB3x", record)
        native_features.append((fields[:3], fields[3:8], fields[8], fields[9]))

    ours = decode_stored_file(native, with_crc=False)
    assert timestamp == ours.timestamp_seconds
    assert len(ours.samples) == count
    for sample, (angles, channels, pause, secondary) in zip(ours.samples, native_features):
        assert sample.angles_degrees == angles
        assert sample.scaled_channels == channels
        assert sample.active == (pause == 0)
        if sample.secondary_flag is not None:
            assert sample.secondary_flag == bool(secondary)
    named_features = {}
    if count:
        named_features = verify_feature_writer(cpu, run, begin, ours.samples[0])
        cpu.reg_write(UC_ARM64_REG_X0, begin)
        cpu.reg_write(UC_ARM64_REG_X1, end)
        cpu.reg_write(UC_ARM64_REG_X2, DATA + 0x3000)
        run(0x241338)  # vendor pause-removal partition, returns new endpoint
        retained = (cpu.reg_read(UC_ARM64_REG_X0) - begin) // 40
        assert retained * 500 == ours.active_time_ms
    elif ours.family == "Adopt":
        assert first[0x70] == 1
        assert struct.unpack_from("<q", first, 0x68)[0] == ours.active_time_ms
    print(json.dumps({
        "family": ours.family,
        "timestamp": timestamp,
        "samples": count,
        "active_ms": ours.active_time_ms,
        "native_pause_flags": [value[2] for value in native_features],
        "native_first_sample_fields": named_features,
    }))


def fixture(family, version, count, body):
    payload = struct.pack("<IBHH", 1700000000, 0, count, 500) + body
    return struct.pack("<BBI", family, version, len(payload)) + payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="libkml_jni.so extracted from the arm64 split")
    args = parser.parse_args()
    if hashlib.sha256(args.library.read_bytes()).hexdigest() != LIB_SHA256:
        parser.exit(1, "This verification is specific to the documented Android 2.27.0 binary.\n")
    if not __debug__:
        parser.exit(1, "Run without Python -O so the comparison assertions are enabled.\n")
    sample = struct.pack("<3b5B", -90, 5, 90, 0, 1, 5, 8, 255)
    verify(args.library, fixture(1, 2, 9, bytes([0x81]) + sample * 8 + bytes([0x01]) + sample))
    verify(args.library, fixture(3, 1, 9, bytes([0x81, 0x06]) + sample * 8 + bytes([0x01, 1]) + sample))
    verify(args.library, fixture(4, 1, 240, struct.pack("<H", 20)))


if __name__ == "__main__":
    main()
