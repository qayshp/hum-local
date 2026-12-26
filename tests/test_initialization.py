"""A selected synthetic HE1. Never open a real Bluetooth connection."""

from contextlib import asynccontextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

from bleak.exc import BleakError

from hum_local import cli, transport
from hum_local.device_info import initialization_for, read_serial, redacted_initialization
from hum_local.protocol import Advertisement, DEVICE_SERVICE, characteristic, read_parameter

if __package__:
    from .test_device_info import fixture
else:
    from test_device_info import fixture


def selected(client, *, ad=Advertisement(6, True, 0)):
    @asynccontextmanager
    async def connect(device):
        assert device.address == "chosen"
        yield client

    async def find(identifier):
        return SimpleNamespace(address=identifier), ad, "Advertised"

    return patch.multiple(transport, connect_device=connect, find_for_inventory=find)


class Initialization(IsolatedAsyncioTestCase):
    def setUp(self):
        self.client, self.replies, self.writes, self.callbacks = fixture()
        self.replies[b"\x3f"] = b"\x3f" + bytes(4)
        self.replies[b"\x32"] = bytes.fromhex("3201000000")

    async def test_only_selected_normal_brush_and_getters_with_count(self):
        target = SimpleNamespace(address="Chosen", name=None)
        other = SimpleNamespace(address="other", name=None)
        normal = SimpleNamespace(service_uuids=[DEVICE_SERVICE], local_name="Advertised", manufacturer_data={})
        vendor = SimpleNamespace(service_uuids=[], local_name=None,
                                 manufacturer_data={1120: bytes.fromhex("010102030406")})
        self.client.services.get_service = lambda uuid: uuid == DEVICE_SERVICE
        for packets in ((normal, vendor), (vendor, normal)):
            @asynccontextmanager
            async def scan(receive, **kwargs):
                receive(other, normal)
                receive(other, vendor)
                for packet in packets:
                    receive(target, packet)
                yield

            @asynccontextmanager
            async def connect(device, **kwargs):
                self.assertIs(device, target)
                yield self.client

            self.writes.clear()
            with patch.multiple(transport, BleakScanner=scan, BleakClient=connect):
                raw = await initialization_for("chosen")
            self.assertEqual(raw["errors"], {})
            self.assertEqual((raw["advertised_owner"], raw["owner"], raw["profile"]), (0x01020304, 0, 1))
            self.assertEqual((raw["serial"], raw["advertised_name"], raw["name"]), ("Unit", "Advertised", "Brush"))
            self.assertTrue(raw["seamless_connection"])
            self.assertEqual(raw["pending_classic_brushings"], 2)
            self.assertEqual([v.hex() for v in self.writes], ["30", "38", "22", "3f", "32", "0000", "0101", "0001"])
            self.assertFalse(self.callbacks)
            public = redacted_initialization(raw)
            self.assertEqual((public["advertised_owner"], public["owner"], public["profile"]),
                             ("nonzero", "zero_wildcard", "shared"))

    async def test_little_endian_unsigned_and_zeros(self):
        self.replies[b"\x3f"] = bytes.fromhex("3f010203ff")
        self.replies[b"\x32"] = bytes.fromhex("3201020304")
        self.replies[b"\x01\x01"] = bytes.fromhex("01000000")
        with selected(self.client):
            raw = await initialization_for("chosen")
            self.assertEqual((raw["advertised_owner"], raw["owner"], raw["profile"]), (0, 0xff030201, 0x04030201))
            self.assertEqual(raw["pending_classic_brushings"], 0)
            self.assertEqual(redacted_initialization(raw)["profile"], "other")
            self.replies[b"\x32"] = b"\x32" + bytes(4)
            self.assertEqual(redacted_initialization(await initialization_for("chosen"))["profile"], "zero")

    async def test_missing_or_ambiguous_model_does_not_connect(self):
        for ad, expected in ((None, "missing"), (Advertisement(7, False), "unsupported")):
            with selected(self.client, ad=ad), patch.object(transport, "connect_device") as connect:
                raw = await initialization_for("chosen")
            connect.assert_not_called()
            self.assertEqual(raw["errors"], {"model": expected})
            self.assertIsNone(raw["advertised_owner"])
            self.assertIsNone(raw["owner"])

    async def test_bootloader_and_invalid_versions_stop_before_parameters(self):
        for blob, errors in ((bytes(11) + b"\x55" + bytes(4), {"firmware": "unsupported"}),
                             (bytes(5), {"versions": "malformed"})):
            self.client.read_gatt_char = AsyncMock(return_value=blob)
            with selected(self.client):
                raw = await initialization_for("chosen")
            self.assertEqual(raw["errors"], errors)
            self.assertFalse(self.writes)

    async def test_wrong_tag_timeout_and_truncated_fields_leave_count_available(self):
        self.replies[b"\x3f"] = bytes.fromhex("3201000000")
        self.replies[b"\x32"] = bytes.fromhex("3201")
        self.replies[b"\x30"] = b"\x30\0"

        async def quick_read(client, opcode):
            return await read_parameter(client, opcode, timeout=0.05)

        with selected(self.client), patch("hum_local.device_info.read_parameter", quick_read):
            raw = await initialization_for("chosen")
        self.assertEqual(raw["errors"], {"owner": "timeout", "profile": "malformed", "serial": "malformed"})
        self.assertIsNone(raw["owner"])
        self.assertIsNone(raw["profile"])
        self.assertEqual(raw["pending_classic_brushings"], 2)
        self.assertFalse(self.callbacks)

    async def test_unsupported_parameters_and_missing_classic_service(self):
        lookup = self.client.services.get_characteristic
        self.client.services.get_characteristic = lambda uuid: lookup(uuid) if uuid == characteristic(4, 1) else None
        with selected(self.client):
            raw = await initialization_for("chosen")
        self.assertEqual(raw["errors"], dict.fromkeys(
            ["serial", "name", "battery", "owner", "profile", "pending_classic_brushings"], "unsupported"))
        self.assertFalse(self.writes)

    async def test_unsupported_owner_and_failed_disconnect_preserve_other_readings(self):
        class Unsupported(BleakError):
            code = 0x06

        async def read(client, opcode):
            if opcode == 0x3f:
                raise Unsupported("chosen")
            return await read_parameter(client, opcode)

        @asynccontextmanager
        async def connect(device):
            yield self.client
            raise OSError("chosen")

        with selected(self.client), patch.object(transport, "connect_device", connect), \
                patch("hum_local.device_info.read_parameter", read):
            report = await initialization_for("chosen")
        self.assertEqual(report["errors"], {"owner": "unsupported", "disconnect": "transport_error"})
        self.assertEqual((report["profile"], report["pending_classic_brushings"]), (1, 2))

    async def test_disconnect_keeps_serial_and_stops_queries(self):
        original = self.client.write_gatt_char

        async def disconnect(channel, data, **kwargs):
            if data == b"\x3f":
                self.client.is_connected = False
                raise BleakError("connection lost to chosen")
            await original(channel, data, **kwargs)

        self.client.write_gatt_char = disconnect
        with selected(self.client):
            raw = await initialization_for("chosen")
        self.assertEqual(raw["serial"], "Unit")
        self.assertEqual(raw["errors"], dict.fromkeys(["owner", "profile", "pending_classic_brushings"],
                                                     "disconnected"))
        self.assertEqual(self.writes, [b"\x30", b"\x38", b"\x22"])

    async def test_serial_for_reconnect_rejects_empty_or_corrupt_text(self):
        self.assertEqual(await read_serial(self.client), "Unit")
        for text in (b"", b"\0", b"\xff", b" \t", b"Unit\0Other"):
            self.replies[b"\x30"] = b"\x30" + text
            with self.assertRaises(ValueError):
                await read_serial(self.client)


