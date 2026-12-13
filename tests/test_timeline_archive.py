from contextlib import closing, redirect_stdout
import csv
from datetime import datetime, timezone
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sqlite3
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase
from zlib import crc32

from hum_local.history_archive import ARCHIVE_SCORE_SOURCE, open_for_capture, record_frame, save_model_score
from hum_local.stored_file import decode_stored_file
from hum_local.timeline import ARCHIVE_SCORE_FIELDS, FIELDS, UNRECOGNIZED_STORED, main, report_columns, timeline
from hum_local.transport import handle_alias
from test_stored_activity import masked_record


STAMP = 1800000000
START = datetime.fromtimestamp(STAMP, timezone.utc).isoformat()


def classic(timestamp=STAMP):
    payload = struct.pack("<IBHH", timestamp, 0, 1, 500) + b"\x01" + bytes(8)
    frame = struct.pack("<BBI", 1, 2, len(payload)) + payload
    return frame + struct.pack("<I", crc32(frame))


def unrecognized_frame():
    payload = b"fictional layout"
    frame = struct.pack("<BBI", 254, 1, len(payload)) + payload
    return frame + struct.pack("<I", crc32(frame))


def write_archive(path, identifier, *frames):
    with open_for_capture(path, identifier) as database:
        for frame in frames:
            record_frame(database, frame, count=1)


def scored_fixture():
    frame = masked_record(1, 32, [0xff] * 4)
    decoded = decode_stored_file(frame)
    fixture = Path(__file__).parent / "fixtures" / "native-processed-v1.json"
    return frame, {
        "brush_model": "HE1", "frame_sha256": sha256(frame).hexdigest(),
        "timestamp_seconds": decoded.timestamp_seconds, "motor_on_ms": decoded.active_time_ms,
        "duration_ms": 15500, "coverage_percent": 8,
        "processed_data": json.loads(fixture.read_text(encoding="utf-8")),
    }


