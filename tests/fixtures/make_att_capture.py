"""Write two equivalent, synthetic Bluetooth captures into a new directory."""

import argparse
from pathlib import Path
import struct
from uuid import UUID
from zlib import crc32


HCI_ACL = 0x02
HCI_EVENT = 0x04
CONNECTION_HANDLE = 0x0040
ATT_CID = 0x0004
EPOCH_SECONDS = 1700000000
BTSNOOP_EPOCH_US = 0x00DCDDB30F2F8000
RAW = 0x0003
STREAMING = 0x0006
PARAMETERS = 0x0012
FILE_COMMAND = 0x0022
FILE_DATA = 0x0025
BATTERY = 0x0032


def hum_service(number):
    return UUID(f"{number:02x}000000-a1d0-4989-b640-cfb64e5c34e0").bytes[::-1]


def hum_characteristic(service, number):
    return UUID(f"{number:02x}0000{service:02x}-55d0-4989-b640-cfb64e5c34e0").bytes[::-1]


def att(received, payload):
    # Controller ACL packets start with PB=2, host LE ACL packets with PB=0.
    acl_handle = CONNECTION_HANDLE | (0x2000 if received else 0)
    headers = struct.pack("<HHHH", acl_handle, len(payload) + 4, len(payload), ATT_CID)
    return HCI_ACL, received, headers + payload


def event(code, parameters):
    return HCI_EVENT, True, bytes([code, len(parameters)]) + parameters


def value_packet(opcode, handle, value=b""):
    return struct.pack("<BH", opcode, handle) + value


def write_value(handle, value):
    yield att(False, value_packet(0x12, handle, value))
    yield att(True, b"\x13")


def notification(handle, value):
    return att(True, value_packet(0x1B, handle, value))


def exchange_value(handle, request, reply):
    yield from write_value(handle, request)
    yield notification(handle, reply)


def discovery():
    services = (
        (0x0001, 0x0006, hum_service(1), (
            (RAW, 0x10, hum_characteristic(1, 1)), (STREAMING, 0x04, hum_characteristic(1, 4)),
        )),
        (0x0010, 0x0013, hum_service(4), ((PARAMETERS, 0x18, hum_characteristic(4, 2)),)),
        (0x0020, 0x0026, hum_service(6), (
            (FILE_COMMAND, 0x18, hum_characteristic(6, 1)), (FILE_DATA, 0x10, hum_characteristic(6, 2)),
        )),
        (0x0030, 0x0032, struct.pack("<H", 0x180F), ((BATTERY, 0x02, struct.pack("<H", 0x2A19)),)),
    )
    yield att(False, b"\x02\x40\x00")  # Exchange ATT MTU, 64 bytes.
    yield att(True, b"\x03\x40\x00")

    # Read By Group Type, Primary Service. The 128-bit and 16-bit entries
    # arrive on distinct pages because an ATT response has one element size.
    yield att(False, struct.pack("<BHHH", 0x10, 1, 0xFFFF, 0x2800))
    service_entries = b"".join(struct.pack("<HH", first, last) + uuid
                               for first, last, uuid, _ in services[:-1])
    yield att(True, b"\x11\x14" + service_entries)
    yield att(False, struct.pack("<BHHH", 0x10, 0x0027, 0xFFFF, 0x2800))
    first, last, uuid, _ = services[-1]
    yield att(True, b"\x11\x06" + struct.pack("<HH", first, last) + uuid)

    # Read By Type, Characteristic Declaration. Entries include both the
    # declaration handle and the distinct value handle.
    for first, last, _, characteristics in services:
        yield att(False, struct.pack("<BHHH", 0x08, first, last, 0x2803))
        entries = [struct.pack("<HBH", handle - 1, properties, handle) + uuid
                   for handle, properties, uuid in characteristics]
        yield att(True, bytes([0x09, len(entries[0])]) + b"".join(entries))

    for handle in (RAW, PARAMETERS, FILE_COMMAND, FILE_DATA):
        descriptor = handle + 1
        yield att(False, struct.pack("<BHH", 0x04, descriptor, descriptor))
        yield att(True, struct.pack("<BBHH", 0x05, 0x01, descriptor, 0x2902))
        yield from write_value(descriptor, b"\x01\x00")


