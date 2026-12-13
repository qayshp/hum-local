"""Exercise the synthetic stock-app peripheral through an isolated loopback Netsim endpoint."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from hashlib import sha256
import json
import os
import struct
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bumble.controller import Controller
from bumble.core import AdvertisingData, UUID
from bumble.device import Device, Peer
from bumble.hci import Address
from bumble.link import LocalLink
from bumble.transport import open_transport

from hum_local.protocol import DEVICE_SERVICE, characteristic
from hum_local.stored_file import decode_stored_file
from stock_classic_fixture import stock_classic_frame
from stock_virtual_brush import NAME, StockReplayBrush, loopback_transport


LOOPBACK = "127.0.0.1"
BRUSH_ADDRESS = "C2:F0:00:00:00:61"
CENTRAL_ADDRESS = "C2:F0:00:00:00:62"
MANUFACTURER = struct.pack("<H", 0x0460) + bytes((0, 0, 0, 0, 0, 6))
SERIAL_REPLY = b"\x30FA0000B00001"
SUCCESS = b"\xff\x00"


def expect(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, received {actual!r}")


async def find_brush(central, require_delivered_scan_response):
    found = asyncio.get_running_loop().create_future()
    ad_type = AdvertisingData.Type
    main_ad = None
    manufacturer = None

    def receive(advertisement):
        nonlocal main_ad, manufacturer
        if found.done() or str(advertisement.address) != BRUSH_ADDRESS:
            return
        data = advertisement.data
        if data.get(ad_type.COMPLETE_LOCAL_NAME) == NAME:
            main_ad = advertisement
        if vendor := data.get(ad_type.MANUFACTURER_SPECIFIC_DATA, raw=True):
            manufacturer = vendor
        if main_ad is not None and (manufacturer is not None or not require_delivered_scan_response):
            found.set_result(main_ad)

    central.on("advertisement", receive)
    try:
        await central.start_scanning(active=True, filter_duplicates=True)
        try:
            async with asyncio.timeout(5):
                result = await found
        except TimeoutError as error:
            missing = "scan response" if main_ad is not None else "advertisement"
            raise ValueError(f"The virtual brush {missing} was not received.") from error
        finally:
            await central.stop_scanning()
    finally:
        central.remove_listener("advertisement", receive)
    expect(result.data.get(ad_type.COMPLETE_LOCAL_NAME), NAME, "advertised name")
    services = result.data.get(ad_type.COMPLETE_LIST_OF_128_BIT_SERVICE_CLASS_UUIDS)
    if not services or UUID(DEVICE_SERVICE) not in services or not result.is_connectable:
        raise ValueError("The synthetic brush did not advertise its connectable device service.")
    if require_delivered_scan_response:
        expect(manufacturer, MANUFACTURER, "received scan response vendor and model")
    return result.address


def verify_scan_response(controller):
    # Bumble 0.0.236's local radio repeats the advertising bytes in its synthetic
    # scan report. Read the distinct scan response actually programmed over HCI.
    response = controller.le_legacy_advertiser.scan_response_data
    configured = [response, *(item.scan_response_data for item in controller.advertising_sets.values())]
    values = [AdvertisingData.from_bytes(bytes(data)).get(AdvertisingData.Type.MANUFACTURER_SPECIFIC_DATA, raw=True)
              for data in configured if data]
    expect(values, [MANUFACTURER], "HCI-programmed scan response vendor and model")


@asynccontextmanager
async def connected(central, address):
    connection = await central.connect(address)
    try:
        peer = Peer(connection)
        await peer.discover_all()
        yield peer
    finally:
        await connection.disconnect()


def attribute(peer, service_id, characteristic_id):
    matches = peer.get_characteristics_by_uuid(characteristic(service_id, characteristic_id))
    expect(len(matches), 1, f"GATT characteristic {service_id}/{characteristic_id}")
    return matches[0]


async def device_parameters(peer, requests):
    parameter = attribute(peer, 4, 2)
    replies = asyncio.Queue()
    await parameter.subscribe(replies.put_nowait)
    try:
        for request, expected in requests:
            await parameter.write_value(request, with_response=True)
            expect(bytes(await replies.get()), expected, f"device parameter {request[0]:02x}")
    finally:
        await parameter.unsubscribe()


async def replay_file_session(peer, expected_frame=None, *, erase=False):
    control = attribute(peer, 6, 1)
    recording = attribute(peer, 6, 2)
    replies = asyncio.Queue()
    fragments = []

    async def command(request, expected=SUCCESS):
        await control.write_value(request, with_response=True)
        expect(bytes(await replies.get()), expected, f"file command {request.hex()}")

    await control.subscribe(replies.put_nowait)
    try:
        await command(b"\x00\x00")
        count = int(expected_frame is not None)
        await command(b"\x01\x01", SUCCESS + struct.pack("<H", count))
        if expected_frame is not None:
            await command(b"\x02\x01")
            await recording.subscribe(lambda fragment: fragments.append(bytes(fragment)))
            try:
                await command(b"\x03")
            finally:
                await recording.unsubscribe()
            recovered = b"".join(fragments)
            parsed = decode_stored_file(recovered)
            expect(parsed.family, "Classic", "recording family")
            if len(fragments) < 2 or recovered != expected_frame:
                raise ValueError("The notification stream did not match the complete synthetic Classic file.")
        if erase:
            await command(b"\x04")
            await command(b"\x01\x01", SUCCESS + b"\x00\x00")
        await command(b"\x00\x01")
    finally:
        await control.unsubscribe()
    return len(fragments)


async def exercise(central, device, *, local_controller=None, after_setup=False):
    frame = stock_classic_frame()
    brush = StockReplayBrush(device, frame, after_setup=after_setup)
    setup = ((b"\x13", b"\x13"), (b"\x11\x00", b"\x11\x01"))
    await central.power_on()
    try:
        await brush.advertise()
        address = await find_brush(central, require_delivered_scan_response=local_controller is None)
        if local_controller is not None:
            verify_scan_response(local_controller)
        async with connected(central, address) as peer:
            version = await attribute(peer, 4, 1).read_value()
            expect(struct.unpack_from("<BBHHH", version), (2, 0, 18, 3, 2), "firmware and hardware versions")
            qualification = ((b"\x30", SERIAL_REPLY), (b"\x4d", b"\x4d\x01\x00\x00\x00"),
                             (b"\x42\x00", struct.pack("<BB3f", 0x42, 0, 1, 0, 0)),
                             (b"\x42\x01", struct.pack("<BB3f", 0x42, 1, 0, 1, 0)),
                             (b"\x42\x02", struct.pack("<BB3f", 0x42, 2, 0, 0, 1)),
                             (b"\x42\x03", struct.pack("<BB3f", 0x42, 3, 0, 0, 0)),
                             (b"\x15\x00\x00\x64\x02\x2c\x01\x10\x27", b"\x15\x01"),
                             (b"\x3f", b"\x3f" + bytes(4)), (b"\x21\x01", b"\x21\x00\x00"),
                             (b"\x33\x1a\x0c\x02\x11\x2b\x1a", b"\x33"))
            await device_parameters(peer, qualification)
            if after_setup:
                await replay_file_session(peer)  # The count is zero before the setup commands.
                await device_parameters(peer, setup)
            first = await replay_file_session(peer, frame)
        async with connected(central, address) as peer:
            second = await replay_file_session(peer, frame, erase=True)
        async with connected(central, address) as peer:
            if after_setup:
                await device_parameters(peer, setup)
            await replay_file_session(peer)
        result = brush.summary()
        expect((result["streams_completed"], result["erasures"], result["queued"]),
               (2, 1, 0), "peripheral file counters")
        expect(result["seeded_after_setup"], after_setup, "deferred queue seeding")
    finally:
        await brush.close()
        await central.power_off()
    external = local_controller is None
    return {
        "transport": "external Netsim loopback" if external else "Bumble PacketStreamer loopback",
        "advertised_name": NAME,
        "scan_response_model_code": MANUFACTURER[-1],
        "scan_response_evidence": "received by central" if external else "programmed over HCI",
        "serial_verified": True,
        "frame_bytes": len(frame),
        "frame_sha256": sha256(frame).hexdigest(),
        "fragment_counts": [first, second],
        "counts_after_reconnecting": [1, 0],
        "erase_acknowledged": True,
        "seeded_after_setup": after_setup,
    }


@asynccontextmanager
async def netsim_device(port, name, address, *, hci_tcp=False):
    async with await open_transport(loopback_transport(port, name, hci_tcp=hci_tcp)) as transport:
        yield Device.with_hci(name, Address(address), transport.source, transport.sink)


async def verify_bumble_loopback(after_setup):
    link = LocalLink()
    async with await open_transport(f"android-netsim:{LOOPBACK}:0,mode=controller") as controller_transport:
        # Bumble's PacketStreamer source exposes the port assigned by the loopback server.
        server = controller_transport.source
        try:
            controller = Controller("Synthetic brush controller", host_source=server,
                                    host_sink=controller_transport.sink, link=link)
            async with netsim_device(server.port, NAME, BRUSH_ADDRESS) as brush:
                central_controller = Controller("Virtual test central", link=link, public_address=CENTRAL_ADDRESS)
                central = Device.with_hci("Virtual test central", Address(CENTRAL_ADDRESS),
                                          central_controller, central_controller)
                return await exercise(central, brush, local_controller=controller, after_setup=after_setup)
        finally:
            await server.grpc_server.stop(None)


async def bounded_verify(port, after_setup, *, hci_tcp=False):
    async with asyncio.timeout(25):
        if port is None:
            return await verify_bumble_loopback(after_setup)
        async with (netsim_device(port, NAME, BRUSH_ADDRESS, hci_tcp=hci_tcp) as brush,
                    netsim_device(port, "HumLabCentral", CENTRAL_ADDRESS, hci_tcp=hci_tcp) as central):
            result = await exercise(central, brush, after_setup=after_setup)
            if hci_tcp:
                result["transport"] = "external Netsim HCI TCP loopback"
            return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, help="use an already-running isolated Netsim server on 127.0.0.1")
    parser.add_argument("--hci-tcp", action="store_true", help="use the emulator's loopback HCI TCP listener")
    parser.add_argument("--after-setup", action="store_true", help="check that a new setup starts with an empty queue")
    args = parser.parse_args()
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535.")
    if args.hci_tcp and args.port is None:
        parser.error("Supply the loopback HCI TCP listener with --port.")
    if args.port is not None:
        result = asyncio.run(bounded_verify(args.port, args.after_setup, hci_tcp=args.hci_tcp))
    else:
        if sys.platform != "linux":
            parser.error("Run the in-process controller on Linux so its discovery file stays private.")
        with TemporaryDirectory(prefix="hum-stock-netsim-") as directory:
            # Bumble publishes a discovery .ini even with an explicit controller port.
            with patch.dict(os.environ, {"XDG_RUNTIME_DIR": directory}):
                result = asyncio.run(bounded_verify(None, args.after_setup))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
