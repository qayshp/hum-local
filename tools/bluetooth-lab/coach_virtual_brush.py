"""Run a synthetic HE1 coaching session on an emulator's loopback HCI TCP port."""

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass, field
import json
import math
import struct

from bumble.att import ATT_Error, ErrorCode
from bumble.core import AdvertisingData, UUID
from bumble.device import Device
from bumble.gatt import AttributeValue, Characteristic, Service
from bumble.hci import Address
from bumble.transport import open_transport

from hum_local.protocol import COMPANY_ID, DEVICE_SERVICE, characteristic, service
from virtual_brush import FIRST_TICK, MARKER_CHAR, MARKER_SERVICE


NAME = "HumCoachLab"
ADDRESS = "C2:F0:00:00:00:62"
SERIAL = b"FA0000B00002"
SCALES = struct.pack("<B3f", 0x43, 0.488296, 61.037018, 2.0)
RATE = 50
# Edge indices count complete 20 ms sample periods. An edge precedes that index's sample.
EDGES = {0: (0, 0), 25: (1, 1), 275: (1, 0), 325: (1, 1), 525: (0, 0)}
# Pause just before the 7.5 s and 60 s motor-on prompt boundaries. Finish one
# second beyond the 120 s goal so receipt-time jitter can still reach the goal.
# The second pause lasts 101 samples, offsetting later prompts from 25-sample windows.
GUIDED_EDGES = {0: (0, 0), 25: (1, 1), 370: (1, 0), 445: (1, 1),
                3085: (1, 0), 3186: (1, 1), 6251: (0, 0)}


def sample(index):
    """Invent smooth accelerometer and gyroscope motion in raw brush counts."""
    rhythm = index * math.tau / 25
    tilt = 0.85 * math.sin(index * math.tau / 180)
    axes = (180 * math.sin(rhythm), 1950 * math.sin(tilt), 1950 * math.cos(tilt),
            280 * math.cos(rhythm), 560 * math.sin(rhythm), 220 * math.cos(rhythm))
    return struct.pack("<H9h", (FIRST_TICK + index) & 0xffff,
                       *(round(value) for value in axes), 0, 0, 0)


@dataclass
class Session:
    parameter_notifications: bool = False
    raw_notifications: bool = False
    hand: int | None = None
    task: asyncio.Task | None = None
    flags: tuple[int, int] = (0, 0)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def stop(self):
        if self.task is not None:
            self.task.cancel()
        self.hand = None
        self.flags = (0, 0)


