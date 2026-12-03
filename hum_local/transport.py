"""Discover and connect to a selected, normally advertising brush."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import platform

from bleak import BleakClient, BleakScanner

from .protocol import COMPANY_ID, DEVICE_SERVICE, parse_advertisement


async def discover(seconds: float) -> list[dict]:
    rows = {}
    normal = set()

    def receive(device, adv):
        identifier = device.address
        if DEVICE_SERVICE in adv.service_uuids:
            normal.add(identifier)
        if identifier not in normal and COMPANY_ID not in adv.manufacturer_data:
            return
        row = rows.setdefault(identifier, dict(identifier=identifier, name=None, model_code=None,
                                               model="Unknown"))
        row["name"] = adv.local_name or row["name"] or device.name
        row["rssi"] = adv.rssi
        parsed = parse_advertisement(COMPANY_ID, adv.manufacturer_data.get(COMPANY_ID, b""))
        if parsed is not None:
            row.update(model_code=parsed.model_code, model=parsed.model)

    # macOS 12.0–12.2 requires a scan service filter. Otherwise allow split scan responses.
    mac_version = platform.mac_ver()[0].split(".")[:2]
    restricted = mac_version in (["12", "0"], ["12", "1"], ["12", "2"])
    async with BleakScanner(receive, service_uuids=[DEVICE_SERVICE] if restricted else None):
        await asyncio.sleep(seconds)
    return sorted((rows[key] for key in normal), key=lambda row: row["rssi"], reverse=True)


@asynccontextmanager
async def connect(identifier: str, timeout: float = 20) -> AsyncIterator[BleakClient]:
    def selected(device, advertisement):
        return (device.address.casefold() == identifier.casefold()
                and DEVICE_SERVICE in advertisement.service_uuids)

    device = await BleakScanner.find_device_by_filter(selected, timeout=timeout,
                                                      service_uuids=[DEVICE_SERVICE])
    if device is None:
        raise ValueError("Selected brush did not advertise. Wake it, close Connect and scan again.")
    async with BleakClient(device, timeout=timeout) as client:
        if client.services.get_service(DEVICE_SERVICE) is None:
            raise ValueError("The selected device does not expose the Kolibree device service.")
        yield client
