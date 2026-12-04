import copy
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from hum_local.iphone_feedback import audit
from hum_local.iphone_motion import read_iphone_capture


LOWER = "LoIncExt"
UPPER = "UpIncExt"
UNTRAINED = "UpMolLeExt"


def _motor(elapsed_ms, motor_on):
    return {"elapsed_ms": elapsed_ms, "kind": "motor", "raw_hex": "210101" if motor_on else "210100"}


def _motion(elapsed_ms, tick, prompt=UPPER):
    return {"elapsed_ms": elapsed_ms, "kind": "motion", "target_zone": prompt,
            "raw_hex": struct.pack("<H9h", tick % 65_536, *range(9)).hex()}


class IPhoneFeedbackTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        parent = Path(temp.name)
        self.capture = parent / "recording.json"
        self.labels = parent / "observer.csv"
        self.model = parent / "model.json"
        self.model_doc = {"format": "hum-local-iphone-zone-model", "version": 1, "brush_model": "HE1", "hand": "left",
                          "classes": [LOWER, UPPER], "min_vote_share": .6, "min_vote_margin": .2,
                          "trees": [[{"feature": 0, "threshold": 0, "left": 1, "right": 2},
                                     {"votes": [0, 1]}, {"votes": [1, 0]}]]}
        self.model.write_text(json.dumps(self.model_doc), encoding="utf-8")
        self.labels.write_text(f"start_s,end_s,actual_zone,prompted_zone\n0,20,{UPPER},{UPPER}\n", encoding="utf-8")

    def fixture(self, windows=1):
        events = [_motor(0, True)] + [_motion(20 * index, 65_530 + index) for index in range(50 * windows)]
        estimates = [{"end_event_index": 50 * (index + 1), "estimated_zone": UPPER, "votes": [.01, .99]}
                     for index in range(windows)]
        return {"format": "hum-local-motion-capture", "version": 2, "brush_model_code": 6,
                "started_at_unix_s": 1.0, "left_handed": True, "stop_confirmed": False,
                "accelerometer_scale": 1, "gyroscope_scale": 1, "magnetometer_scale": 0, "events": events,
                "surface_estimates": {"version": 1, "model_sha256": sha256(self.model.read_bytes()).hexdigest(),
                                      "classes": [LOWER, UPPER], "min_vote_share": .6, "min_vote_margin": .2,
                                      "windows": estimates}}

    def write(self, document):
        self.capture.write_text(json.dumps(document), encoding="utf-8")

    def test_audits_both_clocks_and_keeps_prompt_separate_from_observer_and_estimate(self):
        document = self.fixture(5)
        events = document["events"]
        events[2]["elapsed_ms"] = 0
        events.insert(3, _motor(0, True))
        windows = document["surface_estimates"]["windows"]
        for window in windows:
            window["end_event_index"] += 1
        windows[2].update(estimated_zone=None, votes=[.5, .5])
        windows[3].update(estimated_zone=LOWER, votes=[.9, .1])
        self.write(document)
        self.labels.write_text(
            "start_s,end_s,actual_zone,prompted_zone\n"
            f"0,1,{UPPER},{UPPER}\n1,2,{LOWER},{UPPER}\n2,3,{UNTRAINED},\n3,4,{UNTRAINED},{UPPER}\n"
            f"4,4.98,{UPPER},\n4.98,6,{UPPER},\n", encoding="utf-8")
        report = audit(self.capture, self.labels, model_path=self.model)
        self.assertEqual(report["capture_sha256"], sha256(self.capture.read_bytes()).hexdigest())
        self.assertTrue(report["model_file_verified"])
        self.assertFalse(report["capture_stop_confirmed"])
        self.assertEqual(report["hand"], "left")
        first, second, third, fourth, fifth = report["windows"]
        self.assertEqual((first["start_event_index"], first["end_event_index"]), (1, 51))
        self.assertEqual((first["start_sensor_tick"], first["end_sensor_tick"]), (65_530, 43))
        self.assertEqual((first["start_sensor_elapsed_ms"], first["end_sensor_elapsed_ms"]), (0, 980))
        self.assertEqual((first["start_arrival_ms"], first["end_arrival_ms"]), (0, 980))
        self.assertEqual((second["prompted_zone"], second["estimated_zone"], second["actual_zone"]), (UPPER, UPPER, LOWER))
        self.assertIsNone(third["estimated_zone"])
        self.assertFalse(fourth["actual_in_model"])
        self.assertIsNone(fifth["observer_interval"], "crossing a half-open boundary cannot earn an observer label")
        self.assertEqual(report["summary"], {
            "total_windows": 5, "issued_estimates": 4, "withheld_estimates": 1,
            "labeled_windows": 4, "unlabeled_windows": 1, "labeled_issued": 3, "labeled_withheld": 1,
            "correct_estimates": 1, "incorrect_estimates": 2,
            "observer_actual_in_model_windows": 2, "observer_actual_in_model_issued": 2,
            "observer_actual_in_model_correct": 1, "observer_actual_outside_model_windows": 2,
            "observer_actual_outside_model_issued": 1, "prompt_matched_windows": 1, "prompt_mismatched_windows": 3,
            "prompt_mismatched_issued": 2, "correct_prompt_credits": 1, "false_prompt_credits": 1,
        })

    def test_valid_sha_still_requires_matching_model_header(self):
        document = self.fixture()
        self.model.write_text('{}', encoding="utf-8")
        self.write(document)
        with self.assertRaisesRegex(ValueError, "SHA-256 does not match"):
            audit(self.capture, self.labels, model_path=self.model)
        for key, value, error in (('format', 'wrong', 'version 1'), ('brush_model', 'HB1', 'version 1'),
                                  ('version', True, 'version 1'), ('hand', 'right', 'disagree'),
                                  ('classes', [UPPER, LOWER], 'disagree'), ('min_vote_share', .7, 'disagree')):
            with self.subTest(key=key):
                self.model.write_text(json.dumps({**self.model_doc, key: value}), encoding="utf-8")
                self.write(self.fixture())
                with self.assertRaisesRegex(ValueError, error):
                    audit(self.capture, self.labels, model_path=self.model)

    def test_validates_window_geometry_even_if_the_phone_logged_a_plausible_result(self):
        for scenario, error in (("motor", "motion event"), ("short", "fewer than 50"), ("overlap", "non-overlapping"),
                                ("tick", "missing brush sensor tick"), ("arrival", "arrival gap"),
                                ("pause", "motor state transition"), ("prompt", "changed surface prompt")):
            with self.subTest(scenario=scenario):
                document = self.fixture(2)
                windows, events = document["surface_estimates"]["windows"], document["events"]
                if scenario == "motor":
                    windows[0]["end_event_index"] = 0
                elif scenario == "short":
                    windows[0]["end_event_index"] = 49
                elif scenario == "overlap":
                    windows[1]["end_event_index"] = 99
                elif scenario == "tick":
                    for index in range(25, 100):
                        events[index + 1] = _motion(20 * index, 65_531 + index)
                elif scenario == "arrival":
                    for event in events[26:]:
                        event["elapsed_ms"] += 231
                elif scenario == "pause":
                    events[25:25] = [_motor(470, False), _motor(470, True)]
                    for window in windows:
                        window["end_event_index"] += 2
                else:
                    events[30]["target_zone"] = LOWER
                self.write(document)
                with self.assertRaisesRegex(ValueError, error):
                    audit(self.capture, self.labels)

    def test_accepts_exact_250_ms_gap_and_requires_explicit_abstention(self):
        document = self.fixture()
        for event in document["events"][26:]:
            event["elapsed_ms"] += 230
        window = document["surface_estimates"]["windows"][0]
        window.update(votes=[.45, .55], estimated_zone=None)
        self.write(document)
        [result] = audit(self.capture, self.labels)["windows"]
        self.assertIsNone(result["estimated_zone"])
        invalid = [dict(window, estimated_zone=UPPER), dict(window, votes=[True, 0]), dict(window, votes=[.4, .4]),
                   {"votes": [.45, .55], "end_event_index": 50}]
        for case in invalid:
            with self.subTest(window=case):
                document["surface_estimates"]["windows"] = [case]
                self.write(document)
                with self.assertRaisesRegex(ValueError, "votes"):
                    audit(self.capture, self.labels)

    def test_accepts_rounding_at_the_native_leaf_normalization_limit(self):
        document = self.fixture()
        window = document["surface_estimates"]["windows"][0]
        window.update(votes=[.1, .9000000001], estimated_zone=UPPER)
        self.write(document)
        self.assertEqual(audit(self.capture, self.labels)["summary"]["labeled_issued"], 1)

    def test_plain_capture_still_readable_and_zero_windows_are_a_valid_audit(self):
        document = self.fixture(0)
        document["events"].append(_motion(1, 5))
        self.write(document)
        self.assertEqual(audit(self.capture, self.labels)["summary"]["total_windows"], 0)
        old = copy.deepcopy(document)
        old.pop("surface_estimates")
        for version in (1, 2):
            with self.subTest(version=version):
                old["version"] = version
                self.write(old)
                self.assertEqual(read_iphone_capture(self.capture).samples[0].event_index, 1)
                with self.assertRaisesRegex(ValueError, "no recorded surface estimates"):
                    audit(self.capture, self.labels)

    def test_cli_keeps_source_names_private_and_rejects_conflicting_observer_prompt(self):
        self.write(self.fixture())
        original = self.capture.read_bytes()
        command = [sys.executable, "-m", "hum_local.iphone_feedback", str(self.capture), str(self.labels)]
        result = subprocess.run(command, text=True, capture_output=True, check=True)
        report = json.loads(result.stdout)
        self.assertFalse(report["model_file_verified"])
        self.assertEqual(report["summary"]["correct_estimates"], 1)
        self.assertNotIn(self.capture.name, result.stdout)
        self.assertNotIn(self.labels.name, result.stdout)
        self.labels.write_text(f"start_s,end_s,actual_zone,prompted_zone\n0,1,{UPPER},{LOWER}\n", encoding="utf-8")
        result = subprocess.run(command, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("contradicts the recorded surface prompt", result.stderr)
        self.assertEqual(self.capture.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
