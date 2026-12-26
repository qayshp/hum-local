"""Read a known Hum handle's ordinary inventory through its Android app protocol."""

import asyncio
from datetime import datetime, timezone
import struct

from bleak.exc import BleakCharacteristicNotFoundError, BleakError

from . import transport
from .history import records_count
from .protocol import UnsupportedOperation, characteristic, read_parameter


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


async def read_versions(client):
    chan = client.services.get_characteristic(characteristic(4, 1))
    if chan is None or "read" not in chan.properties:
        raise UnsupportedOperation("Versions characteristic is unavailable.")
    return decode_versions(await client.read_gatt_char(chan, use_cached=False))


async def _text_field(client, opcode):
    data = await read_parameter(client, opcode)
    return data[1:].decode("utf-8").rstrip("\0") or None


async def read_serial(client) -> str:
    serial = await _text_field(client, 0x30)
    if not serial or not serial.strip() or not serial.isprintable():
        raise ValueError("Missing or invalid device serial.")
    return serial


async def read_brushing_modes(client) -> dict:
    data = await read_parameter(client, 0x50)
    if len(data) < 7:
        raise ValueError("Truncated brushing-mode reply.")
    mode, updated, mask = struct.unpack_from("<BIB", data, 1)
    names = ("Regular", "Slow", "Strong", "Polishing", "UserDefined")
    return {"current_code": mode, "current": names[mode] if mode < len(names) else None,
            "available": [name for i, name in enumerate(names) if mask & (1 << i)],
            "available_mask": mask, "last_update_epoch_seconds": updated}


async def read_inventory(client, advertisement=None, *, include_serial=False, include_modes=False,
                         advertised_name=None):
    result = {"model": advertisement.model if advertisement else None,
              "model_code": advertisement.model_code if advertisement else None}
    errors = {}

    async def battery():
        return decode_battery(await read_parameter(client, 0x22), result["model_code"])

    async def read(field, operation):
        try:
            async with asyncio.timeout(20):
                result[field] = await operation
        except (BleakError, OSError, ValueError) as exc:
            result[field] = None
            errors[field] = str(exc) or type(exc).__name__

    await read("versions", read_versions(client))
    await read("name", _text_field(client, 0x38))
    if result["name"]:
        result["name_source"] = "device_parameter"
    elif advertised_name:
        result["name"] = advertised_name
        result["name_source"] = "advertisement"
    await read("battery", battery())
    await read("pending_classic_brushings", records_count(client))
    if include_serial:
        await read("serial", _text_field(client, 0x30))
    if include_modes:
        await read("brushing_modes", read_brushing_modes(client))
    if errors:
        result["errors"] = errors
    return result


async def inventory_for(identifier: str, *, include_serial=False, include_modes=False):
    device, model, name = await transport.find_for_inventory(identifier)
    async with transport.connect_device(device) as client:
        return await read_inventory(client, model, include_serial=include_serial,
                                    include_modes=include_modes, advertised_name=name)


async def _read_marker(client, opcode):
    data = await read_parameter(client, opcode)
    if len(data) != 5 or data[0] != opcode:
        raise ValueError("Invalid marker reply.")
    return int.from_bytes(data[1:], "little")


def _failure(exc):
    # Neither backend diagnostics nor raw replies are safe to include in reports.
    if isinstance(exc, (UnsupportedOperation, BleakCharacteristicNotFoundError, NotImplementedError)):
        return "unsupported"
    # Bleak 3 exposes ATT Request Not Supported and Attribute Not Found as typed codes.
    if isinstance(exc, BleakError) and getattr(exc, "code", None) in (0x06, 0x0A):
        return "unsupported"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, ConnectionError):
        return "disconnected"
    if isinstance(exc, ValueError):
        return "malformed"
    return "transport_error"


async def _read_initialization(client, report):
    errors = report["errors"]

    async def read(field, operation, *args):
        if not client.is_connected:
            errors[field] = "disconnected"
            return
        try:
            async with asyncio.timeout(20):
                report[field] = await operation(client, *args)
        except (BleakError, OSError, ValueError, RuntimeError) as exc:
            errors[field] = _failure(exc) if client.is_connected else "disconnected"

    async def battery(client):
        return decode_battery(await read_parameter(client, 0x22), 6)

    async def classic_count(client):
        # Never substitute the legacy records-status count for a Classic count.
        channel = client.services.get_characteristic(characteristic(6, 1))
        if (channel is None or not {"notify", "indicate"}.intersection(channel.properties)
                or not {"write", "write-without-response"}.intersection(channel.properties)):
            raise UnsupportedOperation("Classic file commands unavailable.")
        return await records_count(client)

    await read("versions", read_versions)
    if report["versions"] is None:
        return
    if report["versions"]["mode"] != "normal":
        errors["firmware"] = "unsupported"
        return
    await read("serial", read_serial)
    await read("name", _text_field, 0x38)
    await read("battery", battery)
    await read("owner", _read_marker, 0x3F)
    await read("profile", _read_marker, 0x32)
    await read("pending_classic_brushings", classic_count)


async def initialization_for(identifier: str) -> dict:
    """Private readings for one explicitly selected HE1. No factory-state inference."""
    errors = {}
    report = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(), identifier=identifier,
                  advertised_name=None, model=None, model_code=None, seamless_connection=None,
                  advertised_owner=None, versions=None, name=None, serial=None, battery=None,
                  owner=None, profile=None, pending_classic_brushings=None, errors=errors)
    try:
        device, ad, name = await transport.find_for_inventory(identifier)
    except (BleakError, OSError, ValueError, RuntimeError) as exc:
        errors["scan"] = "not_advertising" if isinstance(exc, ValueError) else _failure(exc)
        return report
    report["advertised_name"] = name
    if ad is None:
        errors["model"] = "missing"
        return report
    report.update(model=ad.model, model_code=ad.model_code, seamless_connection=ad.seamless_connection,
                  advertised_owner=ad.owner)
    if ad.model_code != 6:
        errors["model"] = "unsupported"
        return report
    phase = "connection"
    try:
        async with transport.connect_device(device) as client:
            await _read_initialization(client, report)
            phase = "disconnect"
    except (BleakError, OSError, ValueError, RuntimeError) as exc:
        errors[phase] = _failure(exc)
    return report


def redacted_initialization(report: dict) -> dict:
    """Only return measurements and non-identifying marker categories for display."""
    public = {key: report[key] for key in ("checked_at_utc", "model", "model_code", "seamless_connection",
                                         "versions", "battery", "pending_classic_brushings", "errors")}
    for field in ("name", "serial"):
        public[field] = "redacted" if report[field] is not None else None
    for field in ("advertised_owner", "owner"):
        value = report[field]
        public[field] = None if value is None else ("zero_wildcard" if value == 0 else "nonzero")
    public["profile"] = {None: None, 0: "zero", 1: "shared"}.get(report["profile"], "other")
    return public
