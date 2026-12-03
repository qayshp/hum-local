import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from hum_local.labels import annotate


def packet(elapsed, tick):
    data = struct.pack("<H9h", tick, -100, 2, 3, 4, 5, 6, 7, 8, 9)
    return {"profile": "blue", "elapsed_s": elapsed, "hex": data.hex()}


class ObserverLabels(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.capture = folder / "trial.jsonl"
        self.csv = folder / "times.csv"
        self.out = folder / "labeled.jsonl"

    def inputs(self, packets, intervals):
        self.capture.write_text("".join(json.dumps(row) + "\n" for row in packets), encoding="utf-8")
        self.csv.write_text(intervals, encoding="utf-8")

    def annotate(self):
        return annotate(self.capture, self.csv, self.out, "session-1")

    def test_observations_preserve_wrong_prompt_scale_grouping_and_boundary(self):
        factors = {"accel": .25, "gyro": .5, "magnetometer": 2}
        self.inputs([{"event": "sensor_scales", "profile": "blue", "hand": "left", "factors": factors},
                     packet(.02, 65534), packet(.04, 65535), packet(.06, 0),
                     packet(.08, 1), packet(.10, 2)],
                    "start_s,end_s,actual_zone,prompted_zone\n"
                    ".04,.08,UpIncExt,LoIncExt\n.08,.10,LoIncInt,\n.25,.5,LoMolLeExt,\n")
        original = self.capture.read_bytes()
        self.assertEqual(self.annotate()["labeled_samples"], 3)
        self.assertEqual(self.capture.read_bytes(), original)
        metadata, first, wrap, next_interval, *stats = [
            json.loads(line) for line in self.out.read_text(encoding="utf-8").splitlines()]
        self.assertEqual((metadata["factors"], metadata["hand"]), (factors, "left"))
        self.assertEqual((first["actual_zone"], first["prompted_zone"]), ("UpIncExt", "LoIncExt"))
        self.assertEqual((first["accel"], first["magnetometer"]), ([-100, 2, 3], [7, 8, 9]))
        self.assertEqual((first["session"], first["profile"]), ("session-1", "blue"))
        self.assertEqual((wrap["tick"], wrap["segment"]), (0, 1))
        self.assertEqual((next_interval["interval"], next_interval["actual_zone"]), (2, "LoIncInt"))
        self.assertNotIn("prompted_zone", next_interval)
        self.assertEqual([row["samples"] for row in stats], [2, 1, 0])
        self.assertIsNone(stats[-1]["first_elapsed_s"])

    def test_discontinuities_split_segments_without_inventing_samples(self):
        self.inputs([packet(0, 10), packet(.02, 12), packet(.04, 13),
                     {"profile": "blue", "elapsed_s": .05, "hex": "ff"},
                     packet(.06, 14), packet(1, 15)],
                    "start_s,end_s,actual_zone\n0,2,UpIncExt\n")
        self.assertEqual(self.annotate()["unknown_packets_in_capture"], 1)
        *samples, summary = map(json.loads, self.out.read_text(encoding="utf-8").splitlines())
        self.assertEqual([row["segment"] for row in samples], [1, 2, 2, 3, 4])
        self.assertEqual((summary["samples"], summary["unknown_packets"]), (5, 1))

    def test_late_invalid_record_and_overlapping_intervals_publish_nothing(self):
        csv = "start_s,end_s,actual_zone\n0,2,LoIncInt\n"
        bad_rows = [[packet(1, 2), packet(0, 3)],
                    [packet(1, 2), {**packet(1.02, 3), "profile": "green"}],
                    [packet(1, 2), {**packet(1.02, 3), "tick": 4}]]
        cases = [(rows, csv) for rows in bad_rows] + [
            ([packet(0, 10)], csv + "1,3,UpIncInt\n"),
            ([packet(0, 10)], csv.replace("LoIncInt", "predicted")),
            ([packet(3, 10)], csv)]
        for rows, intervals in cases:
            with self.subTest(rows=rows, intervals=intervals):
                self.inputs(rows, intervals)
                with self.assertRaises(ValueError):
                    self.annotate()
                self.assertFalse(self.out.exists())
                self.assertEqual(list(self.out.parent.glob(".hum-labels-*")), [])

    def test_refuses_existing_destination(self):
        self.inputs([packet(0, 1)], "start_s,end_s,actual_zone\n0,1,LoIncInt\n")
        self.out.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            self.annotate()
        self.assertEqual(self.out.read_bytes(), b"keep")
