"""Exercise the synthetic central and its selection checks with no radio access."""

from contextlib import asynccontextmanager, redirect_stderr
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from hum_local.protocol import characteristic

HERE = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(HERE), *sys.path]):
    import test_hardware_trial as fixtures

spec = spec_from_file_location("hum_lab_client", HERE.parent / "tools/bluetooth-lab/client.py")
client = module_from_spec(spec)
spec.loader.exec_module(client)


class ClientTests(fixtures.TrialFixture, unittest.IsolatedAsyncioTestCase):
    address = "C0:00:00:00:00:01"

    def test_linux_guard_accepts_only_a_single_virtual_controller(self):
        with TemporaryDirectory() as root:
            base = Path(root).resolve()
            devices = base / "virtual"
            sysfs = devices / "bluetooth"
            (sysfs / "hci0").mkdir(parents=True)
            vhci = base / "vhci"
            vhci.touch()
            args = dict(sysfs=sysfs, virtual_root=devices, vhci=vhci)
            client.virtual_controller("hci0", **args)
            with self.assertRaises(ValueError):
                client.virtual_controller("hci1", **args)
            with self.assertRaises(ValueError):
                client.virtual_controller("hci0", **dict(args, virtual_root=base / "somewhere-else"))
            (sysfs / "hci1").mkdir()
            with self.assertRaises(ValueError):
                client.virtual_controller("hci0", **args)

    def test_only_one_address_with_current_name_and_service(self):
        other = "C0:00:00:00:00:02"
        device = SimpleNamespace(address=self.address)
        row = (dict(name=client.NAME, identifier=self.address), device)
        other_row = (dict(name=client.NAME, identifier=other), SimpleNamespace(address=other))
        self.assertIs(client.unique_match([row], {self.address}, {self.address}, self.address), device)
        for rows, names, services, wanted in [
                ([row, other_row], {self.address}, {self.address}, self.address),
                ([row], {self.address, other}, {self.address}, self.address),
                ([row], {self.address}, {other}, self.address),
                ([row], set(), {self.address}, self.address),
                ([row], {self.address}, {self.address}, other)]:
            with self.subTest(rows=rows, names=names, services=services, wanted=wanted):
                with self.assertRaises(ValueError):
                    client.unique_match(rows, names, services, wanted)

    async def test_uncached_marker_required_before_trial_gatt_operations(self):
        with TemporaryDirectory() as temp:
            marker = SimpleNamespace(service_uuid=client.MARKER_SERVICE, properties=["read"])
            link = SimpleNamespace(services=SimpleNamespace(get_characteristic=lambda key: marker),
                                   read_gatt_char=AsyncMock(return_value=b"wrong"))

            @asynccontextmanager
            async def connect(_device):
                yield link

            with patch.object(client, "find_lab", AsyncMock(return_value=object())), \
                    patch.object(client.transport, "connect_device", connect):
                with self.assertRaisesRegex(ValueError, "marker did not match"):
                    await client.run(self.address, 2, Path(temp) / "trial")
            link.read_gatt_char.assert_awaited_once_with(marker, use_cached=False)

    async def test_normal_trial_and_lab_checks_with_fixture_connections(self):
        self.frame = client.reference_frame()
        self.counts = [0, 1, 1, 1, 1]
        marker = SimpleNamespace(service_uuid=client.MARKER_SERVICE, properties=["read"])
        reads = []

        @asynccontextmanager
        async def connect(_device):
            async with self.connect("synthetic") as link:
                get_characteristic = link.services.get_characteristic
                read_gatt_char = link.read_gatt_char

                def get(key):
                    if key == characteristic(4, 1):  # Optional version read absent in the Mac fixture.
                        return None
                    return marker if key == client.MARKER_CHAR else get_characteristic(key)

                async def read(channel, *, use_cached):
                    if channel is marker:
                        self.assertFalse(link.sends)
                        self.assertFalse(use_cached)
                        reads.append(channel)
                        return client.MARKER_VALUE
                    return await read_gatt_char(channel, use_cached=use_cached)

                link.services.get_characteristic = get
                link.read_gatt_char = read
                yield link

        with (patch.object(client, "find_lab", AsyncMock(return_value=object())),
              patch.object(client.transport, "connect_device", connect),
              patch("hum_local.cli.monotonic", lambda: self.time), redirect_stderr(StringIO())):
            result = await client.run(self.address, 2, self.output)
        self.assertEqual(result["result"], "passed")
        self.assertEqual(result["verified_links"], 5)
        self.assertEqual((result["motor_s"], result["pause_s"]), (35.0, 1.0))
        self.assertEqual(len(reads), 5)
        self.assertTrue(all("04" not in session.sends for session in self.sessions))