class InitializationCLI(TestCase):
    def run_info(self, *args):
        out, err = StringIO(), StringIO()
        with patch("sys.argv", ["hum-local", "info", "chosen", *args]), redirect_stdout(out), redirect_stderr(err):
            status = cli.main()
        for value in ("chosen", "Unit", "Advertised", "Brush", "12345678", "87654321"):
            self.assertNotIn(value, out.getvalue() + err.getvalue())
        return status, out.getvalue(), err.getvalue()

    def test_hidden_by_default_and_private_output_is_exclusive(self):
        client, replies, _, _ = fixture()
        replies[b"\x3f"] = b"\x3f" + (12345678).to_bytes(4, "little")
        replies[b"\x32"] = b"\x32" + (87654321).to_bytes(4, "little")
        with TemporaryDirectory() as folder, selected(client):
            path = Path(folder, "new.json")
            status, output, _ = self.run_info("--initialization")
            self.assertEqual(status, 0)
            self.assertEqual(json.loads(output)["serial"], "redacted")
            self.assertFalse(list(Path(folder).iterdir()))
            args = ("--initialization", "--private-report", str(path))
            self.assertEqual(self.run_info(*args)[0], 0)
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual((raw["serial"], raw["name"], raw["owner"], raw["profile"]),
                             ("Unit", "Brush", 12345678, 87654321))
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.run_info(*args)[0], 1)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), raw)

    def test_ble_errors_are_sanitized(self):
        with patch.object(transport, "find_for_inventory", side_effect=BleakError("chosen Unit Brush")):
            status, output, _ = self.run_info("--initialization")
        self.assertEqual(status, 1)
        self.assertEqual(json.loads(output)["errors"], {"scan": "transport_error"})
        with patch.object(cli, "initialization_for", side_effect=BleakError("chosen Unit Brush")):
            self.assertEqual(self.run_info("--initialization")[0], 1)

    def test_conflicting_flags_do_not_scan(self):
        with patch.object(transport, "find_for_inventory") as find:
            for args in (("--private-report", "new.json"), ("--initialization", "--serial"),
                         ("--initialization", "--modes")):
                self.assertEqual(self.run_info(*args)[0], 1)
        find.assert_not_called()
