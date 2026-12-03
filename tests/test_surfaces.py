import json
from pathlib import Path
import unittest

from hum_local.surfaces import default_checkup, surface_times


FIXTURE = Path(__file__).parent / "fixtures" / "native-processed-v1.json"


class SurfaceHistory(unittest.TestCase):
    def test_default_checkup_matches_native_reference_cases(self):
        evidence = FIXTURE.parents[2] / "evidence" / "native-coverage-default.json"
        for case in json.loads(evidence.read_text(encoding="utf-8"))["cases"]:
            with self.subTest(case=case["case"]):
                record = json.loads(FIXTURE.read_text(encoding="utf-8"))
                zones = [key for key, value in record.items() if isinstance(value, dict) and "passes" in value]
                for zone in zones:
                    record[zone]["passes"] = []
                for index, (zone, duration) in enumerate(case["passes_ds"]):
                    when = {"unix-seconds": 1700000000, "decisecond-epoch": 17000000000}.get(case["case"], index * 60)
                    record[zone]["passes"].append({"pass_datetime": when, "effective_time": duration})
                if case["case"] == "custom-expected":
                    record["LoMolLeOcc"]["expected_time"] = 100
                score = default_checkup({"processed_data": json.dumps(record)})
                expected = {zone: case["nonzero_zone_percent"].get(zone, 0) for zone in zones}
                self.assertEqual(score["zone_percent"], expected)
                self.assertEqual(score["coverage_percent"], case["mouth_percent"])
                self.assertEqual(score["zone_goal_ms"], 5000)

    def test_checkup_requires_a_complete_known_processed_format(self):
        record = json.loads(FIXTURE.read_text(encoding="utf-8"))
        for missing in ("version", "UpIncInt"):
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, "all 16 zones"):
                default_checkup({k: v for k, v in record.items() if k != missing})
        with self.assertRaises(ValueError):
            default_checkup({"motor_on_primary_zone_ms": {}, "motor_on_ms": 0})

    def test_native_writer_output_and_app_wrappers(self):
        data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        for record in (data, {"processed_data": data}, {"processed_data": json.dumps(data)}):
            rows = surface_times(record)
            self.assertEqual(len(rows), 16)
            self.assertEqual((rows[0].surface, rows[0].effective_ms, rows[0].expected_ms),
                             ("Lower left molars, chewing", 2500, 5000))
            self.assertEqual((rows[1].effective_ms, rows[1].passes), (0, 0))
            self.assertEqual((rows[-1].surface, rows[-1].effective_ms), ("Upper front teeth, inner", 3500))

    def test_passes_sum_without_filling_missing_surfaces(self):
        zone = {"expected_time": 75, "passes": [
            {"pass_datetime": 0, "effective_time": 21},
            {"pass_datetime": 300, "effective_time": 63}]}
        rows = surface_times({"LoMolLeOcc": zone})
        self.assertEqual((rows[0].effective_ms, rows[0].expected_ms, rows[0].passes), (8400, 7500, 2))
        self.assertIsNone(rows[1].effective_ms)

    def test_legacy_labeled_and_unassigned_time(self):
        rows = surface_times({"motor_on_ms": 1400, "motor_on_primary_zone_ms": {"UpIncInt": 800}})
        self.assertEqual(rows[-1].effective_ms, 800)
        self.assertIsNone(rows[-1].expected_ms)
        self.assertEqual(sum(r.effective_ms for r in rows), 800)

    def test_unknown_and_damaged_inputs(self):
        for record in ({"coverage": 82}, {"processed_data": None}, {"LoIncExt": {}},
                       {"LoIncExt": {"passes": [], "expected_time": False}},
                       {"LoIncExt": {"passes": [{"pass_datetime": 2, "effective_time": -2}],
                                     "expected_time": 50}},
                       {"LoIncExt": {}, "version": 4}, {"motor_on_primary_zone_ms": {"Fake": 42}},
                       {"motor_on_ms": 10, "motor_on_primary_zone_ms": {"UpIncInt": 20}}):
            with self.subTest(record=record), self.assertRaises(ValueError):
                surface_times(record)
