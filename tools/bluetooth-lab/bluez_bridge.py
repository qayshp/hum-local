"""Isolated Bumble VHCI controller attached to the host's private BlueZ bus."""

import argparse
import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from bumble.controller import Controller
from bumble.core import PhysicalTransport
from bumble.link import LocalLink
from bumble.transport import open_transport
from dbus_fast import BusType, Variant
from dbus_fast.aio import MessageBus

from client import run
from virtual_brush import ADDRESS, attach_fixture

ROOT = Path("/sys/class/bluetooth")
VIRTUAL_DEVICES = Path("/sys/devices/virtual")
ADAPTER = "hci0"
ADAPTER_PATH = "/org/bluez/" + ADAPTER
ADAPTER_INTERFACE = "org.bluez.Adapter1"


class AddressedLocalLink(LocalLink):
    def send_acl_data(self, sender_controller, destination_address, transport, data):
        if transport != PhysicalTransport.LE:
            super().send_acl_data(sender_controller, destination_address, transport, data)
            return
        # Bumble 0.0.236 routes ACL using the controller's latest scan random
        # address. BlueZ starts its connection with the selected local address.
        connection = sender_controller.le_connections.get(destination_address)
        destination = self.find_le_controller(destination_address)
        if connection is not None and destination is not None:
            asyncio.get_running_loop().call_soon(
                destination.on_link_acl_data, connection.self_address, transport, data
            )


async def wait_for_adapter():
    scratch = os.environ.get("HUM_LAB_RUN")
    if not scratch or os.environ.get("DBUS_SYSTEM_BUS_ADDRESS") != f"unix:path={scratch}/private-bus":
        raise RuntimeError("Run through run-bluez.sh to use a private Bluetooth bus.")
    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    try:
        root = await bus.introspect("org.bluez", "/")
        objects = bus.get_proxy_object("org.bluez", "/", root).get_interface("org.freedesktop.DBus.ObjectManager")
        for _ in range(100):
            managed = await objects.call_get_managed_objects()
            controllers = [path for path, interfaces in managed.items() if ADAPTER_INTERFACE in interfaces]
            if controllers and controllers != [ADAPTER_PATH]:
                raise RuntimeError(f"Unexpected BlueZ controller set: {controllers!r}")
            entries = [p for p in ROOT.glob("hci*")]
            if entries and (len(entries) != 1 or entries[0].name != ADAPTER
                            or not entries[0].resolve(strict=True).is_relative_to(VIRTUAL_DEVICES)):
                raise RuntimeError("Refusing to use an unexpected Linux HCI controller.")
            if controllers == [ADAPTER_PATH] and entries:
                tree = await bus.introspect("org.bluez", ADAPTER_PATH)
                proxy = bus.get_proxy_object("org.bluez", ADAPTER_PATH, tree)
                props = proxy.get_interface("org.freedesktop.DBus.Properties")
                await props.call_set(ADAPTER_INTERFACE, "Powered", Variant("b", True))
                powered = await props.call_get(ADAPTER_INTERFACE, "Powered")
                if not powered.value:
                    raise RuntimeError("BlueZ virtual adapter did not power on.")
                return
            await asyncio.sleep(0.1)
        raise RuntimeError("BlueZ did not discover the isolated VHCI adapter.")
    finally:
        bus.disconnect()


@asynccontextmanager
async def virtual_link():
    if list(ROOT.glob("hci*")):
        raise RuntimeError("The virtual test requires no existing HCI controllers.")
    async with await open_transport("vhci") as vhci:
        link = AddressedLocalLink()
        receiver = Controller(
            "Hum synthetic central", host_source=vhci.source, host_sink=vhci.sink,
            link=link, public_address="F6:F7:F8:F9:FA:FB",
        )
        await wait_for_adapter()
        print(f"One isolated BlueZ VHCI controller {ADAPTER} powered on ({receiver.name}).", flush=True)
        yield link


async def run_lab(output, motion_hand=None):
    async with virtual_link() as link:
        brush = await attach_fixture(link, motion_hand=motion_hand)
        try:
            result = await run(ADDRESS, 2, output, ADAPTER, motion_hand=motion_hand)
            if motion_hand is not None:
                fixture = brush.verify_motion()
                with (output / "fixture-check.json").open("x", encoding="utf-8") as stream:
                    json.dump(fixture, stream, indent=2)
                    stream.write("\n")
                result["peripheral_motion"] = fixture
        finally:
            await brush.close()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the synthetic trial report")
    parser.add_argument("--motion-hand", choices=("left", "right"), help="check sensor streaming and the saved file together")
    arguments = parser.parse_args()
    asyncio.run(run_lab(arguments.output.resolve(), arguments.motion_hand))
