"""Read a known Hum handle's ordinary inventory through its Android app protocol."""

import asyncio
import struct

from bleak.exc import BleakError

from . import transport
from .history import records_count
from .protocol import characteristic, read_parameter


def decode_versions(data: bytes) -> dict:
    if (len(data) not in (16, 17) or data[11] not in (0, 0x55)
            or (len(data) == 17 and data[16] not in (0, 1))):
        raise ValueError("Unexpected device versions format.")
    major, minor, build, hw_major, hw_minor = struct.unpack_from("<BBHHH", data)
    bootloader = data[11] == 0x55
    version_key = "bootloader" if bootloader else "firmware"
    return {version_key: f"{major}.{minor}.{build}", "hardware": f"{hw_major}.{hw_minor}",
            "mode": "bootloader" if bootloader else "normal"}


def decode_battery(data: bytes, model_code: int | None) -> dict:
    if data[:1] != b"\x22":
        raise ValueError("Unexpected battery reply.")
    if model_code in (3, 6):
        if len(data) < 5 or data[1] > 100:
            raise ValueError("Invalid rechargeable battery reply.")
        return {"percent": data[1], "charging": bool(data[4])}
    if model_code in (4, 7, 10):
        if len(data) < 10:
            raise ValueError("Truncated replaceable battery reply.")
        levels = ("six_months", "three_months", "few_weeks", "few_days", "change", "cut_off")
        level = data[9]
        return {"level_code": level, "level": levels[level] if level < len(levels) else "unknown"}
    return {"raw_hex": data.hex()}


async def read_inventory(client, advertisement=None, *, include_serial=False, advertised_name=None):
    result = {"model": advertisement.model if advertisement else None,
              "model_code": advertisement.model_code if advertisement else None}
    errors = {}

    async def versions():
        chan = client.services.get_characteristic(characteristic(4, 1))
        if chan is None or "read" not in chan.properties:
            raise ValueError("Versions characteristic is unavailable.")
        return decode_versions(await client.read_gatt_char(chan, use_cached=False))

    async def text_field(opcode):
        data = await read_parameter(client, opcode)
        return data[1:].decode("utf-8").rstrip("\0") or None

    async def battery():
        return decode_battery(await read_parameter(client, 0x22), result["model_code"])

    async def read(field, operation):
        try:
            async with asyncio.timeout(20):
                result[field] = await operation
        except (BleakError, OSError, ValueError) as exc:
            result[field] = None
            errors[field] = str(exc) or type(exc).__name__

    await read("versions", versions())
    await read("name", text_field(0x38))
    if result["name"]:
        result["name_source"] = "device_parameter"
    elif advertised_name:
        result["name"] = advertised_name
        result["name_source"] = "advertisement"
    await read("battery", battery())
    await read("pending_classic_brushings", records_count(client))
    if include_serial:
        await read("serial", text_field(0x30))
    if errors:
        result["errors"] = errors
    return result


async def inventory_for(identifier: str, *, include_serial=False):
    device, model, name = await transport.find_for_inventory(identifier)
    async with transport.connect_device(device) as client:
        return await read_inventory(client, model, include_serial=include_serial, advertised_name=name)
