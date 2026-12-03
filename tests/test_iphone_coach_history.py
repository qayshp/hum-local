from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zlib import crc32

from hum_local.iphone_coach_history import export_record, read_history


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