class CoachBrush:
    def __init__(self, device, *, guided=False):
        self.device = device
        self.edges = GUIDED_EDGES if guided else EDGES
        self.sessions = {}
        self.tasks = set()
        props, perms = Characteristic.Properties, Characteristic.Permissions
        self.parameters = Characteristic(characteristic(4, 2), props.WRITE | props.NOTIFY,
                                         perms.WRITEABLE, AttributeValue(write=self.parameter))
        self.raw = Characteristic(characteristic(1, 1), props.NOTIFY, perms(0))
        control = Characteristic(characteristic(1, 4), props.WRITE | props.READ,
                                 perms.WRITEABLE | perms.READABLE,
                                 AttributeValue(read=self.read_control, write=self.control))
        versions = Characteristic(characteristic(4, 1), props.READ, perms.READABLE,
                                  struct.pack("<BBHHH", 2, 0, 18, 3, 2) + bytes(9))
        marker = Characteristic(MARKER_CHAR, props.READ, perms.READABLE, NAME.encode("ascii"))
        self.parameters.on(Characteristic.EVENT_SUBSCRIPTION,
                           lambda c, notify, _: self.subscribed(c, "parameter_notifications", notify))
        self.raw.on(Characteristic.EVENT_SUBSCRIPTION,
                    lambda c, notify, _: self.subscribed(c, "raw_notifications", notify))
        device.add_services([Service(DEVICE_SERVICE, [versions, self.parameters]),
                             Service(service(1), [self.raw, control]), Service(MARKER_SERVICE, [marker])])

    def session(self, connection):
        if connection.handle not in self.sessions:
            state = Session()
            self.sessions[connection.handle] = state

            def disconnected(_reason):
                state.stop()
                self.sessions.pop(connection.handle, None)

            connection.once(connection.EVENT_DISCONNECTION, disconnected)
        return self.sessions[connection.handle]

    def subscribed(self, connection, attr, notify):
        state = self.session(connection)
        setattr(state, attr, notify)
        if not notify:
            state.stop()

    async def parameter(self, connection, value):
        state = self.session(connection)
        if not state.parameter_notifications:
            raise ATT_Error(ErrorCode.CCCD_IMPROPERLY_CONFIGURED)
        request = bytes(value)
        async with state.lock:
            if request == b"\x43":
                reply = SCALES
            elif request == b"\x30":
                reply = b"\x30" + SERIAL
            elif request == b"\x38":
                reply = b"\x38" + NAME.encode("ascii")
            elif request in (b"\x21", b"\x21\x01"):
                reply = bytes((0x21, *state.flags))
            elif len(request) == 2 and request[0] == 0x42 and request[1] <= 3:
                # Identity magnetometer matrix followed by a zero offsets vector.
                reply = request + struct.pack("<3f", *(float(request[1] == i) for i in range(3)))
            else:
                raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
            await self.device.notify_subscriber(connection, self.parameters, reply)

    def read_control(self, connection):
        hand = self.session(connection).hand
        return bytes((int(hand is not None), 0, RATE, hand or 0))

    def control(self, connection, value):
        state = self.session(connection)
        value = bytes(value)
        if len(value) != 4 or value[:3] not in (b"\x01\x00\x32", b"\x00\x00\x32") or value[3] > 1:
            raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
        if value[0] == 0:
            if state.hand is not None and state.hand != value[3]:
                raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
            state.stop()
            print(json.dumps({"raw_disabled": value.hex()}), flush=True)
            return
        if not state.parameter_notifications or not state.raw_notifications:
            raise ATT_Error(ErrorCode.CCCD_IMPROPERLY_CONFIGURED)
        if state.hand is not None:
            raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
        state.hand = value[3]
        state.task = asyncio.create_task(self.campaign(connection, state))
        self.tasks.add(state.task)
        state.task.add_done_callback(self.task_done)
        print(json.dumps({"raw_enabled": value.hex()}), flush=True)

    def task_done(self, task):
        self.tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            print(json.dumps({"campaign_error": str(task.exception())}), flush=True)

    async def campaign(self, connection, state):
        loop = asyncio.get_running_loop()
        # Allow the ATT write response to arrive before the first synthetic edge.
        origin = loop.time() + 0.1
        last = max(self.edges)
        sent = Counter()
        for index in range(last + 1):
            await asyncio.sleep(max(0, origin + index / RATE - loop.time()))
            async with state.lock:
                if index in self.edges:
                    state.flags = self.edges[index]
                    await self.device.notify_subscriber(connection, self.parameters, bytes((0x21, *state.flags)))
                    print(json.dumps({"motor_index": index, "flags": list(state.flags)}), flush=True)
                if index < last:
                    await self.device.notify_subscriber(connection, self.raw, sample(index))
                    sent[state.flags] += 1
        print(json.dumps({"campaign_complete": True, "samples": sent.total(), "active_samples": sent[1, 1],
                          "paused_samples": sent[1, 0], "initial_idle_samples": sent[0, 0]}), flush=True)

    async def advertise(self):
        ad = AdvertisingData.Type
        primary = AdvertisingData([
            (ad.FLAGS, b"\x06"),
            (ad.COMPLETE_LOCAL_NAME, NAME.encode("ascii")),
            (ad.MANUFACTURER_SPECIFIC_DATA, struct.pack("<H", COMPANY_ID) + bytes(5) + b"\x06"),
        ])
        response = AdvertisingData([
            (ad.COMPLETE_LIST_OF_128_BIT_SERVICE_CLASS_UUIDS, UUID(DEVICE_SERVICE).to_bytes()),
        ])
        await self.device.power_on()
        await self.device.start_advertising(advertising_data=bytes(primary),
                                            scan_response_data=bytes(response), auto_restart=True)

    async def close(self):
        for task in tuple(self.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        await self.device.power_off()


async def run(port, *, guided=False):
    async with await open_transport(f"tcp-client:127.0.0.1:{port}") as transport:
        device = Device.with_hci(NAME, Address(ADDRESS), transport.source, transport.sink)
        brush = CoachBrush(device, guided=guided)
        try:
            await brush.advertise()
            print(json.dumps({"advertising": NAME, "address": ADDRESS, "loopback_port": port}), flush=True)
            await asyncio.Event().wait()
        finally:
            await brush.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int, help="emulator loopback HCI TCP port")
    parser.add_argument("--guided", action="store_true",
                        help="send 121 motor-on seconds with two pauses (default: 9 seconds with one pause)")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("The loopback HCI TCP port must be between 1 and 65535.")
    try:
        asyncio.run(run(args.port, guided=args.guided))
    except KeyboardInterrupt:
        pass