class TimelineArchive(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.archive = self.root / "Fictional brush.sqlite3"
        self.identifier = "fictional-hum"
        self.alias = handle_alias(self.identifier)

    def test_shared_handle_requires_explicit_archive_assignments(self):
        other = self.root / "replacement.sqlite3"
        for path in (self.archive, other):
            write_archive(path, self.identifier, classic())
        roster = self.root / "roster.json"
        old = {"id": "old", "handles": [{"id": self.alias}]}
        new = {"id": "new", "handles": []}

        def read():
            roster.write_text(json.dumps({"people": [old, new]}), encoding="utf-8")
            return timeline(None, roster, archives=(self.archive, other))

        self.assertIsNone(read()[0][-1])
        old["archives"] = [{"file": self.archive.name, "handle_id": self.alias}]
        self.assertEqual({r[-1] for r in read()}, {"old", None})
        new["archives"] = [{"file": other.name, "handle_id": self.alias}]
        self.assertEqual({r[-1] for r in read()}, {"old", "new"})
        new["archives"][0]["handle_id"] = "wrong"
        with self.assertRaisesRegex(ValueError, "handle_id"):
            read()
        new["archives"] = [{"file": str(self.archive), "handle_id": self.alias}]
        with self.assertRaisesRegex(ValueError, "Duplicate archive"):
            read()

    def test_utf8_output_exclusive_and_independent_of_stdout(self):
        from contextlib import redirect_stderr
        write_archive(self.archive, self.identifier, classic())
        roster = self.root / "roster.json"
        person = {"id": "東", "handles": [], "archives": [
            {"file": self.archive.name, "handle_id": self.alias}]}
        roster.write_text(json.dumps({"people": [person]}), encoding="utf-8")
        output = self.root / "family history.csv"
        args = ["--archive", str(self.archive), "--roster", str(roster), "--output", str(output)]
        with redirect_stdout(StringIO()) as stdout:
            main(args)
        self.assertEqual(stdout.getvalue(), "")
        data = output.read_bytes()
        self.assertEqual(next(csv.DictReader(StringIO(data.decode("utf-8"))))["person"], "東")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            main(args)
        self.assertEqual(output.read_bytes(), data)

    def test_archive_only_uses_private_alias_and_first_receipt_for_each_frame(self):
        write_archive(self.archive, self.identifier.upper(), classic(), classic(), classic(STAMP + 1))
        other = self.root / "Other brush.sqlite3"
        other_identifier = "other-fictional-hum"
        other_alias = handle_alias(other_identifier)
        write_archive(other, other_identifier, classic())
        roster = self.root / "roster.json"
        roster.write_text(json.dumps({"people": [{"id": "person-a", "handles": [], "archives": [
            {"file": self.archive.name, "handle_id": self.alias}]}]}),
                          encoding="utf-8")
        before = {path.name: path.read_bytes() for path in self.root.iterdir()}

        rows = timeline(None, roster, archives=(self.archive, other))

        self.assertEqual(len(rows), 3)
        by_receipt = {row[5]: row for row in rows}
        first = by_receipt[f"{self.archive} (receipt 1)"]
        self.assertEqual(first, (self.alias, START, 0.5, "stored Classic", "device status 0",
                                 f"{self.archive} (receipt 1)", "person-a"))
        third = by_receipt[f"{self.archive} (receipt 3)"]
        self.assertEqual(third[:4], (self.alias, datetime.fromtimestamp(STAMP + 1, timezone.utc).isoformat(),
                                     0.5, "stored Classic"))
        unmapped = by_receipt[f"{other} (receipt 1)"]
        self.assertEqual(unmapped[:4], (other_alias, START, 0.5, "stored Classic"))
        self.assertIn(unmapped[-1], (None, ""))
        self.assertNotIn(self.identifier, repr(rows))
        self.assertNotIn(other_identifier, repr(rows))
        self.assertEqual({path.name: path.read_bytes() for path in self.root.iterdir()}, before)

    def test_cli_combines_archive_room_and_loose_capture_without_double_counting(self):
        write_archive(self.archive, self.identifier, classic(), classic(STAMP + 1))
        other = self.root / "Other brush.sqlite3"
        other_alias = handle_alias("another-identifier")
        write_archive(other, "another-identifier", classic())
        captures = self.root / "captures"
        folder = captures / self.alias
        folder.mkdir(parents=True)
        (folder / "earlier.brush").write_bytes(classic())
        room = self.root / "room.jsonl"
        room.write_text(json.dumps({"id": 4, "profile_id": 88, "duration": 92, "timestamp": STAMP,
                                    "processed_data": None}) + "\n", encoding="utf-8")

        output = StringIO()
        with redirect_stdout(output):
            main([str(captures), "--archive", str(self.archive), "--archive", str(other),
                  "--android-room", str(room)])

        report = csv.DictReader(StringIO(output.getvalue()))
        rows = list(report)
        self.assertEqual(report.fieldnames[:len(FIELDS)], list(FIELDS))
        self.assertEqual(len(report.fieldnames), len(set(report.fieldnames)))
        self.assertTrue(all(None not in row and None not in row.values() for row in rows))
        self.assertEqual(len(rows), 4)
        stored = [row for row in rows if row["source"] == "stored Classic"]
        self.assertEqual({(row["profile"], row["file"]) for row in stored}, {
            (self.alias, "earlier.brush"),
            (self.alias, f"{self.archive} (receipt 2)"),
            (other_alias, f"{other} (receipt 1)"),
        })
        self.assertTrue(all(row["room_row_id"] == "" for row in stored))
        app = next(row for row in rows if row["source"] == "Android Room")
        self.assertEqual((app["source_line"], app["room_row_id"], app["app_duration_seconds"], app["active_seconds"]),
                         ("1", "4", "92", ""))

    def test_tampered_receipt_digest_fails_even_after_identical_frame_seen(self):
        write_archive(self.archive, self.identifier, classic(), classic())
        with closing(sqlite3.connect(self.archive)) as database, database:
            database.execute("UPDATE recording SET sha256 = ? WHERE id = 2", ("0" * 64,))
        before = self.archive.read_bytes()

        with self.assertRaisesRegex(ValueError, "SHA-256"):
            timeline(None, archives=(self.archive,))

        self.assertEqual(self.archive.read_bytes(), before)

    def test_model_score_replaces_loose_duplicate_only_for_the_same_handle(self):
        frame, score = scored_fixture()
        write_archive(self.archive, self.identifier, frame, frame)
        save_model_score(self.archive, 2, score)
        other = self.root / "Other brush.sqlite3"
        other_identifier = "other-fictional-hum"
        write_archive(other, other_identifier, frame)
        captures = self.root / "captures"
        folder = captures / self.alias
        folder.mkdir(parents=True)
        (folder / "loose.brush").write_bytes(frame)
        options = dict(archives=(self.archive, other))
        originals = {path: path.read_bytes() for path in options["archives"]}

        plain = [dict(zip(FIELDS, row, strict=True)) for row in timeline(captures, **options)]
        self.assertEqual(next(row["file"] for row in plain if row["profile"] == self.alias), "loose.brush")
        columns = report_columns(include_archive_scores=True, include_activity=True, include_surfaces=True)
        rows = timeline(captures, **options, include_archive_scores=True, include_activity=True,
                        include_surfaces=True)
        records = {row[0]: dict(zip(columns, row, strict=True)) for row in rows}
        self.assertEqual(set(records), {self.alias, handle_alias(other_identifier)})
        recorded = records[self.alias]
        self.assertEqual(recorded["file"], f"{self.archive} (receipt 1)")
        self.assertEqual((recorded["source"], recorded["active_seconds"], recorded["stored_span_seconds"]),
                         ("stored Classic", 16, 16))
        self.assertEqual(tuple(recorded[field] for field in ARCHIVE_SCORE_FIELDS),
                         (8, ARCHIVE_SCORE_SOURCE, 15500))
        self.assertEqual(next(row.effective_ms for row in recorded["surface_times"] if row.zone == "LoMolLeOcc"),
                         2500)
        other_row = records[handle_alias(other_identifier)]
        self.assertTrue(all(other_row[field] is None for field in (*ARCHIVE_SCORE_FIELDS, "surface_times")))

        output = StringIO()
        with redirect_stdout(output):
            main([str(captures), "--archive", str(self.archive), "--archive", str(other)])
        report = csv.DictReader(StringIO(output.getvalue()))
        self.assertEqual(tuple(report.fieldnames), report_columns(include_archive_scores=True))
        records = {row["profile"]: row for row in report}
        self.assertEqual(tuple(records[self.alias][field] for field in ARCHIVE_SCORE_FIELDS),
                         ("8", ARCHIVE_SCORE_SOURCE, "15500"))
        self.assertEqual(tuple(records[handle_alias(other_identifier)][field] for field in ARCHIVE_SCORE_FIELDS),
                         ("", "", ""))
        self.assertEqual({path: path.read_bytes() for path in originals}, originals)

    def test_matching_digest_still_requires_a_valid_stored_frame_crc(self):
        good = classic()
        bad = good[:-1] + bytes([good[-1] ^ 1])
        write_archive(self.archive, self.identifier, bad)

        with self.assertRaisesRegex(ValueError, "CRC32"):
            timeline(None, archives=(self.archive,))

    def test_mixed_archive_lists_valid_brushings_and_undated_raw_receipt(self):
        raw = unrecognized_frame()
        write_archive(self.archive, self.identifier, classic(), raw, classic(STAMP + 1), raw)
        before = self.archive.read_bytes()
        rows = timeline(None, archives=(self.archive,))
        self.assertEqual([row[3] for row in rows], ["stored Classic", "stored Classic", UNRECOGNIZED_STORED])
        self.assertEqual(rows[-1], (self.alias, None, None, UNRECOGNIZED_STORED,
                                    "Unsupported file family 254, version 1", f"{self.archive} (receipt 2)"))
        self.assertEqual(self.archive.read_bytes(), before)

    def test_older_loose_brush_files_share_raw_receipt_deduplication(self):
        raw = unrecognized_frame()
        write_archive(self.archive, self.identifier, classic(), raw)
        captures = self.root / "captures"
        folder = captures / self.alias
        folder.mkdir(parents=True)
        (folder / "old-export.brush").write_bytes(raw)
        room = self.root / "room.jsonl"
        room.write_text(json.dumps({"id": 4, "profile_id": 88, "duration": 92, "timestamp": STAMP,
                                    "processed_data": None}) + "\n", encoding="utf-8")
        output = StringIO()
        with redirect_stdout(output):
            main([str(captures), "--archive", str(self.archive), "--android-room", str(room)])
        rows = list(csv.DictReader(StringIO(output.getvalue())))
        self.assertEqual([row["source"] for row in rows], ["Android Room", "stored Classic", UNRECOGNIZED_STORED])
        self.assertEqual((rows[-1]["file"], rows[-1]["start_utc"], rows[-1]["active_seconds"]),
                         ("old-export.brush", "", ""))
