"""Synthetic Hum services attached to a Bumble LocalLink."""

import asyncio
from collections.abc import Coroutine
from dataclasses import dataclass
import struct
from zlib import crc32

from bumble.att import ATT_Error, ErrorCode
from bumble.controller import Controller
from bumble.core import AdvertisingData, UUID
from bumble.device import Device
from bumble.gatt import AttributeValue, Characteristic, Service
from bumble.hci import Address

from hum_local.protocol import DEVICE_SERVICE, characteristic


NAME = "HMS4F2"
ADDRESS = "F0:F1:F2:F3:F4:F5"
MARKER_SERVICE = "c24721d0-f15d-4a35-bf80-65d0786894cc"
MARKER_CHAR = "c24721d1-f15d-4a35-bf80-65d0786894cc"
MARKER_VALUE = b"Hum Lab S4F2"
FILES_SERVICE = "06000000-a1d0-4989-b640-cfb64e5c34e0"


def frame_bytes():
    # Each activity octet covers eight half-second samples. Two samples form the pause.
    samples = (b"\xff" + bytes(64)) * 8 + b"\xfc" + bytes(64)
    payload = struct.pack("<IBHH", 1700000000, 0, 72, 500) + samples
    frame = struct.pack("<BBI", 1, 2, len(payload)) + payload
    return frame + struct.pack("<I", crc32(frame))


@dataclass
class FileSession:
    open: bool = False
    selected: bool = False


class VirtualBrush:
    def __init__(self, link):
        self.controller = Controller(NAME, link=link)
        self.device = Device.with_hci(NAME, Address(ADDRESS), self.controller, self.controller)
        self.tasks = set()
        self.sessions = {}
        self.recording_queued = False
        self.motor_task = None
        self.frame = frame_bytes()
        props = Characteristic.Properties
        permissions = Characteristic.Permissions
        self.motor = Characteristic(characteristic(4, 2), props.NOTIFY, permissions(0))
        self.motor.on(Characteristic.EVENT_SUBSCRIPTION, self.on_motor_subscription)
        versions = Characteristic(characteristic(4, 1), props.READ, permissions.READABLE,
                                  struct.pack("<BBHHH", 2, 0, 18, 3, 2) + bytes(9))
        marker = Characteristic(MARKER_CHAR, props.READ, permissions.READABLE,
                                AttributeValue(read=self.read_marker))
        self.command = Characteristic(characteristic(6, 1), props.WRITE | props.INDICATE,
                                      permissions.WRITEABLE, AttributeValue(write=self.write_command))
        self.data = Characteristic(characteristic(6, 2), props.INDICATE, permissions(0))
        self.device.add_services([
            Service(DEVICE_SERVICE, [versions, self.motor]),
            Service(FILES_SERVICE, [self.command, self.data]),
            Service(MARKER_SERVICE, [marker]),
        ])

    async def advertise(self):
        ad = AdvertisingData.Type
        advertisement = AdvertisingData([
            (ad.FLAGS, b"\x06"),
            (ad.COMPLETE_LIST_OF_128_BIT_SERVICE_CLASS_UUIDS, UUID(DEVICE_SERVICE).to_bytes()),
            (ad.COMPLETE_LOCAL_NAME, NAME.encode("ascii")),
        ])
        await self.device.power_on()
        await self.device.start_advertising(advertising_data=bytes(advertisement), auto_restart=True)
        print(f"Virtual peripheral ready: {NAME} {ADDRESS}", flush=True)

    def start_task(self, operation: Coroutine):
        task = asyncio.create_task(operation)
        self.tasks.add(task)
        task.add_done_callback(self.task_done)
        return task

    def task_done(self, task):
        self.tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            print(f"Peripheral task error: {task.exception()!r}", flush=True)

    def read_marker(self, connection):
        if connection.handle not in self.sessions:
            self.sessions[connection.handle] = FileSession()
            connection.once(connection.EVENT_DISCONNECTION, lambda _: self.disconnect(connection.handle))
        return MARKER_VALUE

    def disconnect(self, handle):
        self.sessions.pop(handle, None)

    def on_motor_subscription(self, connection, notify, _indicate):
        if notify and connection.handle in self.sessions and self.motor_task is None:
            self.motor_task = self.start_task(self.send_motor(connection))

    async def send_motor(self, connection):
        # Give the subscribed observer time to announce Ready, then drive one complete session.
        for delay, active, motor_on in [(1, 0, 0), (1, 1, 1), (32, 1, 0), (1, 1, 1), (3, 0, 0)]:
            await asyncio.sleep(delay)
            if connection.handle not in self.sessions:
                self.motor_task = None
                return
            await self.device.notify_subscriber(connection, self.motor, bytes((0x21, active, motor_on)))
        self.recording_queued = True
        print("Synthetic motor session finished and one file is queued.", flush=True)

    def write_command(self, connection, request):
        session = self.sessions.get(connection.handle)
        if session is None:
            raise ATT_Error(ErrorCode.INSUFFICIENT_AUTHORIZATION)
        match bytes(request):
            case b"\x00\x00":
                session.open = True
                session.selected = False
                reply = b"\xff\x00"
            case b"\x00\x01" if session.open:
                session.open = session.selected = False
                reply = b"\xff\x00"
            case b"\x01\x01" if session.open:
                reply = b"\xff\x00" + int(self.recording_queued).to_bytes(2, "little")
            case b"\x02\x01" if session.open and self.recording_queued:
                session.selected = True
                reply = b"\xff\x00"
            case b"\x03" if session.open and session.selected:
                self.start_task(self.stream(connection))
                return
            case _:
                raise ATT_Error(ErrorCode.REQUEST_NOT_SUPPORTED)
        self.start_task(self.device.indicate_subscriber(connection, self.command, reply))

    async def stream(self, connection):
        for offset in range(0, len(self.frame), 20):
            await self.device.indicate_subscriber(connection, self.data, self.frame[offset:offset + 20])
        await self.device.indicate_subscriber(connection, self.command, b"\xff\x00")
        print(f"Delivered a {len(self.frame)}-byte synthetic recording.", flush=True)

    async def close(self):
        for task in list(self.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        await self.device.power_off()


async def attach_fixture(link):
    brush = VirtualBrush(link)
    await brush.advertise()
    return brush
