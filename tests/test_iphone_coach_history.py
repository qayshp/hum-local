from base64 import b64encode
from copy import deepcopy
from contextlib import redirect_stdout
from csv import DictReader
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zlib import crc32

from hum_local.iphone_coach_history import export_record, read_history
from hum_local.timeline import ARCHIVE_SCORE_FIELDS, main, report_columns
from test_timeline_archive import scored_fixture


PERSON = "a1000000-0000-4000-8000-000000000001"
SECOND_PERSON = "a2000000-0000-4000-8000-000000000002"
BRUSH = "b1000000-0000-4000-8000-000000000001"
SECOND_BRUSH = "b2000000-0000-4000-8000-000000000002"
OBS = "c1000000-0000-4000-8000-000000000001"
# Original synthetic test vectors shared with the iPhone stored-file reader.
CLASSIC = bytes.fromhex("01021a00000000f15365000200f40181a65a0000000000000000000000000000f5e196cf")
UNKNOWN = bytes.fromhex("0803070000006578616d706c657d1652f8")


def original(frame):
    return dict(sha256=sha256(frame).hexdigest(), frame_base64=b64encode(frame).decode("ascii"))


def fixture():
    recording = dict(brush_id=BRUSH.upper(), brush_name="Fixture brush", saved_at_unix_s=1750000002.75,
                     pending_count=1, **original(CLASSIC))
    observation = dict(id=OBS.upper(), brush_id=BRUSH, brush_name="Fixture brush",
                       observed_start_unix_s=1750000000.125, motor_seconds=2.5, person_id=SECOND_PERSON.upper())
    return {
        "format": "hum-local-iphone-history", "version": 1,
        "people": [{"id": PERSON.upper(), "name": "Sam"}, {"id": SECOND_PERSON, "name": "Sam"}],
        "brush_assignments": [{"brush_id": BRUSH.upper(), "person_id": PERSON}],
        "observations": [observation],
        "recordings": [recording, dict(recording, person_id=PERSON.upper(), **original(UNKNOWN))],
        "warnings": ["One unreadable recording was omitted."],
    }


def scored_backup():
    frame, report = scored_fixture()
    report["engine"] = "Colgate Connect Android 2.27.0 ARM64"
    document = fixture()
    document["recordings"][0].update(original(frame), checkup=score_envelope(report))
    return document, report


def score_envelope(report):
    return {"report": b64encode(json.dumps(report).encode("utf-8")).decode("ascii")}


class IPhoneCoachHistoryTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.path = self.root / "fictional-coach-export.json"
        self.output = self.root / "recovered.brush"

    def write(self, document):
        self.path.write_text(json.dumps(document), encoding="utf-8")
        return self.path

    def test_fractional_dates_opaque_frame_and_explicit_membership_only(self):
        document = fixture()
        document["recordings"].append(dict(document["recordings"][0], brush_id=SECOND_BRUSH))
        saved = read_history(self.write(document))
        self.assertEqual(saved.source_path, self.path.resolve())
        self.assertEqual(saved.people, {PERSON: "Sam", SECOND_PERSON: "Sam"})
        self.assertEqual(saved.brush_assignments, {BRUSH: PERSON})
        self.assertEqual(saved.warnings, ("One unreadable recording was omitted.",))
        observation, = saved.observations
        self.assertEqual((observation.id, observation.brush_id, observation.person_id), (OBS, BRUSH, SECOND_PERSON))
        self.assertEqual((observation.observed_start_unix_s, observation.motor_seconds), (1750000000.125, 2.5))
        known, unfamiliar, another_brush = saved.recordings
        self.assertEqual((known.frame, known.person_id, known.saved_at_unix_s), (CLASSIC, None, 1750000002.75))
        self.assertEqual((unfamiliar.frame, unfamiliar.person_id, unfamiliar.pending_count), (UNKNOWN, PERSON, 1))
        self.assertNotEqual(another_brush.receipt_id, known.receipt_id)
        self.assertEqual(another_brush.frame, known.frame)

    def test_exclusive_single_recovery_and_missing_id(self):
        self.write(fixture())
        receipt = BRUSH + "-" + sha256(UNKNOWN).hexdigest()
        metadata = export_record(self.path, receipt.upper(), self.output)
        self.assertEqual(metadata, dict(path=str(self.output), bytes=len(UNKNOWN), sha256=sha256(UNKNOWN).hexdigest()))
        self.assertEqual(self.output.read_bytes(), UNKNOWN)
        self.output.write_bytes(b"keep me")
        with self.assertRaises(FileExistsError):
            export_record(self.path, receipt, self.output)
        self.assertEqual(self.output.read_bytes(), b"keep me")
        with self.assertRaisesRegex(ValueError, "No saved iPhone recording"):
            export_record(self.path, "unavailable", self.root / "other")
        self.assertFalse((self.root / "other").exists())
        self.assertFalse(list(self.root.glob("*.partial")))

    def test_all_frames_verified_before_any_extraction(self):
        wrong_length = UNKNOWN[:2] + bytes([22, 0, 0, 0]) + UNKNOWN[6:-4]
        wrong_length += crc32(wrong_length).to_bytes(4, "little")
        for changes, message in [
            (dict(sha256="e" * 64), "SHA-256"),
            (original(UNKNOWN[:-1] + b"\x00"), "CRC32"),
            (original(wrong_length), "length"),
            (dict(frame_base64="*not-base64*"), "Base64"),
            (original(bytes(10251)), "too large|length"),
        ]:
            with self.subTest(message=message):
                document = fixture()
                document["recordings"][1].update(changes)
                self.write(document)
                with self.assertRaisesRegex(ValueError, "recordings entry 2.*(" + message + ")"):
                    export_record(self.path, BRUSH + "-" + sha256(CLASSIC).hexdigest(), self.output)
                self.assertFalse(self.output.exists())

    def test_saved_score_is_optional_and_csv_columns_are_explicit(self):
        document, report = scored_backup()
        document["warnings"] = []
        backup = self.write(document)
        scored, unscored = read_history(backup).recordings
        self.assertEqual(scored.checkup, report)
        self.assertIsNone(unscored.checkup)
        self.assertIsNone(scored.brush_model_code)
        export_record(backup, scored.receipt_id, self.output)
        self.assertEqual(self.output.read_bytes(), scored.frame)

        for include_scores in (False, True):
            output = StringIO()
            with redirect_stdout(output):
                main(["--iphone-coach", str(backup), *(["--archive-scores"] if include_scores else [])])
            csv = DictReader(StringIO(output.getvalue()))
            self.assertEqual(tuple(csv.fieldnames), report_columns(iphone_coach=True,
                                                                  include_archive_scores=include_scores))
            rows = {row["coach_record_id"]: row for row in csv}
            self.assertEqual(rows[scored.receipt_id]["active_seconds"], "16.0")
            if include_scores:
                row = rows[scored.receipt_id]
                self.assertEqual((row["archive_default_checkup_percent"], row["archive_model_duration_ms"]),
                                 ("8", "15500"))
                self.assertTrue(all(rows[unscored.receipt_id][key] == "" for key in ARCHIVE_SCORE_FIELDS))

    def test_brush_model_codes_round_trip_without_changing_receipt_identity(self):
        document, report = scored_backup()
        document["warnings"] = []
        baseline = read_history(self.write(document))
        document["recordings"][0]["brush_model_code"] = 6
        for code in (None, 0, 7, 255):
            with self.subTest(code=code):
                document["recordings"][1]["brush_model_code"] = code
                backup = self.write(document)
                scored, original = read_history(backup).recordings
                self.assertEqual((scored.brush_model_code, original.brush_model_code), (6, code))
                self.assertEqual(scored.checkup, report)
                self.assertIsNone(original.checkup)
                self.assertEqual((original.receipt_id, original.frame, original.person_id),
                                 (baseline.recordings[1].receipt_id, UNKNOWN, PERSON))
                output = StringIO()
                with redirect_stdout(output):
                    main(["--iphone-coach", str(backup)])
                rows = {row["coach_record_id"]: row for row in DictReader(StringIO(output.getvalue()))}
                self.assertEqual(rows[scored.receipt_id]["coach_brush_model_code"], "6")
                self.assertEqual(rows[original.receipt_id]["coach_brush_model_code"], "" if code is None else str(code))

    def test_explicit_non_he1_model_rejects_he1_checkup(self):
        document, _ = scored_backup()
        for code in (0, 7, 255):
            with self.subTest(code=code):
                document["recordings"][0]["brush_model_code"] = code
                with self.assertRaisesRegex(ValueError, r"recordings entry 1.brush_model_code.*HE1"):
                    read_history(self.write(document))

    def test_rejects_unverifiable_score_envelopes(self):
        document, report = scored_backup()
        altered = deepcopy(report)
        altered["processed_data"].pop("LoMolLeOcc")
        for envelope, reason in (
            ({"report": "**"}, "base64"),
            (score_envelope(dict(report, engine="Unverified model")), r"2\.27\.0 ARM64"),
            (score_envelope(dict(report, brush_model="HB1")), "HE1"),
            (score_envelope(dict(report, frame_sha256="0" * 64)), "SHA-256"),
            (score_envelope(dict(report, timestamp_seconds=report["timestamp_seconds"] + 1)), "timestamp_seconds"),
            (score_envelope(dict(report, motor_on_ms=15500)), "motor_on_ms"),
            (score_envelope(dict(report, coverage_percent=11)), "coverage_percent"),
            (score_envelope(altered), "16 zones"),
        ):
            with self.subTest(reason=reason):
                document["recordings"][0]["checkup"] = envelope
                with self.assertRaisesRegex(ValueError, rf"recordings entry 1\.checkup\.report.*{reason}"):
                    read_history(self.write(document))

    def test_typed_bounds_and_unresolved_references(self):
        for table, key, value in [
            ("people", "name", "  "), ("people", "id", BRUSH.replace("-", "")),
            ("brush_assignments", "person_id", None), ("recordings", "person_id", OBS),
            ("observations", "person_id", "Sam"), ("observations", "motor_seconds", -0.01),
            ("observations", "motor_seconds", True), ("observations", "motor_seconds", "2.5"),
            ("observations", "motor_seconds", float("inf")), ("observations", "observed_start_unix_s", 1e150),
            ("recordings", "saved_at_unix_s", False), ("recordings", "brush_name", None),
            ("recordings", "pending_count", 0), ("recordings", "pending_count", 32768),
            ("recordings", "pending_count", 1.0), ("recordings", "pending_count", True),
            ("recordings", "brush_model_code", -1), ("recordings", "brush_model_code", 256),
            ("recordings", "brush_model_code", 6.0), ("recordings", "brush_model_code", "6"),
            ("recordings", "brush_model_code", True),
        ]:
            with self.subTest(table=table, key=key, value=value):
                document = fixture()
                document[table][0][key] = value
                with self.assertRaisesRegex(ValueError, self.path.name):
                    read_history(self.write(document))
        for table in ("people", "brush_assignments", "observations", "recordings"):
            with self.subTest(table=table):
                document = fixture()
                duplicate = deepcopy(document[table][0])
                field = "id" if "id" in duplicate else "brush_id"
                duplicate[field] = duplicate[field].swapcase()
                document[table].append(duplicate)
                with self.assertRaisesRegex(ValueError, "duplicates"):
                    read_history(self.write(document))

    def test_document_shape_size_and_source_errors(self):
        for document in (None, {}, dict(fixture(), version=True), dict(fixture(), version=2),
                         dict(fixture(), format="something else"), dict(fixture(), recordings={}),
                         dict(fixture(), warnings=[42]), dict(fixture(), observations=[None]),
                         {key: value for key, value in fixture().items() if key != "warnings"}):
            with self.subTest(document=type(document)):
                with self.assertRaisesRegex(ValueError, self.path.name):
                    read_history(self.write(document))
        self.path.write_text('{"version":1,"version":1}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
            read_history(self.path)
        with patch("hum_local.iphone_coach_history.MAX_EXPORT_BYTES", 8):
            with self.assertRaisesRegex(ValueError, "input limit"):
                read_history(self.path)
        with self.assertRaisesRegex(ValueError, "regular"):
            read_history(self.root)
