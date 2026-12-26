"""Discover and connect to a selected, normally advertising brush."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hashlib import sha256
import platform

from bleak import BleakClient, BleakScanner

from .protocol import COMPANY_ID, DEVICE_SERVICE, UnsupportedOperation, parse_advertisement


def handle_alias(identifier: str) -> str:
    """Return the stable local alias used when saving an identified handle's captures."""
    return "hum-" + sha256(identifier.casefold().encode("utf-8")).hexdigest()[:16]


def scan_services():
    # Older CoreBluetooth requires a service filter. Other platforms can see split reports.
    mac_version = platform.mac_ver()[0].split(".")[:2]
    restricted = mac_version in (["12", "0"], ["12", "1"], ["12", "2"])
    return [DEVICE_SERVICE] if restricted else None


async def discover(seconds: float) -> list[dict]:
    return [row for row, _ in await discover_devices(seconds)]


async def discover_devices(seconds: float):
    """Return public scan rows alongside their platform BLE device handles."""
    rows = {}
    normal = {}

    def receive(device, adv):
        identifier = device.address
        if DEVICE_SERVICE in adv.service_uuids:
            normal[identifier] = device
        if identifier not in normal and COMPANY_ID not in adv.manufacturer_data:
            return
        row = rows.setdefault(identifier, dict(identifier=identifier, name=None, model_code=None,
                                               model="Unknown"))
        row["name"] = adv.local_name or row["name"] or device.name
        row["rssi"] = adv.rssi
        parsed = parse_advertisement(COMPANY_ID, adv.manufacturer_data.get(COMPANY_ID, b""))
        if parsed is not None:
            row.update(model_code=parsed.model_code, model=parsed.model)

    async with BleakScanner(receive, service_uuids=scan_services()):
        await asyncio.sleep(seconds)
    return sorted(((rows[key], device) for key, device in normal.items()),
                  key=lambda candidate: candidate[0]["rssi"], reverse=True)


async def find_for_inventory(identifier: str, *, timeout=20, model_grace=12):
    """Collect same-address service and model data, which can arrive in either order."""
    normal, have_model = asyncio.Event(), asyncio.Event()
    selected_device = model = name = None
    address = identifier.casefold()

    def receive(device, advertisement):
        nonlocal selected_device, model, name
        if device.address.casefold() != address:
            return
        name = advertisement.local_name or name or device.name
        if DEVICE_SERVICE in advertisement.service_uuids:
            selected_device = device
            normal.set()
        parsed = parse_advertisement(COMPANY_ID, advertisement.manufacturer_data.get(COMPANY_ID, b""))
        if parsed is not None:
            model = parsed
            have_model.set()

    async with BleakScanner(receive, service_uuids=scan_services()):
        try:
            async with asyncio.timeout(timeout):
                await normal.wait()
        except TimeoutError as exc:
            raise ValueError("Selected brush did not advertise its normal device service.") from exc
        if not have_model.is_set():
            try:
                async with asyncio.timeout(model_grace):
                    await have_model.wait()
            except TimeoutError:
                pass  # The normal service suffices for inventory with an unknown battery layout.
    return selected_device, model, name


@asynccontextmanager
async def connect_device(device, timeout: float = 20) -> AsyncIterator[BleakClient]:
    async with BleakClient(device, timeout=timeout) as client:
        if client.services.get_service(DEVICE_SERVICE) is None:
            raise UnsupportedOperation("The selected device does not expose the Kolibree device service.")
        yield client


@asynccontextmanager
async def connect(identifier: str, timeout: float = 20) -> AsyncIterator[BleakClient]:
    def selected(device, advertisement):
        return (device.address.casefold() == identifier.casefold()
                and DEVICE_SERVICE in advertisement.service_uuids)

    device = await BleakScanner.find_device_by_filter(selected, timeout=timeout,
                                                      service_uuids=[DEVICE_SERVICE])
    if device is None:
        raise ValueError("Selected brush did not advertise. Wake it, close Connect and scan again.")
    async with connect_device(device, timeout) as client:
        yield client
