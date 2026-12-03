import csv
from importlib.util import find_spec
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

from hum_local.labels import annotate


@unittest.skipUnless(find_spec("sklearn") and find_spec("numpy"), "optional research dependencies")
class LocalEvaluation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        try:
            from evaluate_hum_zones import run_manifest
        finally:
            sys.path.pop(0)
        cls.run_study = staticmethod(run_manifest)

    def make_trials(self, root, subjects):
        manifest = root / "study.csv"
        intervals = root / "intervals.csv"
        intervals.write_text("start_s,end_s,actual_zone,prompted_zone\n"
                             "0,4,UpIncExt,UpIncExt\n4,8,LoIncExt,UpIncExt\n", encoding="utf-8")
        with manifest.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["subject", "model", "file"])
            for j, person in enumerate(subjects):
                session = f"visit{j}"
                raw, labeled = root / f"raw{j}.jsonl", root / f"labeled{j}.jsonl"
                with raw.open("w", encoding="utf-8") as stream:
                    def emit(**fields):
                        print(json.dumps({"profile": "blue", **fields}), file=stream)
                    emit(event="sensor_scales", hand="right",
                         factors={"accel": 0.01, "gyro": 0.1, "magnetometer": 1})
                    for tick in range(400):
                        # A missing packet splits the first area into 49 and 150 sample segments.
                        if tick == 49:
                            continue
                        axis = (200 if tick < 200 else -200) + j
                        packet = struct.pack("<H9h", tick, *([axis] * 9))
                        emit(elapsed_s=tick / 50, hex=packet.hex())
                annotate(raw, intervals, labeled, session)
                writer.writerow([person, "HE1", labeled.name])
        return manifest

    def test_end_to_end_person_and_session_folds(self):
        for personal, people in ((False, ["adult1", "adult2"]), (True, ["adult1", "adult1"])):
            with self.subTest(personal=personal), TemporaryDirectory() as folder:
                manifest = self.make_trials(Path(folder), people)
                result = self.run_study(manifest, personal)
                self.assertEqual(result["participants"], len(set(people)))
                self.assertEqual(result["sessions"], 2)
                self.assertEqual(result["windows"], 14)
                self.assertEqual(result["discarded_partial_window_samples"], 98)
                self.assertEqual(result["mean_group_balanced_accuracy"], 1)
                self.assertEqual(result["equal_guess_balanced_accuracy"], 0.5)
                self.assertEqual(result["prompt_windows"], {"followed": 6, "followed_and_credited": 6,
                                 "deliberately_different": 8, "different_but_credited": 0})

    def test_duplicate_capture_and_invalid_personal_pool_fail(self):
        with TemporaryDirectory() as folder:
            manifest = self.make_trials(Path(folder), ["one", "two"])
            with self.assertRaisesRegex(ValueError, "Personal mode"):
                self.run_study(manifest, True)
            with manifest.open("a", encoding="utf-8") as stream:
                stream.write("three,HE1,labeled0.jsonl\n")
            with self.assertRaisesRegex(ValueError, "same labeled file"):
                self.run_study(manifest)

    def test_reannotated_motion_cannot_supply_a_second_participant(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = self.make_trials(root, ["one"])
            with (root / "copy.jsonl").open("w", encoding="utf-8") as copy:
                for line in (root / "labeled0.jsonl").read_text(encoding="utf-8").splitlines():
                    row = json.loads(line)
                    row.update(session="second-visit", profile="purple")
                    if row.get("prompted_zone"):
                        row["prompted_zone"] = "LoIncExt"
                    print(json.dumps(row), file=copy)
            with manifest.open("a", encoding="utf-8") as stream:
                stream.write("two,HE1,copy.jsonl\n")
            with self.assertRaisesRegex(ValueError, "Identical motion samples"):
                self.run_study(manifest)
