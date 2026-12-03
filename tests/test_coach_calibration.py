import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.coach_calibration import index_trials, recording
from hum_local.live_capture import host_clock_anchor
from hum_local.motor import MotorStatus
from hum_local.sensors import SensorScales, decode_raw


def sample_at(trial, tick, elapsed):
    packet = struct.pack("<H9h", tick, *([0] * 9))
    trial.sample(elapsed, decode_raw(packet), packet)


class CalibrationRecording(TestCase):
    def test_trial_origin_and_saved_precision_use_the_same_clock_bracket(self):
        calls = []
        instants = iter((100.125, 100.375))

        def monotonic_now():
            calls.append("monotonic")
            return next(instants)

        def utc_now():
            calls.append("wall")
            return datetime(2026, 12, 3, 0, 0, 0, 123456, timezone(timedelta(hours=5, minutes=30)))

        with TemporaryDirectory() as temp:
            with recording(Path(temp), "synthetic", "adult", "HE1", "right", SensorScales(1, 1, 1),
                           clock=monotonic_now, utc_now=utc_now) as trial:
                self.assertEqual(calls, ["monotonic", "wall", "monotonic"])
                self.assertEqual(trial.origin, 100.25)
                meta = json.loads((trial.directory / "trial.json").read_text())
                self.assertEqual(meta["clock_origin_utc"], "2026-12-02T18:30:00.123456+00:00")
                self.assertEqual(meta["clock_anchor_half_width_s"], 0.125)
                self.assertEqual(meta["session"], trial.directory.name)
                self.assertRegex(meta["session"], r"^20261202T183000Z-[0-9a-f]{8}$")

    def test_anchor_rejects_ambiguous_wall_time_and_invalid_monotonic_clocks(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            host_clock_anchor(lambda: 1.0, lambda: datetime(2026, 12, 3))
        for bounds in ((2.0, 1.0), (0.0, float("nan")), (float("-inf"), 1.0)):
            with self.subTest(bounds=bounds), self.assertRaisesRegex(ValueError, "finite and ordered"):
                host_clock_anchor(iter(bounds).__next__, lambda: datetime(2026, 12, 3, tzinfo=timezone.utc))

    def test_exports_observed_and_requested_surfaces_and_keeps_packet_gaps(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with recording(root, "brush", "adult-a", "HE1", "left", SensorScales(1, 2, 3),
                           clock=lambda: 20) as trial:
                trial.ready = True
                trial.motor(0.8, MotorStatus(True, True), b"\x21\x01\x01")
                sample_at(trial, 1, 0.9)
                self.assertTrue(trial.start(1, "LoMolLeExt", "UpMolLeExt"))
                sample_at(trial, 2, 1.2)
                trial.sample(1.3, None, b"short")
                sample_at(trial, 3, 1.4)
                sample_at(trial, 4, 2.05)
                self.assertTrue(trial.finish(2.12))
            self.assertIsNone(trial.annotation_error)
            rows = [json.loads(line) for line in
                    (trial.directory / "labeled.jsonl").read_text().splitlines()]
            self.assertEqual(rows[0]["hand"], "left")
            samples = [x for x in rows if x["event"] == "sample"]
            self.assertEqual([x["tick"] for x in samples], [2, 3, 4])
            self.assertEqual([x["segment"] for x in samples], [1, 2, 3])
            self.assertEqual({(x["actual_zone"], x["prompted_zone"]) for x in samples},
                             {("LoMolLeExt", "UpMolLeExt")})
            self.assertEqual(index_trials(root, root / "index.csv"), 1)
            with (root / "index.csv").open(newline="") as stream:
                indexed = next(csv.DictReader(stream))
            self.assertEqual(indexed["subject"], "adult-a")
            self.assertEqual((root / indexed["file"]).resolve(), trial.directory / "labeled.jsonl")

    def test_motor_stop_or_stale_samples_discard_an_open_interval(self):
        with TemporaryDirectory() as temp:
            with recording(Path(temp), "test", "adult", "HE1", "right",
                           SensorScales(1, 1, 1)) as trial:
                trial.ready = True
                self.assertFalse(trial.start(0, "UpMolLeExt", "UpMolLeExt"))
                sample_at(trial, 1, 0.5)
                self.assertFalse(trial.start(0.51, "UpMolLeExt", "UpMolLeExt"))
                trial.motor(0.52, MotorStatus(True, False), b"\x21\x01\x00")
                self.assertFalse(trial.start(0.53, "UpMolLeExt", "UpMolLeExt"))
                trial.motor(0.55, MotorStatus(True, True), b"\x21\x01\x01")
                self.assertTrue(trial.start(0.6, "UpMolLeExt", "UpMolLeExt"))
                self.assertFalse(trial.finish(2))
                sample_at(trial, 2, 2.1)
                self.assertTrue(trial.start(2.2, "UpMolLeExt", "UpMolLeExt"))
                trial.motor(2.3, MotorStatus(True, False), b"")
                self.assertFalse(trial.finish(2.5))
            self.assertEqual(trial.saved, 0)
            self.assertTrue((trial.directory / "motion.jsonl").is_file())
            self.assertFalse((trial.directory / "labeled.jsonl").exists())
