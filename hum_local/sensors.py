"""Capture hum IMU counts and read the handle's sensor scale factors."""

import asyncio
from dataclasses import dataclass
import math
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


@dataclass(frozen=True)
class SensorScales:
    accel: float
    gyro: float
    magnetometer: float

    def scale(self, sample: ImuSample) -> dict:
        """Apply sensitivity only, before any offset or orientation corrections."""
        return {
            "accel": tuple(value * self.accel for value in sample.accel),
            "gyro": tuple(value * self.gyro for value in sample.gyro),
            "magnetometer": tuple(value * self.magnetometer for value in sample.magnetometer),
        }


async def read_scale_factors(client) -> SensorScales:
    params = client.services.get_characteristic(characteristic(4, 2))
    if params is None or not {"notify", "indicate"}.intersection(params.properties):
        raise ValueError("The handle has no device-parameter notification channel.")
    if not {"write", "write-without-response"}.intersection(params.properties):
        raise ValueError("The handle cannot receive the sensor scale query.")
    reply = asyncio.get_running_loop().create_future()

    def receive(_, data):
        if data[:1] == b"\x43" and not reply.done():
            reply.set_result(bytes(data))

    await client.start_notify(params, receive)
    try:
        async with asyncio.timeout(5):
            await client.write_gatt_char(params, b"\x43", response="write" in params.properties)
            data = await reply
        if len(data) < 13:
            raise ValueError("Truncated sensor scale response.")
        values = struct.unpack_from("<3f", data, 1)
        if not all(math.isfinite(value) and value != 0 for value in values):
            raise ValueError("The brush returned invalid sensor scale factors.")
        return SensorScales(*values)
    except TimeoutError as exc:
        raise TimeoutError("Timed out querying the brush's sensor scale factors.") from exc
    finally:
        if client.is_connected:
            await client.stop_notify(params)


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
