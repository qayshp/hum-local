from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from hum_local.cli import imu, parser
from hum_local.sensors import ImuSample, read_calibration


class CalibrationTest(IsolatedAsyncioTestCase):
    def fake_brush(self, overrides=None):
        replies = {
            b"C": (1, 0.5, 2),
            b"B\x00": (1, 1, 1),
            b"B\x01": (1, 2, 1),
            b"B\x02": (0, 0, 1),
            b"B\x03": (1, 1, 1),
        }
        channel = SimpleNamespace(properties=["write", "notify"])
        client = SimpleNamespace(is_connected=True, start_notify=AsyncMock(),
                                 stop_notify=AsyncMock(), write_gatt_char=AsyncMock(),
                                 services=SimpleNamespace(get_characteristic=lambda uuid: channel))

        async def write(_, request, response):
            callback = client.start_notify.await_args.args[1]
            if request.startswith(b"B"):
                callback(channel, b"B\xff" + struct.pack("<3f", 101, 102, 103))
            content = request + struct.pack("<3f", *replies[request])
            callback(channel, (overrides or {}).get(request, content))

        client.write_gatt_char.side_effect = write
        return client

    async def test_columns_offsets_and_in_place_application(self):
        client = self.fake_brush()
        calibration = await read_calibration(client)
        self.assertEqual([c.args[1].hex() for c in client.write_gatt_char.await_args_list],
                         ["43", "4200", "4201", "4202", "4203"])
        sample = ImuSample(0, (2, -4, 1), (6, 8, -2), (1, 2, 3))
        self.assertEqual(calibration.apply(sample), dict(accel=(2, -4, 1), gyro=(3, 4, -1),
                                                        magnetometer=(4, 10, 19)))

    async def test_reject_bad_triplet(self):
        for data in [bytes.fromhex("4201"), b"B\x01" + struct.pack("<3f", 1, float("nan"), 0)]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                await read_calibration(self.fake_brush({b"B\x01": data}))

    async def test_all_zero_matrix_leaves_magnetometer_unavailable(self):
        replies = {bytes([0x42, i]): bytes([0x42, i]) + bytes(12) for i in range(3)}
        calibration = await read_calibration(self.fake_brush(replies))
        sample = ImuSample(0, (1, 2, 3), (2, 4, 6), (7, 8, 9))
        self.assertFalse(calibration.has_magnetometer_matrix)
        self.assertIsNone(calibration.apply(sample)["magnetometer"])
        self.assertEqual(calibration.apply(sample)["gyro"], (1, 2, 3))

    async def test_orientation_preserves_packets_and_breaks_on_unknown_data(self):
        async def stream(_, seconds, right_handed, receive):
            for i in range(49):
                if i == 24:
                    receive(None, b"?")
                receive(None, struct.pack("<H9h", i, 0, 0, 1000, 0, 0, 0, 0, 0, 0))

        for extra in ([], ["--with-calibration"], ["--with-scales"]):
            with self.subTest(extra=extra), TemporaryDirectory() as temp:
                path = Path(temp) / "capture.jsonl"
                args = parser().parse_args(["imu", "synthetic", "--hand", "right", "--profile", "fake",
                                            "--out", str(path), "--orientation", *extra])
                client = self.fake_brush()
                stdout = StringIO()
                with patch("hum_local.cli.stream_raw", side_effect=stream), redirect_stdout(stdout):
                    await imu(client, args)
                requests = [c.args[1] for c in client.write_gatt_char.await_args_list]
                self.assertEqual(requests.count(b"C"), 1)
                packets = [row for row in map(json.loads, path.read_text().splitlines()) if "hex" in row]
                self.assertEqual(len(packets), 50)
                self.assertEqual(packets[24]["hex"], "3f")
                key = "handle_orientation_degrees"
                windows = [row[key] for row in packets if key in row]
                self.assertEqual(windows, [dict(first_tick=24, last_tick=48, roll=0, pitch=0, yaw=0)])
                self.assertEqual(list(map(json.loads, stdout.getvalue().splitlines())),
                                 [{key: windows[0]}, dict(samples=49, unknown_packets=1)])

    async def test_capture_preserves_raw_and_both_corrected_views(self):
        sample = struct.pack("<H9h", 50, 2, -4, 1, 6, 8, -2, 1, 2, 3)

        async def stream(_, seconds, right_handed, receive):
            receive(None, sample)

        with TemporaryDirectory() as temp:
            path = Path(temp) / "capture.jsonl"
            args = SimpleNamespace(out=path, with_calibration=True, with_scales=False,
                                   profile="test", hand="left", seconds=1)
            with patch("hum_local.cli.stream_raw", side_effect=stream):
                await imu(self.fake_brush(), args)
            calibration, scales, row = map(json.loads, path.read_text().splitlines())
        self.assertEqual(calibration["magnetometer_offsets"], [1, 1, 1])
        self.assertEqual(scales["factors"]["magnetometer"], 2)
        self.assertEqual(row["hex"], sample.hex())
        self.assertEqual(row["scaled_axes"]["magnetometer"], [2, 4, 6])
        self.assertEqual(row["calibrated_axes"]["magnetometer"], [4, 10, 19])
