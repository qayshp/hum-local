"""Offer one synthetic Classic recording on an isolated Android Netsim controller."""

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
import struct

from bumble.att import ATT_Error, ErrorCode
from bumble.core import AdvertisingData, UUID
from bumble.device import Device
from bumble.gatt import AttributeValue, Characteristic, Service
from bumble.hci import Address
from bumble.transport import open_transport

from hum_local.protocol import COMPANY_ID, DEVICE_SERVICE, characteristic, service
from hum_local.stored_file import decode_stored_file
from stock_classic_fixture import STOCK_TIMESTAMP, stock_classic_frame
from virtual_brush import SCALE_REPLY


NAME = "HumLabR1"
ADDRESS = "C2:F0:00:00:00:61"  # Fixed, locally invented static random address.
SERIAL = b"FA0000B00001"
VERSIONS = struct.pack("<BBHHH", 2, 0, 18, 3, 2) + bytes(9)
SUCCESS = b"\xff\x00"


@dataclass
class ConnectionState:
    open: bool = False
    selected: bool = False
    streamed: bool = False
    subscribed: bool = False
    received_setup_command: bool = False


class StockReplayBrush:
    """Synthetic history-sync fixture with the observed HE1 notification properties."""

    def __init__(self, device, frame, *, after_setup=False, empty_queue=False):
        if after_setup and empty_queue:
            raise ValueError("An empty queue cannot seed a recording after setup.")
        record = decode_stored_file(frame)
        if record.family != "Classic" or record.header_status or not record.samples:
            raise ValueError("The replay requires one valid Classic brushing with samples.")
        self.device = device
        self.frame = bytes(frame)
        self.timestamp = record.timestamp_seconds
        self.queued = not (after_setup or empty_queue)
        self.after_setup = after_setup
        self.seeded_after_setup = False
        self.streams = self.erasures = 0
        self.sessions = {}
        self.file_lock = asyncio.Lock()
        self.file_requests = Counter()
        self.unhandled = Counter()
        self.parameters_seen = Counter()
        self.owner = bytes(4)
        self.profile = bytes(4)
        self.configured_name = NAME.encode("ascii")
        self.sensor_config = bytes(4)
        props = Characteristic.Properties
        permissions = Characteristic.Permissions

        versions = Characteristic(characteristic(4, 1), props.READ, permissions.READABLE, VERSIONS)
        self.parameters = Characteristic(characteristic(4, 2), props.WRITE | props.NOTIFY,
                                         permissions.WRITEABLE, AttributeValue(write=self.write_parameter))
        sensors = [Characteristic(characteristic(1, number), props.NOTIFY, permissions(0))
                   for number in (1, 3, 7)]
        sensors.append(Characteristic(characteristic(1, 4), props.READ | props.WRITE,
                                      permissions.READABLE | permissions.WRITEABLE,
                                      AttributeValue(read=lambda _: self.sensor_config, write=self.write_sensor)))
        self.command = Characteristic(characteristic(6, 1), props.WRITE | props.NOTIFY, permissions.WRITEABLE,
                                      AttributeValue(write=self.write_file_command))
        self.data = Characteristic(characteristic(6, 2), props.NOTIFY, permissions(0))
        self.data.on(Characteristic.EVENT_SUBSCRIPTION, self.data_subscription)
        device.add_services([
            Service(DEVICE_SERVICE, [versions, self.parameters]),
            Service(service(1), sensors),
            Service(service(6), [self.command, self.data]),
        ])

    async def advertise(self):
        ad = AdvertisingData.Type
        advertisement = AdvertisingData([
            (ad.FLAGS, b"\x06"),
            (ad.COMPLETE_LIST_OF_128_BIT_SERVICE_CLASS_UUIDS, UUID(DEVICE_SERVICE).to_bytes()),
            (ad.COMPLETE_LOCAL_NAME, NAME.encode("ascii")),
        ])
        scan_response = AdvertisingData([
            (ad.MANUFACTURER_SPECIFIC_DATA, struct.pack("<H", COMPANY_ID) + bytes(5) + b"\x06"),
        ])
        await self.device.power_on()
        await self.device.start_advertising(advertising_data=bytes(advertisement),
                                            scan_response_data=bytes(scan_response), auto_restart=True)

    async def close(self):
        await self.device.power_off()

    def session(self, connection):
        if connection.handle not in self.sessions:
            self.sessions[connection.handle] = ConnectionState()
            connection.once(connection.EVENT_DISCONNECTION, lambda _: self.sessions.pop(connection.handle, None))
        return self.sessions[connection.handle]

    def data_subscription(self, connection, notify, _indicate):
        self.session(connection).subscribed = notify

    def summary(self):
        return {"synthetic": True, "timestamp_seconds": self.timestamp,
                "fixture_sha256": sha256(self.frame).hexdigest(), "frame_bytes": len(self.frame),
                "streams_completed": self.streams, "erasures": self.erasures, "queued": int(self.queued),
                "seeded_after_setup": self.seeded_after_setup,
                "file_commands": dict(self.file_requests), "device_parameter_opcodes": dict(self.parameters_seen),
                "unsupported_writes": dict(self.unhandled)}

    def write_sensor(self, _connection, value):
        packet = bytes(value)
        if len(packet) != 4 or packet[0] not in (0, 1):
            self.unhandled["sensor-control"] += 1
            raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
        # The peripheral stays idle. This fixture covers stored sync, not live motion.
        self.sensor_config = packet

    def parameter_reply(self, request):
        if len(request) == 2 and request[0] == 0x42 and request[1] <= 3:
            # Same synthetic identity matrix and zero offset as the coaching fixture.
            return request + struct.pack("<3f", *(float(request[1] == i) for i in range(3)))
        match request:
            case b"\x22":
                return b"\x22\x64\x00\x00\x00" + bytes(5)
            case b"\x30":
                return b"\x30" + SERIAL
            case b"\x32":
                return b"\x32" + self.profile
            case b"\x38":
                return b"\x38" + self.configured_name
            case b"\x3f":
                return b"\x3f" + self.owner
            case b"\x43":
                return SCALE_REPLY
            case b"\x4d":
                return struct.pack("<BBBH", 0x4D, 1, 0, 0)
            case b"\x50":
                return b"\x50" + struct.pack("<BIB", 0, 0, 0x07)
            case b"\x21\x01":
                return b"\x21\x00\x00"  # Notifications enabled, brush idle.
            case b"\x13":
                return request
            case b"\x11\x00" | b"\x15\x00\x00\x64\x02\x2c\x01\x10\x27":
                # Connect 2.17.0 sl0.z requires success byte 1 for these commands.
                return request[:1] + b"\x01"
        fields = request[1:]
        if request.startswith(b"\x32") and len(fields) == 4:
            self.profile = fields
        elif request.startswith(b"\x3f") and len(fields) == 4:
            self.owner = fields
        elif request.startswith(b"\x38") and 1 <= len(fields) <= 16:
            self.configured_name = fields
        elif request.startswith(b"\x33") and len(fields) == 6:
            try:
                datetime(2000 + fields[0], *fields[1:])
            except ValueError:
                return None
            # Record time stays at the fixture's supplied timestamp.
        else:
            return None
        return request[:1]

    async def write_parameter(self, connection, value):
        request = bytes(value)
        tag = request[:1].hex() or "empty"
        self.parameters_seen[tag] += 1
        reply = self.parameter_reply(request)
        if reply is None:
            self.unhandled[f"parameter-{tag}-length-{len(request)}"] += 1
            raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
        if self.after_setup and not self.seeded_after_setup:
            state = self.session(connection)
            if request == b"\x13":
                state.received_setup_command = True
            elif request == b"\x11\x00" and state.received_setup_command:
                # Leave the queue empty during first-time setup. This does not
                # assume what 13 does to existing files on a physical brush.
                self.queued = True
                self.seeded_after_setup = True
        await self.device.notify_subscriber(connection, self.parameters, reply)

    async def write_file_command(self, connection, value):
        packet = bytes(value)
        async with self.file_lock:
            state = self.session(connection)
            reply = SUCCESS
            match packet:
                case b"\x00\x00":
                    state.open = True
                    state.selected = state.streamed = False
                case b"\x00\x01" if state.open:
                    state.open = state.selected = state.streamed = False
                case b"\x01\x01" if state.open:
                    reply += struct.pack("<H", int(self.queued))
                case b"\x02\x01" if state.open and self.queued:
                    state.selected = True
                    state.streamed = False
                case b"\x03" if state.open and state.selected and self.queued and state.subscribed:
                    state.streamed = False
                    for offset in range(0, len(self.frame), 20):
                        if self.sessions.get(connection.handle) is not state or not state.subscribed:
                            return
                        await self.device.notify_subscriber(connection, self.data, self.frame[offset:offset + 20])
                        await asyncio.sleep(0.005)
                    state.streamed = True
                    self.streams += 1
                case b"\x04" if state.open and state.selected and state.streamed and self.queued:
                    state.selected = state.streamed = False
                    self.queued = False
                    self.erasures += 1
                case _:
                    self.unhandled[f"file-{packet[:1].hex() or 'empty'}-length-{len(packet)}"] += 1
                    raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
            self.file_requests[packet.hex()] += 1
            await self.device.notify_subscriber(connection, self.command, reply)