def classic_file(timestamp, active_mask):
    # Two Classic v2 samples at 500 ms spacing.
    samples = bytes.fromhex("10 f9 04 03 01 00 00 20 f8 11 fb 0a 07 05 06 01")
    payload = struct.pack("<IBHHB", timestamp, 0, 2, 500, active_mask) + samples
    frame = struct.pack("<BBI", 1, 2, len(payload)) + payload
    return frame + struct.pack("<I", crc32(frame))


def packets():
    # One synthetic LE Connection Complete. The peer address is invented.
    peer_address = bytes.fromhex("010000000002")
    connection = struct.pack("<BBHBB6sHHHB", 1, 0, CONNECTION_HANDLE, 0, 0, peer_address, 24, 0, 200, 0)
    yield event(0x3E, connection)
    yield from discovery()

    yield from exchange_value(PARAMETERS, b"\x43", b"\x43" + struct.pack("<3f", 0.5, 60.0, 0.25))
    yield from exchange_value(PARAMETERS, bytes.fromhex("33170b0e160d14"), b"\x33")
    yield att(False, value_packet(0x52, STREAMING, bytes.fromhex("01003201")))
    yield notification(PARAMETERS, bytes.fromhex("210101"))
    for tick in (10, 11):
        raw_sample = struct.pack("<H9h", tick, 3, -9, 500, -12, 4, 8, 120, -32, 88)
        yield notification(RAW, raw_sample)
    yield notification(PARAMETERS, bytes.fromhex("210100"))
    yield notification(PARAMETERS, bytes.fromhex("210101"))
    yield notification(PARAMETERS, bytes.fromhex("210000"))
    yield att(False, value_packet(0x52, STREAMING, bytes.fromhex("00003201")))

    yield att(False, value_packet(0x0A, BATTERY))
    yield att(True, b"\x0b\x49")
    yield from exchange_value(FILE_COMMAND, b"\x00\x00", b"\x00\x00")
    yield from exchange_value(FILE_COMMAND, b"\x01\x01", b"\x01\x00\x02\x00")
    for timestamp, active_mask in ((EPOCH_SECONDS - 120, 0x01), (EPOCH_SECONDS - 60, 0x03)):
        yield from exchange_value(FILE_COMMAND, b"\x02\x01", b"\x02\x00")
        yield from write_value(FILE_COMMAND, b"\x03")
        frame = classic_file(timestamp, active_mask)
        yield notification(FILE_DATA, frame[:12])
        yield notification(FILE_COMMAND, b"\x03\x00")
        yield notification(FILE_DATA, frame[12:])
        yield from exchange_value(FILE_COMMAND, b"\x04", b"\x04\x00")
    yield from exchange_value(FILE_COMMAND, b"\x01\x01", b"\x01\x00\x00\x00")
    yield from exchange_value(FILE_COMMAND, b"\x00\x01", b"\x00\x00")
    yield event(0x05, struct.pack("<BHB", 0, CONNECTION_HANDLE, 0x13))


def write_captures(directory):
    """Publish matching btsnoop H4 and PacketLogger records to a new directory."""
    directory.mkdir()
    btsnoop = directory / "synthetic-hum.btsnoop"
    packetlogger = directory / "synthetic-hum.pklg"
    with btsnoop.open("xb") as h4, packetlogger.open("xb") as pklg:
        h4.write(b"btsnoop\0" + struct.pack(">II", 1, 1002))
        for index, (kind, received, payload) in enumerate(packets()):
            seconds, microseconds = divmod(EPOCH_SECONDS * 1_000_000 + index * 100_000, 1_000_000)
            h4_packet = bytes([kind]) + payload
            flags = int(received) | (2 if kind == HCI_EVENT else 0)
            timestamp = BTSNOOP_EPOCH_US + seconds * 1_000_000 + microseconds
            h4.write(struct.pack(">IIIIq", len(h4_packet), len(h4_packet), flags, 0, timestamp) + h4_packet)
            packetlogger_type = 1 if kind == HCI_EVENT else 2 + int(received)
            pklg.write(struct.pack(">IIIB", 9 + len(payload), seconds, microseconds, packetlogger_type) + payload)
    return btsnoop, packetlogger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new output directory within an existing scratch directory")
    args = parser.parse_args()
    try:
        for path in write_captures(args.directory):
            print(path)
    except OSError as error:
        parser.exit(1, f"Could not create synthetic captures. {error}\n")


if __name__ == "__main__":
    main()
