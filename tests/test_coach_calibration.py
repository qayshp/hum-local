import csv
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.coach_calibration import index_trials, recording
from hum_local.motor import MotorStatus
from hum_local.sensors import SensorScales, decode_raw


def sample_at(trial, tick, elapsed):
    packet = struct.pack("<H9h", tick, *([0] * 9))
    trial.sample(elapsed, decode_raw(packet), packet)


class CalibrationRecording(TestCase):
    def test_exports_observed_and_requested_surfaces_and_keeps_packet_gaps(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with recording(root, "brush", "adult-a", "HE1", "left", SensorScales(1, 2, 3),
                           clock=lambda: 20) as trial:
                trial.ready = True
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
                self.assertTrue(trial.start(0.6, "UpMolLeExt", "UpMolLeExt"))
                self.assertFalse(trial.finish(2))
                sample_at(trial, 2, 2.1)
                self.assertTrue(trial.start(2.2, "UpMolLeExt", "UpMolLeExt"))
                trial.motor(2.3, MotorStatus(True, False), b"")
                self.assertFalse(trial.finish(2.5))
            self.assertEqual(trial.saved, 0)
            self.assertTrue((trial.directory / "motion.jsonl").is_file())
            self.assertFalse((trial.directory / "labeled.jsonl").exists())
