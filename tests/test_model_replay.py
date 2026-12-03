import asyncio
from contextlib import asynccontextmanager, redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from hum_local.labels import annotate
from hum_local.protocol import characteristic


def packet(tick, counts, mag=0):
    return struct.pack("<H9h", tick % 65536, *([counts] * 6), *([mag] * 3))


def write_capture(path, readings, scale=1, hand="right"):
    with path.open("w", encoding="utf-8") as stream:
        def emit(**row):
            print(json.dumps({"profile": "private-handle-alias", **row}), file=stream)
        emit(event="sensor_scales", hand=hand,
             factors={"accel": 0.01 * scale, "gyro": 0.1 * scale, "magnetometer": 1})
        for elapsed, data in readings:
            emit(elapsed_s=elapsed, hex=data.hex())


@unittest.skipUnless(find_spec("sklearn") and find_spec("numpy"), "optional research dependencies")
class ModelReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        try:
            import try_hum_zone_model
        finally:
            sys.path.pop(0)
        cls.tool = try_hum_zone_model

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        raw = self.root / "calibration.jsonl"
        write_capture(raw, ((t / 50, packet(t, 100 if t < 200 else 300)) for t in range(400)))
        intervals = self.root / "observed.csv"
        intervals.write_text("start_s,end_s,actual_zone,prompted_zone\n"
                             "0,4,UpIncExt,LoIncExt\n4,8,LoIncExt,UpIncExt\n", encoding="utf-8")
        annotate(raw, intervals, self.root / "labels.jsonl", "private-visit")
        self.manifest = self.root / "private-study.csv"
        self.manifest.write_text("subject,model,file\nprivate-person,HE1,labels.jsonl\n", encoding="utf-8")

    def test_cli_replay_scaling_ticks_gaps_limit_and_privacy(self):
        # Three incomplete stretches end at an unknown packet, skipped tick and host gap.
        packets = [(t / 50, packet(t, -50)) for t in range(40)]
        packets.append((0.80, b"\xff"))
        packets.extend((0.82 + t / 50, packet(41 + t, -50)) for t in range(31))
        packets.extend((1.44 + t / 50, packet(65500 + t, -50)) for t in range(10))
        packets.extend((3 + t / 50, packet(65510 + t, 50 if t < 50 else 150, 32000)) for t in range(130))
        held_out = self.root / "replay.jsonl"
        write_capture(held_out, packets, scale=2)
        output = StringIO()
        with redirect_stdout(output):
            result = self.tool.main([str(self.manifest), "--personal", "--replay", str(held_out),
                                     "--max-estimates", "2"])
        self.assertEqual(result, 0)
        self.assertNotIn("private-", output.getvalue())
        first, second, summary = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(first["event"], "experimental_zone_estimate")
        self.assertEqual((first["start_s"], first["estimated_zone"], second["estimated_zone"]),
                         (3, "UpIncExt", "LoIncExt"))
        self.assertEqual(summary, {"event": "experimental_estimate_summary", "windows": 2,
                                  "unused_partial_samples": 81, "unknown_packets": 1})

    def test_invalid_inputs_fail_before_connecting(self):
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            self.tool.main([str(self.manifest), "--replay", "recording", "--identifier", "id"])
        with patch.object(self.tool.transport, "connect") as connect, redirect_stderr(StringIO()):
            self.assertEqual(self.tool.main([str(self.manifest), "--personal", "--identifier", "id",
                                             "--hand", "left", "--seconds", "5"]), 1)
            connect.assert_not_called()
        labels = self.root / "labels.jsonl"
        labels.write_text(labels.read_text(encoding="utf-8").replace("LoIncExt", "UpIncExt"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "at least two"):
            self.tool.fit_calibration(self.manifest)

    def test_replay_uses_motor_events_and_drops_partial_windows_on_pause(self):
        forest, hand = self.tool.fit_calibration(self.manifest, personal=True)
        raw, events = self.root / "replay.jsonl", self.root / "events.jsonl"
        write_capture(raw, ((t / 50, packet(t, 100)) for t in range(215)))
        states = [(1.3, True), (2.1, False), (3.0, True), (4.2, False)]
        events.write_text("".join(json.dumps(dict(event="motor", elapsed_s=t, motor_on=on)) + "\n"
                                  for t, on in states), encoding="utf-8")
        rows = []
        result = self.tool.replay(raw, forest, hand, 5, rows.append, motor_path=events, thresholds=(0, 0))
        self.assertEqual(result["windows"], 1)
        self.assertEqual(rows[0]["start_s"], 3.0)
        self.assertEqual(rows[0]["estimated_zone"], "UpIncExt")
        self.assertGreater(rows[0]["vote_margin"], 0)
        self.assertEqual(result["abstained_windows"], 0)

    def test_live_limit_cancellation_and_disconnect(self):
        forest, hand = self.tool.fit_calibration(self.manifest, personal=True)

        async def run(termination, motor_only=False):
            params, raw, control = [characteristic(*key) for key in ((4, 2), (1, 1), (1, 4))]
            subscriptions, writes, estimates = {}, [], []
            started = asyncio.Event()
            client = SimpleNamespace(is_connected=True)
            client.services = SimpleNamespace(get_characteristic=lambda uuid: SimpleNamespace(
                uuid=uuid, properties=["write", "notify"]))

            async def start(char, callback):
                subscriptions[char.uuid] = callback

            async def stop(char):
                del subscriptions[char.uuid]

            async def write(char, data, response):
                if char.uuid == params:
                    subscriptions[params](None, b"\x43" + struct.pack("<3f", 0.01, 0.1, 1))
                elif char.uuid == control:
                    writes.append(data.hex())
                    if data[0]:
                        if motor_only:
                            for t in range(50):
                                subscriptions[raw](None, packet(t, 300))
                            subscriptions[params](None, bytes.fromhex("210101"))
                        for t in range(65 if termination == "limit" else 49):
                            subscriptions[raw](None, packet(t, 100))
                        if termination == "disconnect":
                            client.is_connected = False
                            subscriptions.clear()  # The BLE link was lost.
                        started.set()

            client.start_notify, client.stop_notify, client.write_gatt_char = start, stop, write
            released = []

            @asynccontextmanager
            async def connect(identifier):
                try:
                    yield client
                finally:
                    released.append(identifier)

            with patch.object(self.tool.transport, "connect", connect):
                trial = asyncio.create_task(self.tool.live("explicit-id", hand, 10, forest, 1,
                                                          estimates.append, motor_only=motor_only))
                if termination == "disconnect":
                    with self.assertRaises(ConnectionError):
                        await asyncio.wait_for(trial, timeout=2)
                    self.assertFalse(estimates)
                elif termination == "cancel":
                    await asyncio.wait_for(started.wait(), timeout=2)
                    trial.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await trial
                    self.assertFalse(estimates)
                else:
                    result = await asyncio.wait_for(trial, timeout=2)
                    self.assertEqual(result["windows"], 1)
                    self.assertEqual(estimates[0]["estimated_zone"], "UpIncExt")
                if termination != "disconnect":
                    self.assertEqual(writes, ["01003201", "00003201"])
            self.assertEqual((subscriptions, released), ({}, ["explicit-id"]))

        for termination in ("limit", "cancel", "disconnect"):
            with self.subTest(termination=termination):
                asyncio.run(run(termination))
        with self.subTest(termination="limit", motor_only=True):
            asyncio.run(run("limit", motor_only=True))
