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
            from evaluate_hum_zones import run_manifest, report_feedback
        finally:
            sys.path.pop(0)
        cls.run_study = staticmethod(run_manifest)
        cls.report_feedback = staticmethod(report_feedback)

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

    def test_feedback_abstentions_preserve_denominators_and_wrong_surface_credit(self):
        votes = [
            dict(subject="a", session="one", window_index=0, actual="UpIncExt",
                 predicted="UpIncExt", confidence=0.85, vote_margin=0.7),
            dict(subject="b", session="two", window_index=0, actual="LoIncExt",
                 predicted="UpIncExt", confidence=0.6, vote_margin=0.2),
            dict(subject="b", session="two", window_index=1, actual="UpIncExt",
                 predicted="UpIncExt", confidence=0.5, vote_margin=0.0),
        ]
        prompts = {("a", "one", 0): "UpIncExt", ("b", "two", 0): "UpIncExt", ("b", "two", 1): None}
        loose, strict, empty = self.report_feedback(votes, prompts, [(0, 0), (0.8, 0.15), (1, 1)])
        self.assertEqual((loose["feedback"], loose["abstentions"], loose["different_but_credited"]), (2, 1, 1))
        self.assertEqual((strict["windows"], strict["correct_feedback"], strict["abstentions"]), (3, 1, 2))
        self.assertEqual((strict["deliberately_different"], strict["different_but_credited"]), (1, 0))
        self.assertEqual(strict["per_held_out_group"][1]["feedback"], 0)
        self.assertIsNone(empty["accuracy_when_feedback_issued"])

    def test_end_to_end_feedback_includes_one_row_per_fixed_threshold(self):
        with TemporaryDirectory() as folder:
            manifest = self.make_trials(Path(folder), ["adult", "adult"])
            result = self.run_study(manifest, personal=True, feedback=True)
            rows = result["feedback_thresholds"]
            self.assertEqual(result["hand"], "right")
            self.assertEqual(len(rows), 5)
            self.assertTrue(all(row["windows"] == 14 and row["deliberately_different"] == 8 for row in rows))
            self.assertTrue(all(row["different_but_credited"] == 0 for row in rows))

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

    def test_disjoint_ranges_of_one_original_capture_cannot_supply_two_holdouts(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = self.make_trials(root, ["one"])
            source = root / "labeled0.jsonl"
            rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
            for part, start in enumerate((50, 100)):
                ticks = set(range(start, start + 50)) | set(range(start + 150, start + 200))
                with (root / f"part{part}.jsonl").open("w", encoding="utf-8") as stream:
                    print(json.dumps(dict(rows[0], capture_sha256="a" * 64, session=f"visit{part}")), file=stream)
                    for row in rows:
                        if row["event"] == "sample" and row["tick"] in ticks:
                            print(json.dumps(dict(row, session=f"visit{part}")), file=stream)
            for personal, second in ((False, "two"), (True, "one")):
                with self.subTest(personal=personal):
                    manifest.write_text(f"subject,model,file\none,HE1,part0.jsonl\n{second},HE1,part1.jsonl\n",
                                        encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "same original motion capture.*manifest row 3"):
                        self.run_study(manifest, personal, feedback=personal)

    def test_original_fingerprint_must_be_lowercase_sha256_when_present(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = self.make_trials(root, ["one", "two"])
            labeled = root / "labeled1.jsonl"
            metadata, samples = labeled.read_text(encoding="utf-8").split("\n", 1)
            for invalid in (None, 123, "", "a" * 63, "A" * 64, "g" * 64):
                with self.subTest(invalid=invalid):
                    changed = dict(json.loads(metadata), capture_sha256=invalid)
                    labeled.write_text(f"{json.dumps(changed)}\n{samples}", encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "line 1: invalid original motion capture SHA-256"):
                        self.run_study(manifest)
            changed = dict(json.loads(metadata), capture_sha256="f" * 64)
            labeled.write_text(f"{json.dumps(changed)}\n{samples}", encoding="utf-8")
            self.assertEqual(self.run_study(manifest)["sessions"], 2)
