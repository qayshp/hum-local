"""Exercise a synthetic HE1 queue with three invented Classic recordings."""

import argparse
import asyncio
from dataclasses import dataclass
from hashlib import sha256
import json
import math
import struct

from bumble.att import ATT_Error, ErrorCode
from bumble.device import Device
from bumble.gatt import Characteristic
from bumble.hci import Address
from bumble.transport import open_transport

from stock_classic_fixture import STOCK_TIMESTAMP, stock_classic_frame
from stock_virtual_brush import (
    ADDRESS,
    NAME,
    SUCCESS,
    ConnectionState,
    StockReplayBrush,
    loopback_transport,
)


@dataclass
class QueueSession(ConnectionState):
    next_file: int = 0
    selected_file: int | None = None


class QueueBrush(StockReplayBrush):
    """Choose the next file, repeat the head, or change the reported count."""

    def __init__(self, device, frames, behavior, stream_delay):
        super().__init__(device, frames[0])
        self.frames = frames
        self.behavior = behavior
        self.stream_delay = stream_delay
        self.digests = [sha256(frame).hexdigest() for frame in frames]
        self.selected_digests = []
        self.streamed_digests = []
        self.count_replies = []
        self.writes = []
        self.command.on(Characteristic.EVENT_SUBSCRIPTION, self.command_subscription)

    def session(self, connection):
        if connection.handle not in self.sessions:
            self.sessions[connection.handle] = QueueSession()
            connection.once(connection.EVENT_DISCONNECTION, lambda _: self.sessions.pop(connection.handle, None))
        return self.sessions[connection.handle]

    @property
    def reported_count(self):
        return len(self.frames) - int(self.behavior == "count-change" and self.streams > 0)

    def command_subscription(self, _connection, notify, indicate):
        self.writes.append({"channel": "command-cccd", "notify": notify, "indicate": indicate})

    def data_subscription(self, connection, notify, indicate):
        self.writes.append({"channel": "data-cccd", "notify": notify, "indicate": indicate})
        super().data_subscription(connection, notify, indicate)

    def write_sensor(self, connection, value):
        self.writes.append({"channel": "sensor", "data": bytes(value).hex()})
        super().write_sensor(connection, value)

    async def write_parameter(self, connection, value):
        self.writes.append({"channel": "parameter", "data": bytes(value).hex()})
        await super().write_parameter(connection, value)

    async def write_file_command(self, connection, value):
        packet = bytes(value)
        async with self.file_lock:
            self.writes.append({"channel": "file", "data": packet.hex()})
            self.file_requests[packet.hex()] += 1
            state = self.session(connection)
            reply = SUCCESS
            match packet:
                case b"\x00\x00":
                    state.open = True
                    state.next_file = 0
                    state.selected_file = None
                case b"\x00\x01" if state.open:
                    state.open = False
                    state.selected_file = None
                case b"\x01\x01" if state.open:
                    count = self.reported_count
                    self.count_replies.append(count)
                    reply += struct.pack("<H", count)
                case b"\x02\x01" if state.open and state.next_file < len(self.frames):
                    state.selected_file = state.next_file
                    if self.behavior != "repeat":
                        state.next_file += 1
                    self.selected_digests.append(self.digests[state.selected_file])
                case b"\x03" if state.open and state.selected_file is not None and state.subscribed:
                    index = state.selected_file
                    frame = self.frames[index]
                    if self.stream_delay:
                        print(f"Stream for file {index + 1} requested; waiting {self.stream_delay:g} s.", flush=True)
                        await asyncio.sleep(self.stream_delay)
                    for offset in range(0, len(frame), 20):
                        if self.sessions.get(connection.handle) is not state or not state.subscribed:
                            return
                        await self.device.notify_subscriber(connection, self.data, frame[offset:offset + 20])
                        await asyncio.sleep(0.005)
                    self.streamed_digests.append(self.digests[index])
                    self.streams += 1
                case _:
                    self.unhandled[packet.hex()] += 1
                    raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
            await self.device.notify_subscriber(connection, self.command, reply)

    def summary(self):
        return {
            "synthetic": True,
            "behavior": self.behavior,
            "frames_sha256": self.digests,
            "selected_sha256": self.selected_digests,
            "streamed_sha256": self.streamed_digests,
            "streams_completed": self.streams,
            "reported_queue": self.reported_count,
            "retained_files": len(self.frames),
            "count_replies": self.count_replies,
            "erase_requests": self.file_requests["04"],
            "file_commands": dict(self.file_requests),
            "unsupported_writes": dict(self.unhandled),
            "writes": self.writes,
        }


async def run(port, behavior, timestamp, *, hci_tcp, stream_delay):
    async with await open_transport(loopback_transport(port, NAME, hci_tcp=hci_tcp)) as transport:
        device = Device.with_hci(NAME, Address(ADDRESS), transport.source, transport.sink)
        frames = [stock_classic_frame(timestamp + 3600 * index) for index in range(3)]
        brush = QueueBrush(device, frames, behavior, stream_delay)
        await brush.advertise()
        print(f"{NAME} is advertising on loopback port {port} with queue behavior {behavior}.", flush=True)
        try:
            await asyncio.Event().wait()
        finally:
            await brush.close()
            print(json.dumps(brush.summary(), indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int, help="explicit loopback Netsim port")
    parser.add_argument("--behavior", choices=("advance", "repeat", "count-change"), required=True)
    parser.add_argument("--timestamp", type=int, default=STOCK_TIMESTAMP, help="first synthetic timestamp")
    parser.add_argument("--hci-tcp", action="store_true", help="use the emulator's loopback HCI TCP listener")
    parser.add_argument("--stream-delay", type=float, default=0, help="wait this many seconds before each stream")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535.")
    if not 0 <= args.timestamp <= 0xFFFFFFFF - 7200:
        parser.error("Choose a starting timestamp that can accommodate all three synthetic records.")
    if not math.isfinite(args.stream_delay) or args.stream_delay < 0:
        parser.error("Choose a finite, nonnegative stream delay.")
    try:
        asyncio.run(run(args.port, args.behavior, args.timestamp, hci_tcp=args.hci_tcp,
                        stream_delay=args.stream_delay))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
