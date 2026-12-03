import asyncio
from contextlib import asynccontextmanager
import struct
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from hum_local.cli import parser
from hum_local.device_info import decode_battery, decode_versions, inventory_for, read_inventory
from hum_local.protocol import Advertisement, characteristic, DEVICE_SERVICE
from hum_local.transport import find_for_inventory


def fixture():
    versions, params, files = (characteristic(*parts) for parts in ((4, 1), (4, 2), (6, 1)))
    chars = {uuid: SimpleNamespace(uuid=uuid, properties=props) for uuid, props in
             [(versions, ["read"]), (params, ["write", "notify"]), (files, ["write", "indicate"])]}
    client = SimpleNamespace(services=SimpleNamespace(get_characteristic=chars.get), is_connected=True)
    version_data = struct.pack("<BBHHH", 7, 12, 513, 20, 259) + bytes(8)
    replies = {b"\x38": b"\x38Brush", b"\x30": b"\x30Unit", b"\x22": bytes.fromhex("2245000001"),
               b"\x00\x00": bytes(2), b"\x01\x01": bytes.fromhex("01000200"), b"\x00\x01": bytes(2)}
    writes, callbacks = [], {}

    async def read(channel, *, use_cached):
        assert channel.uuid == versions and not use_cached
        return version_data

    async def start(channel, cb):
        assert channel.uuid not in callbacks
        callbacks[channel.uuid] = cb

    async def stop(channel):
        del callbacks[channel.uuid]

    async def write(channel, data, *, response):
        writes.append(data)
        assert response
        if channel.uuid == params:
            callbacks[params](channel, bytes.fromhex("210101"))
        if data not in replies:
            raise OSError("This getter is unavailable.")
        callbacks[channel.uuid](channel, replies[data])

    client.read_gatt_char, client.write_gatt_char = read, write
    client.start_notify, client.stop_notify = start, stop
    return client, replies, writes, callbacks


class DeviceInformation(IsolatedAsyncioTestCase):
    async def test_split_discovery_then_connect_once_or_keep_unknown_model(self):
        target = SimpleNamespace(address="Brush-ID", name=None)
        other = SimpleNamespace(address="other", name="different handle")
        normal = SimpleNamespace(service_uuids=[DEVICE_SERVICE], local_name="Hum", manufacturer_data={})
        vendor = SimpleNamespace(service_uuids=[], local_name=None, manufacturer_data={1120: bytes(5) + b"\x06"})
        client, _, _, _ = fixture()
        client.services.get_service = lambda uuid: uuid == DEVICE_SERVICE
        connections = []

        @asynccontextmanager
        async def connect(device, **kwargs):
            connections.append(device)
            yield client

        for packets in ((normal, vendor), (vendor, normal), (normal,), (vendor,)):
            with self.subTest(packets=packets):
                @asynccontextmanager
                async def scan(receive, *, service_uuids):
                    self.assertIsNone(service_uuids)
                    receive(other, normal)
                    receive(other, vendor)
                    receive(target, packets[0])
                    for part in packets[1:]:
                        asyncio.get_running_loop().call_soon(receive, target, part)
                    yield

                connections.clear()
                with patch("hum_local.transport.platform.mac_ver", return_value=("", (), "")), \
                        patch("hum_local.transport.BleakScanner", scan), patch("hum_local.transport.BleakClient", connect):
                    if len(packets) == 2:
                        result = await inventory_for("brush-id")
                        self.assertEqual((result["model_code"], result["battery"]["percent"]), (6, 69))
                        self.assertEqual(connections, [target])
                    elif packets[0] is normal:
                        self.assertEqual(await find_for_inventory("brush-id", model_grace=0), (target, None, "Hum"))
                    else:
                        with self.assertRaisesRegex(ValueError, "normal device service"):
                            await find_for_inventory("brush-id", timeout=0)

    async def test_info_reads_only_queries_with_opt_in_serial(self):
        for include in (False, True):
            client, _, writes, callbacks = fixture()
            args = parser().parse_args(["info", "id"] + (["--serial"] if include else []))
            data = await read_inventory(client, Advertisement(6, False), include_serial=args.serial)
            self.assertEqual(data["versions"], {"firmware": "7.12.513", "hardware": "20.259", "mode": "normal"})
            self.assertEqual(data["battery"], {"percent": 69, "charging": True})
            self.assertEqual((data["name"], data["pending_classic_brushings"]), ("Brush", 2))
            self.assertEqual(writes, [b"\x38", b"\x22", b"\x00\x00", b"\x01\x01", b"\x00\x01"]
                             + ([b"\x30"] if include else []))
            self.assertEqual("serial" in data, include)
            self.assertFalse(callbacks)

    async def test_modes_only_send_the_one_byte_getter(self):
        client, replies, writes, _ = fixture()
        args = parser().parse_args(["info", "id", "--modes"])
        replies[b"\x50"] = bytes.fromhex("50010102030487")
        data = await read_inventory(client, Advertisement(6, False), include_modes=args.modes)
        self.assertEqual(writes[-1], b"\x50")
        self.assertEqual(data["brushing_modes"], {"current": "Slow", "current_code": 1,
                         "available": ["Regular", "Slow", "Strong"], "available_mask": 0x87,
                         "last_update_epoch_seconds": 0x04030201})

    async def test_optional_failures_do_not_hide_available_fields(self):
        client, replies, _, callbacks = fixture()
        del replies[b"\x38"]
        replies[b"\x22"] = b"\x22\x64"
        data = await read_inventory(client, Advertisement(7, False), include_serial=True, advertised_name="Hum")
        self.assertEqual(set(data["errors"]), {"name", "battery"})
        self.assertIsNone(data["battery"])
        self.assertEqual(data["name_source"], "advertisement")
        self.assertEqual((data["name"], data["serial"], data["pending_classic_brushings"]), ("Hum", "Unit", 2))
        self.assertFalse(callbacks)

    def test_discrete_unknown_and_version_validation(self):
        packet = b"\x22" + bytes(8) + b"\x04"
        self.assertEqual(decode_battery(packet, 7), {"level_code": 4, "level": "change"})
        self.assertEqual(decode_battery(packet, None), {"raw_hex": packet.hex()})
        data = bytearray(17)
        data[11] = 0x55
        self.assertEqual(decode_versions(data)["bootloader"], "0.0.0")
        data[16] = 3
        with self.assertRaises(ValueError):
            decode_versions(data)
