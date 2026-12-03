"""Discover and connect to a selected, normally advertising brush."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from bleak import BleakClient, BleakScanner

from .protocol import COMPANY_ID, DEVICE_SERVICE, parse_advertisement


async def discover(seconds: float) -> list[dict]:
    results = await BleakScanner.discover(timeout=seconds, return_adv=True,
                                          service_uuids=[DEVICE_SERVICE])
    rows = []
    for device, adv in results.values():
        if DEVICE_SERVICE not in adv.service_uuids:
            continue
        parsed = parse_advertisement(COMPANY_ID, adv.manufacturer_data.get(COMPANY_ID, b""))
        rows.append(dict(identifier=device.address, name=adv.local_name or device.name,
                         rssi=adv.rssi, model_code=parsed.model_code if parsed else None,
                         model=parsed.model if parsed else "Unknown"))
    return sorted(rows, key=lambda row: row["rssi"], reverse=True)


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
