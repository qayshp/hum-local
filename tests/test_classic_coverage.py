import csv
from importlib.util import find_spec
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
import zlib

from hum_local.stored_labels import join_stored_labels


def mock_frame(rolls, *, stamp):
    values = [(angle, angle, angle, *([140 if angle > 0 else 20] * 5)) for angle in rolls]
    blocks = []
    for start in range(0, len(values), 8):
        block = values[start:start + 8]
        mask = (1 << len(block)) - 1
        if start + 8 >= len(values):
            mask >>= 1  # Last half-second marked paused.
        blocks.append(bytes([mask]) + b"".join(struct.pack("<3b5B", *v) for v in block))
    payload = struct.pack("<IBHH", stamp, 0, len(values), 500) + b"".join(blocks)
    blob = struct.pack("<BBI", 1, 2, len(payload)) + payload
    return blob + struct.pack("<I", zlib.crc32(blob))


@skipUnless(find_spec("sklearn") and find_spec("numpy"), "optional research dependencies")
class ClassicCoverageTests(TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        try:
            import classic_coverage
        finally:
            sys.path.pop(0)
        cls.tool = classic_coverage

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = self.root / "classic.csv"
        self.add_trial(1, ascending=True)
        self.add_trial(2, ascending=False)
        with self.manifest.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("profile", "frame", "labels"))
            for i in (1, 2):
                writer.writerow(("private-handle", f"trial{i}.brush", f"trial{i}.jsonl"))

    def add_trial(self, n, *, ascending=True, magnitude=None, stamp=None):
        magnitude = n + 28 if magnitude is None else magnitude
        angles = ([-magnitude] * 12 + [magnitude] * 12) if ascending else (
            [magnitude] * 12 + [-magnitude] * 12)
        frame = self.root / f"trial{n}.brush"
        frame.write_bytes(mock_frame(angles, stamp=(1785550000 + n if stamp is None else stamp)))
        labels = self.root / f"observed{n}.csv"
        upper, lower = ("UpIncExt", "LoIncExt") if ascending else ("LoIncExt", "UpIncExt")
        labels.write_text(f"start_s,end_s,actual_zone,prompted_zone\n0,6,{upper},UpIncExt\n"
                          f"6,12,{lower},UpIncExt\n", encoding="utf-8")
        join_stored_labels(frame, labels, self.root / f"trial{n}.jsonl", offset_min_s=0, offset_max_s=0)
        return frame

    def test_evaluate_then_estimate_independent_classic_record(self):
        profile, trials = self.tool.read_study(self.manifest)
        windows, report = self.tool.evaluate_study(trials, (0.65, 0.15))
        self.assertEqual(profile, "private-handle")
        self.assertEqual(report["samples"], 46)
        self.assertEqual(report["balanced_accuracy_before_vote_filter"], 1)
        self.assertEqual(report["feedback"]["different_but_credited"], 0)
        self.assertEqual(report["feedback"]["deliberately_different"], 23)
        self.assertEqual([fold["paused_s"] for fold in report["held_out_brushings"]], [0.5, 0.5])
        unseen = self.add_trial(3)
        estimate = self.tool.estimate_session(unseen, trials, windows, (0.65, 0.15))
        self.assertEqual(estimate["recorded_pause_s"], 0.5)
        self.assertEqual(estimate["experimental_estimated_s"], {"UpIncExt": 6.0, "LoIncExt": 5.5})
        self.assertEqual(estimate["withheld_active_s"], 0)
        self.assertEqual(sum(estimate["experimental_estimated_s"].values())
                         + estimate["withheld_active_s"], estimate["recorded_active_s"])

    def test_rejects_duplicate_motion_retimestamped_and_unrelated_labels(self):
        profile, trials = self.tool.read_study(self.manifest)
        windows, _ = self.tool.evaluate_study(trials, (0.65, 0.15))
        moved = self.add_trial(3, magnitude=29, stamp=1785550010)
        with self.assertRaisesRegex(ValueError, "new brushing"):
            self.tool.estimate_session(moved, trials, windows, (0.65, 0.15))
        with self.manifest.open("a", encoding="utf-8") as stream:
            stream.write("private-handle,trial3.brush,trial3.jsonl\n")
        with self.assertRaisesRegex(ValueError, "same stored motion"):
            self.tool.read_study(self.manifest)
        label_path = self.root / "trial1.jsonl"
        rows = [json.loads(line) for line in label_path.read_text(encoding="utf-8").splitlines()]
        rows[0]["frame_sha256"] = "0" * 64
        label_path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "exact Classic frame"):
            self.tool.read_study(self.manifest)
