import asyncio
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

from hum_local.cli import imu
from hum_local.history import decode_records_count
from hum_local.protocol import characteristic, parse_advertisement, service
from hum_local.sensors import decode_raw, read_scale_factors, stream_raw
from hum_local.transport import discover


class WireFields(TestCase):
    def test_advertising_fields_and_model_alias(self):
        self.assertEqual(service(4), "04000000-a1d0-4989-b640-cfb64e5c34e0")
        self.assertEqual(characteristic(4, 2), "02000004-55d0-4989-b640-cfb64e5c34e0")
        self.assertIsNone(parse_advertisement(1120, b""))
        self.assertIsNone(parse_advertisement(1, bytes(6)))
        value = parse_advertisement(1120, bytes.fromhex("010000000007"))
        self.assertTrue(value.seamless_connection)
        self.assertEqual(value.model, "hum battery / Low Entry")
        extended = parse_advertisement(1120, bytes.fromhex("000000000006ff"))
        self.assertEqual(extended.model, "hum electric")

    def test_raw_and_count(self):
        frame = bytes.fromhex("ffff 0100 feff 0080 ff7f 0000 ffff 0200 0300 0400")
        sample = decode_raw(frame)
        self.assertEqual(sample.tick, 65535)
        self.assertEqual(sample.accel, (1, -2, -32768))
        self.assertEqual(sample.gyro, (32767, 0, -1))
        self.assertEqual(sample.magnetometer, (2, 3, 4))
        with self.assertRaises(ValueError):
            decode_raw(frame[:-1])
        self.assertEqual(decode_records_count(bytes.fromhex("0102")), 513)
        with self.assertRaises(ValueError):
            decode_records_count(b"")


class SensorTransport(IsolatedAsyncioTestCase):
    @staticmethod
    def client():
        chars = {characteristic(1, 1): SimpleNamespace(properties=["notify"]),
                 characteristic(1, 4): SimpleNamespace(properties=["write"])}
        return SimpleNamespace(
            is_connected=True, services=SimpleNamespace(get_characteristic=chars.get),
            write_gatt_char=AsyncMock(), start_notify=AsyncMock(), stop_notify=AsyncMock())

    async def test_start_and_stop(self):
        client = self.client()
        await stream_raw(client, 0.001, True, lambda *_: None)
        frames = [call.args[1] for call in client.write_gatt_char.await_args_list]
        self.assertEqual(frames, [bytes.fromhex("01003201"), bytes.fromhex("00003201")])
        client.stop_notify.assert_awaited_once()

    async def test_read_scale_factors_alongside_motor_notifications(self):
        client = self.client()
        client.services.get_characteristic = {characteristic(4, 2):
            SimpleNamespace(properties=["notify", "write"])}.get
        async def respond(channel, request, *, response):
            self.assertEqual(request, b"\x43")
            callback = client.start_notify.await_args.args[1]
            callback(channel, b"\x21\x01\x01")
            callback(channel, request + struct.pack("<3f", 0.25, 0.5, 2))
        client.write_gatt_char.side_effect = respond
        scales = await read_scale_factors(client)
        raw = decode_raw(struct.pack("<H9h", 200, *range(1, 10)))
        self.assertEqual(scales.scale(raw), {"accel": (.25, .5, .75), "gyro": (2, 2.5, 3),
                                             "magnetometer": (14, 16, 18)})
        client.stop_notify.assert_awaited_once()

    async def test_reject_truncated_scales(self):
        client = self.client()
        client.services.get_characteristic = lambda _: SimpleNamespace(properties=["notify", "write"])
        async def respond(channel, *args, **kwargs):
            client.start_notify.await_args.args[1](channel, b"\x43\x00")
        client.write_gatt_char.side_effect = respond
        with self.assertRaisesRegex(ValueError, "Truncated"):
            await read_scale_factors(client)
        client.stop_notify.assert_awaited_once()

    async def test_scale_timeout_leaves_capture_path_available_for_retry(self):
        client = self.client()
        client.services.get_characteristic = lambda _: SimpleNamespace(properties=["indicate", "write"])
        client.write_gatt_char.side_effect = TimeoutError()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "capture.jsonl"
            with self.assertRaisesRegex(TimeoutError, "sensor scale"):
                await imu(client, SimpleNamespace(out=path, with_scales=True, with_calibration=False))
            self.assertFalse(path.exists())
            client.stop_notify.assert_awaited_once()
            path.write_text("existing data", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                await imu(client, SimpleNamespace(out=path, with_scales=True, with_calibration=False))
            self.assertEqual(path.read_text(encoding="utf-8"), "existing data")
            client.write_gatt_char.assert_awaited_once()

    async def test_discovery_combines_partial_advertisements(self):
        class Scanner:
            def __init__(self, receive, **kwargs):
                self.receive = receive
            async def __aenter__(self):
                device = SimpleNamespace(address="demo", name=None)
                vendor = {1120: bytes.fromhex("000000000006")}
                self.receive(device, SimpleNamespace(service_uuids=[], rssi=-70,
                                                     local_name="Hum", manufacturer_data=vendor))
                self.receive(device, SimpleNamespace(service_uuids=[service(4)], rssi=-65,
                                                     local_name=None, manufacturer_data={}))
                self.receive(SimpleNamespace(address="other", name="other"),
                             SimpleNamespace(service_uuids=[], rssi=-40, local_name=None,
                                             manufacturer_data=vendor))
            async def __aexit__(self, *args):
                pass
        with patch("hum_local.transport.BleakScanner", Scanner):
            self.assertEqual(await discover(0), [dict(identifier="demo", name="Hum", rssi=-65,
                                                      model="hum electric", model_code=6)])

    async def test_cancel_disables_stream(self):
        client = self.client()
        started = asyncio.Event()
        async def write(*args, **kwargs):
            started.set()
        client.write_gatt_char.side_effect = write
        task = asyncio.create_task(stream_raw(client, 120, False, lambda *_: None))
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(client.write_gatt_char.await_args_list[-1].args[1],
                         bytes.fromhex("00003200"))
        client.stop_notify.assert_awaited_once()
