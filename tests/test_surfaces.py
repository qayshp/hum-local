import base64
import json
from pathlib import Path
import unittest

from hum_local.surfaces import SurfacePass, default_checkup, surface_passes, surface_times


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

    def test_individual_passes_keep_raw_time_and_the_saved_order(self):
        zone = {"expected_time": 75, "passes": [
            {"pass_datetime": 17000000000, "effective_time": 21},
            {"pass_datetime": -179869184, "effective_time": 63},
            {"pass_datetime": 15, "effective_time": 5},
        ]}
        rows = surface_passes({"processed_data": json.dumps({"LoMolLeOcc": zone})})
        self.assertEqual(rows, [
            SurfacePass("LoMolLeOcc", 1, 17000000000, 2100),
            SurfacePass("LoMolLeOcc", 2, -179869184, 6300),
            SurfacePass("LoMolLeOcc", 3, 15, 500),
        ])
        with self.assertRaises(ValueError):
            surface_passes({"motor_on_primary_zone_ms": {"LoMolLeOcc": 42}, "motor_on_ms": 42})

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


class IOSRealmSurfaces(unittest.TestCase):
    def setUp(self):
        self.payload = FIXTURE.read_text(encoding="utf-8")
        self.record = json.loads(self.payload)

    def row(self, **fields):
        return {"source": "iOS Realm", "table": "KLBrushing", "row": 1, "fields": fields}

    def test_preferred_text_and_binary_fallback(self):
        alternative = json.loads(self.payload)
        alternative["LoMolLeOcc"]["passes"] = []
        binary = {"encoding": "base64", "data": base64.b64encode(self.payload.encode("utf-8")).decode("ascii")}
        preferred = self.row(kmlJson=self.payload, jsonData=json.dumps(alternative))
        fallback = self.row(kmlJson="invalid JSON", jsonData=binary)
        for extract in (surface_times, surface_passes, default_checkup):
            self.assertNotEqual(extract(self.record), extract(alternative))
            for row in (preferred, fallback, self.row(kmlJson=binary), self.row(jsonData=self.payload)):
                with self.subTest(extract=extract.__name__, fields=tuple(row["fields"])):
                    self.assertEqual(extract(row), extract(self.record))

    def test_fallback_after_unsupported_or_malformed_preferred_field(self):
        malformed = json.loads(self.payload)
        malformed["LoMolLeOcc"]["passes"] = [{"pass_datetime": 0, "effective_time": -1}]
        incomplete = json.loads(self.payload)
        del incomplete["UpIncInt"]
        for payload in (malformed, incomplete, {**self.record, "version": 2}):
            row = self.row(kmlJson=json.dumps(payload), jsonData=self.payload)
            for extract in (surface_times, surface_passes, default_checkup):
                with self.subTest(extract=extract.__name__):
                    self.assertEqual(extract(row), extract(self.record))

    def test_partial_payload_preserves_reported_zero_and_missing_surfaces(self):
        partial = dict(self.record)
        del partial["UpIncInt"]
        binary = {"encoding": "base64", "data": base64.b64encode(json.dumps(partial).encode()).decode()}
        row = self.row(kmlJson="invalid JSON", jsonData=binary)
        rows = surface_times(row)
        self.assertEqual(rows, surface_times(partial))
        self.assertEqual(sum(zone.effective_ms is not None for zone in rows), 15)
        self.assertEqual((rows[0].effective_ms, rows[1].effective_ms, rows[1].passes), (2500, 0, 0))
        self.assertEqual((rows[-1].effective_ms, rows[-1].expected_ms, rows[-1].passes), (None, None, None))
        with self.assertRaisesRegex(ValueError, "all 16 zones"):
            default_checkup(row)

    def test_partial_fields_keep_precedence_without_merging(self):
        preferred = {"version": 1, "LoMolLeOcc": self.record["LoMolLeOcc"]}
        alternative = {"version": 1, "LoMolLeOcc": {"expected_time": 50, "passes": []},
                       "UpIncInt": self.record["UpIncInt"]}
        row = self.row(kmlJson=json.dumps(preferred), jsonData=json.dumps(alternative))
        self.assertEqual(surface_times(row), surface_times(preferred))
        self.assertIsNone(surface_times(row)[-1].effective_ms)
        with self.assertRaisesRegex(ValueError, "all 16 zones"):
            default_checkup(row)

    def test_rejects_unrecognized_or_malformed_payloads(self):
        truncated = json.loads(self.payload)
        del truncated["version"]
        unknown_zone = {**self.record, "UpUnknown": {}}
        for payload in (
            self.record,
            json.dumps(truncated),
            json.dumps(unknown_zone),
            {"encoding": "base64", "data": "T0s=!!"},
            {"encoding": "base64", "data": "/w=="},
            {"encoding": "base64", "data": 42},
        ):
            for extract in (surface_times, default_checkup):
                with self.subTest(extract=extract.__name__), self.assertRaisesRegex(
                        ValueError, "version 1 surface data in iOS Realm kmlJson or jsonData"):
                    extract(self.row(kmlJson=payload))

    def test_rejects_unrecognized_row_structure(self):
        for row in (
            {**self.row(kmlJson=self.payload), "table": "Other"},
            {**self.row(), "fields": [self.payload]},
        ):
            for extract in (surface_times, default_checkup):
                with self.subTest(extract=extract.__name__), self.assertRaisesRegex(
                        ValueError, "KLBrushing row with a fields object"):
                    extract(row)
