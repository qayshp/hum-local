import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from hum_local.stored_labels import join_stored_labels
from test_stored_file import fixture


class StoredLabels(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.frame = root / "trial.brush"
        self.labels = root / "observer.csv"
        self.output = root / "stored-labeled.jsonl"
        self.data = fixture(1, 2, 8, b"\xbf" + bytes(8 * 8))
        self.frame.write_bytes(self.data)
        self.labels.write_text(
            "start_s,end_s,actual_zone,prompted_zone\n"
            "0.55,2.45,UpMolLeExt,LoMolLeExt\n"
            "2.45,3.05,LoMolLeExt,LoMolLeExt\n", encoding="utf-8",
        )

    def join(self, *, low="-0.05", high="0.05", guard="0"):
        return join_stored_labels(self.frame, self.labels, self.output,
                                  offset_min_s=low, offset_max_s=high, guard_s=guard)

    def test_only_wholly_contained_samples_receive_a_label(self):
        report = self.join()
        rows = [json.loads(line) for line in self.output.read_text().splitlines()]
        samples = rows[1:-1]
        self.assertEqual(rows[0]["frame_sha256"], hashlib.sha256(self.data).hexdigest())
        self.assertEqual(samples[1]["earliest_host_start_s"], 0.45)
        self.assertEqual(samples[1]["latest_host_end_s"], 1.05)
        self.assertEqual([row["state"] for row in samples],
                         ["unobserved", "ambiguous", "labeled", "labeled",
                          "ambiguous", "labeled", "paused", "unobserved"])
        self.assertEqual([row.get("actual_zone") for row in samples],
                         [None, None, "UpMolLeExt", "UpMolLeExt", None, "LoMolLeExt", None, None])
        self.assertEqual(samples[2]["prompted_zone"], "LoMolLeExt")
        self.assertEqual(report["milliseconds"],
                         dict(labeled=1500, paused=500, ambiguous=1000, unobserved=1000))

    def test_guard_removes_edge_labels_without_overwriting(self):
        report = self.join(guard="0.01")
        self.assertEqual(report["samples"], dict(labeled=2, paused=1, ambiguous=3, unobserved=2))
        before = self.output.read_bytes()
        with self.assertRaises(FileExistsError):
            self.join()
        self.assertEqual(self.output.read_bytes(), before)

    def test_reject_invalid_offset_ranges_or_frame_without_output(self):
        for options in (dict(low="0.2"), dict(high="inf"), dict(guard="-0.2")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.join(**options)
        for wrong in (self.data[:-1] + bytes([self.data[-1] ^ 1]), fixture(4, 1, 0, b""),
                      fixture(1, 2, 4, b"", status=1)):
            self.frame.write_bytes(wrong)
            with self.assertRaises(ValueError):
                self.join()
        self.assertFalse(self.output.exists())