def loopback_transport(port, name, *, hci_tcp=False):
    if hci_tcp:
        return f"tcp-client:127.0.0.1:{port}"
    return f"android-netsim:127.0.0.1:{port},name={name}"


async def run(port, timestamp_seconds, *, after_setup=False, empty_queue=False, hci_tcp=False):
    transport_name = loopback_transport(port, NAME, hci_tcp=hci_tcp)
    async with await open_transport(transport_name) as transport:
        device = Device.with_hci(NAME, Address(ADDRESS), transport.source, transport.sink)
        brush = StockReplayBrush(device, stock_classic_frame(timestamp_seconds),
                                 after_setup=after_setup, empty_queue=empty_queue)
        await brush.advertise()
        queue = "with one recording queued"
        if empty_queue:
            queue = "with a permanently empty queue"
        elif after_setup:
            queue = "with an empty queue until the setup requests finish"
        print(f"{NAME} is advertising on local Netsim port {port} {queue}.", flush=True)
        try:
            await asyncio.Event().wait()
        finally:
            await brush.close()
            print(json.dumps(brush.summary(), indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int, help="explicit port for the loopback Netsim listener")
    parser.add_argument("--hci-tcp", action="store_true", help="use the emulator's loopback HCI TCP listener")
    parser.add_argument("--timestamp", type=int, default=STOCK_TIMESTAMP, help="synthetic brushing time in Unix seconds")
    queue = parser.add_mutually_exclusive_group()
    queue.add_argument("--after-setup", action="store_true",
                       help="start empty and queue the recording once the stock setup commands arrive")
    queue.add_argument("--empty-queue", action="store_true",
                       help="never offer a recording, even after setup or reconnection")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535.")
    if not 0 <= args.timestamp <= 0xFFFFFFFF:
        parser.error("Choose a synthetic timestamp from 0 to 4294967295.")
    try:
        asyncio.run(run(args.port, args.timestamp, after_setup=args.after_setup,
                        empty_queue=args.empty_queue, hci_tcp=args.hci_tcp))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
