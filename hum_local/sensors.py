"""Capture hum IMU counts and read the handle's sensor scale factors."""

import asyncio
from dataclasses import dataclass
import math
import struct
from time import monotonic

from .protocol import characteristic, exchange_parameter, read_parameter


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
    try:
        data = await read_parameter(client, 0x43)
    except TimeoutError as exc:
        raise TimeoutError("Timed out querying the brush's sensor scale factors.") from exc
    if len(data) < 13:
        raise ValueError("Truncated sensor scale response.")
    values = struct.unpack_from("<3f", data, 1)
    if not all(math.isfinite(value) and value != 0 for value in values):
        raise ValueError("The brush returned invalid sensor scale factors.")
    return SensorScales(*values)


@dataclass(frozen=True)
class HumCalibration:
    scales: SensorScales
    magnetometer_rows: tuple[tuple[float, float, float], ...]
    magnetometer_offsets: tuple[float, float, float]

    @property
    def has_magnetometer_matrix(self) -> bool:
        return any(any(row) for row in self.magnetometer_rows)

    def apply(self, sample: ImuSample) -> dict:
        """Apply the HE1/HB1 Android calibration, in its original row order."""
        axes = self.scales.scale(sample)
        if not self.has_magnetometer_matrix:
            axes["magnetometer"] = None
            return axes
        vector = [value - offset for value, offset in
                  zip(axes["magnetometer"], self.magnetometer_offsets)]
        # The Android parser updates X before Y, then both before Z.
        for i, row in enumerate(self.magnetometer_rows):
            vector[i] = sum(coefficient * value for coefficient, value in zip(row, vector))
        axes["magnetometer"] = tuple(vector)
        return axes


async def read_calibration(client) -> HumCalibration:
    """Read sensor sensitivities, magnetometer matrix columns and offsets."""
    scales = await read_scale_factors(client)
    triplets = []
    for index in range(4):
        selector = bytes([index])
        data = await exchange_parameter(client, 0x42, lambda: selector,
                                        reply_prefix=b"\x42" + selector)
        if len(data) < 14:
            raise ValueError(f"Truncated calibration reply for selector {index}.")
        values = struct.unpack_from("<3f", data, 2)
        if not all(math.isfinite(v) for v in values):
            raise ValueError(f"Nonfinite calibration value for selector {index}.")
        triplets.append(values)
    return HumCalibration(scales, tuple(zip(*triplets[:3])), triplets[3])


def raw_stream_command(*, enabled: bool, right_handed: bool) -> bytes:
    """Select the raw 50 Hz stream and hand used in the HE1/HB1 app path."""
    return bytes((int(enabled), 0, 50, int(right_handed)))


async def stream_raw(client, seconds, right_handed, receive):
    raw = client.services.get_characteristic(characteristic(1, 1))
    control = client.services.get_characteristic(characteristic(1, 4))
    if raw is None or not {"notify", "indicate"}.intersection(raw.properties):
        raise ValueError("Raw sensor notifications are unavailable on this handle.")
    if control is None or not {"write", "write-without-response"}.intersection(control.properties):
        raise ValueError("This handle does not expose sensor streaming control.")

    response = "write" in control.properties
    await client.start_notify(raw, receive)
    try:
        await client.write_gatt_char(control, raw_stream_command(enabled=True, right_handed=right_handed),
                                     response=response)
        deadline = monotonic() + seconds
        while client.is_connected and monotonic() < deadline:
            await asyncio.sleep(min(0.2, max(0, deadline - monotonic())))
        if not client.is_connected:
            raise ConnectionError("Brush disconnected during the IMU capture.")
    finally:
        if client.is_connected:
            try:
                await client.write_gatt_char(control, raw_stream_command(enabled=False, right_handed=right_handed),
                                             response=response)
            finally:
                await client.stop_notify(raw)
