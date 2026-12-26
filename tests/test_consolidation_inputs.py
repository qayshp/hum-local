import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from hum_local import ios_history_report
from hum_local.consolidation_inputs import frame_omission, parse_input
from test_ios_history_report import realm_row, write_rows
from test_iphone_coach_history import CLASSIC, UNKNOWN, OBS, original, score_envelope, scored_backup
from test_stored_file import fixture


def encoded(document):
    return json.dumps(document).encode("utf-8")


def report(**changes):
    record = dict(realm_row=21, source_line=1, coverage_status="decoded",
                  surfaces=[dict(zone="LoIncExt", effective_ms=0, pass_count=0)])
    record.update(changes)
    return dict(format="hum-local-colgate-recovered-history", version=1,
                source_file="synthetic.jsonl", source_sha256="a" * 64, records=[record])


class ConsolidationInputTests(TestCase):
    def test_preserves_case_warnings_scores_and_null_versus_absent_person(self):
        document, _ = scored_backup()
        first, second = document["recordings"]
        first["sha256"] = first["sha256"].upper()
        second["person_id"] = None
        self.assertEqual(parse_input(b"\xef\xbb\xbf" + encoded(document), "coach"), document)
        # Android exports recording rows with model 6, a name-based UUID and no family.
        first.update(brush_id="32000000-0000-3000-a000-000000000001", brush_model_code=6)
        document.update(people=[], brush_assignments=[], observations=[], recordings=[first])
        self.assertEqual(parse_input(encoded(document), "coach"), document)

    def test_coach_requires_verified_references_scores_and_recognized_fields(self):
        document, score = scored_backup()
        for changes in (
            dict(person_id=OBS), dict(brush_id="invalid"), dict(sha256="a" * 64),
            dict(checkup=score_envelope(dict(score, frame_sha256="b" * 64))),
            dict(checkup=score_envelope(dict(score, coverage_percent=99))),
            dict(checkup=score_envelope(dict(score, duration_ms=2**63))),
            dict(checkup=dict(document["recordings"][0]["checkup"], unknown=True)),
            dict(brush_model_code=7), dict(unrecognized_field=1),
        ):
            with self.subTest(keys=list(changes)), self.assertRaises(ValueError):
                row = dict(document["recordings"][0], **changes)
                parse_input(encoded(dict(document, recordings=[row])), "coach")

    def test_mobile_compatibility_for_base64_and_model_ticks(self):
        document, score = scored_backup()
        # Alter unused padding bits. Python's Base64 decoder still gives the exact same frame.
        row = document["recordings"][1]
        row["frame_base64"] = row["frame_base64"][:-2] + "h="
        with self.assertRaisesRegex(ValueError, "Base64"):
            parse_input(encoded(document), "coach")
        row.update(original(UNKNOWN))
        score["processed_data"]["LoMolLeOcc"]["expected_time"] = 2**63 // 100 + 1
        document["recordings"][0]["checkup"] = score_envelope(score)
        with self.assertRaisesRegex(ValueError, "surface time"):
            parse_input(encoded(document), "coach")

    def test_opaque_or_unsuccessful_frames_keep_a_reason_and_require_valid_bytes(self):
        self.assertIsNone(frame_omission(CLASSIC))
        for frame, reason in ((UNKNOWN, "Unsupported file family"),
                              (fixture(1, 2, 0, b"", period=250), "sample period"),
                              (fixture(1, 2, 0, b"", status=1), "status 1")):
            self.assertEqual(parse_input(frame, "frame"), {})
            self.assertIn(reason, frame_omission(frame))
        for bad in (UNKNOWN[:-1], UNKNOWN[:-1] + b"\x00", fixture(1, 2, 1, b"")):
            with self.assertRaises(ValueError):
                parse_input(bad, "frame")
            document, _ = scored_backup()
            document["recordings"][1].update(original(bad))
            with self.assertRaises(ValueError):
                parse_input(encoded(document), "coach")

    def test_actual_report_preserves_typed_links_original_scalars_and_partial_measurements(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "brushings.jsonl"
            output = Path(folder) / "report.json"
            payload = dict(version=1, LoIncExt=dict(expected_time=50, passes=[]))
            write_rows(source, realm_row(3, profileObjectId=42, durationMs=0, kmlJson=json.dumps(payload),
                                         duration="unit unknown", assignedDate="original date"),
                       realm_row(4, profileObjectId="42", jsonData="unknown"),
                       realm_row(5, profile_type="objectId", profileObjectId="0" * 24))
            ios_history_report.write_history_report(source, output)
            raw = output.read_bytes()
        self.assertEqual(parse_input(raw, "recovered"), json.loads(raw))
        doc = report(profile=dict(type="integer", value="9007199254740993"), duration_ms=None)
        self.assertEqual(parse_input(encoded(doc), "recovered"), doc)

    def test_bad_report_provenance_and_duplicate_rows(self):
        doc = report()
        first = doc["records"][0]
        for changes in (dict(source_file="../file"), dict(source_file="file\n"),
                        dict(source_sha256="A" * 64), dict(version=True), dict(unknown=0),
                        dict(records=[]), dict(records=[first, dict(first, source_line=2)]),
                        dict(records=[first, dict(first, realm_row=22)])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse_input(encoded(dict(doc, **changes)), "recovered")

    def test_malformed_recovered_links_dates_and_measurements(self):
        zone = {"zone": "LoIncExt"}
        for changes in (
            dict(realm_row=0), dict(source_line=True), dict(source_line=2**63), dict(reported_duration=42),
            dict(activity_code=1), dict(activity_code=True), dict(activity_code="bad\ncode"),
            dict(activity_code=""), dict(activity_code="x" * 41),
            dict(created_by_user_at=False), dict(person=" "), dict(profile={"type": "string", "value": 42}),
            dict(profile={"type": "integer", "value": "1.0"}), dict(profile={"type": "uuid", "value": "bad"}),
            dict(profile={"type": "objectId", "value": "123"}), dict(profile={"type": "other", "value": "42"}),
            dict(duration_ms=True), dict(duration_ms=10**400), dict(duration_ms=-1), dict(coverage_status="absent"),
            dict(surfaces=[zone, zone]), dict(surfaces=[{"zone": "unknown"}]),
            dict(surfaces=[dict(zone, effective_ms=-1)]), dict(surfaces=[dict(zone, expected_ms="0")]),
            dict(surfaces=[dict(zone, pass_count=0.0)]), dict(surfaces=[dict(zone, unknown=0)]),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse_input(encoded(report(**changes)), "recovered")

    def test_wrong_format_duplicate_keys_limits_and_invalid_json(self):
        raw = encoded(report())
        for kind in ("other", "coach", "frame"):
            with self.assertRaises(ValueError):
                parse_input(raw, kind)
        for bad in (bytearray(raw), b"\xff", b"[" * 2000,
                    raw.replace(b'"realm_row":', b'"realm_row":0,"realm_row":'),
                    raw.replace(b'"effective_ms": 0', b'"effective_ms": 1e500')):
            with self.assertRaises(ValueError):
                parse_input(bad, "recovered")
        with patch.object(ios_history_report, "MAX_REPORT_BYTES", len(raw) - 1), self.assertRaises(ValueError):
            parse_input(raw, "recovered")
