"""Capture raw hum IMU data in device units. No calibration or inference."""

import asyncio
from dataclasses import dataclass
import struct
from time import monotonic

from .protocol import characteristic


@dataclass(frozen=True)
class ImuSample:
    tick: int
    accel: tuple[int, int, int]
    gyro: tuple[int, int, int]
    magnetometer: tuple[int, int, int]


def decode_raw(data: bytes) -> ImuSample:
    if len(data) != 20:
        raise ValueError(f"Expected a 20-byte raw IMU sample, received {len(data)}.")
    values = struct.unpack("<H9h", data)
    return ImuSample(values[0], values[1:4], values[4:7], values[7:10])


async def stream_raw(client, seconds, right_handed, receive):
    raw = client.services.get_characteristic(characteristic(1, 1))
    control = client.services.get_characteristic(characteristic(1, 4))
    if raw is None or not {"notify", "indicate"}.intersection(raw.properties):
        raise ValueError("Raw sensor notifications are unavailable on this handle.")
    if control is None or not {"write", "write-without-response"}.intersection(control.properties):
        raise ValueError("This handle does not expose sensor streaming control.")

    tail = bytes((0, 50, int(right_handed)))
    response = "write" in control.properties
    await client.start_notify(raw, receive)
    try:
        await client.write_gatt_char(control, b"\x01" + tail, response=response)
        deadline = monotonic() + seconds
        while client.is_connected and monotonic() < deadline:
            await asyncio.sleep(min(0.2, max(0, deadline - monotonic())))
        if not client.is_connected:
            raise ConnectionError("Brush disconnected during the IMU capture.")
    finally:
        if client.is_connected:
            try:
                await client.write_gatt_char(control, b"\x00" + tail, response=response)
            finally:
                await client.stop_notify(raw)
