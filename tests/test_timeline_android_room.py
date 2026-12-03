from contextlib import closing, redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.android_room import extract_brushings
from hum_local.timeline import ROOM_ORPHAN_SOURCE, main, timeline
from test_android_room import FIXTURE, INSERT, TABLE
from test_stored_file import fixture


class RoomTimeline(TestCase):
    def test_combines_archives_without_reconciling_source_rows(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            captures = root / "captures"
            history = captures / "teal"
            history.mkdir(parents=True)
            timestamp = "2023-11-14T22:13:20+00:00"
            coach_events = [
                dict(event="coach", kind="started", utc=timestamp, profile="teal", elapsed_seconds=0),
                dict(event="coach", kind="ended", utc=timestamp, profile="teal", elapsed_seconds=90),
            ]
            (history / "live.jsonl").write_text("".join(json.dumps(e) + "\n" for e in coach_events),
                                               encoding="utf-8")
            (history / "record.brush").write_bytes(fixture(1, 2, 1, b"\x01" + bytes(8)))

            room = root / "brushings.jsonl"
            second = captures / "room" / "brushings.jsonl"
            second.parent.mkdir()
            raw = FIXTURE.read_text(encoding="utf-8")
            partial = {key: value for key, value in json.loads(raw).items() if key == "UpMolLeExt"}
            database = root / "com.kolibree.sdkws.db"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute(TABLE)
                connection.executemany(INSERT, [(5, 1, raw, 0, "one"),
                                               (6, 1, json.dumps(partial), 0, "partial"),
                                               (7, 1, None, 1, "deleted"),
                                               (8, 1, "unrecognized", 0, "fake")])
                connection.execute("UPDATE brushing SET is_fake_brushing=1 WHERE id=8")
            extract_brushings(database, room)
            second.write_bytes(room.read_bytes())
            roster = root / "roster.json"
            roster.write_text(json.dumps({"people": [
                {"id": "person-a", "handles": [{"id": "teal"}],
                 "android_room": [{"file": room.name, "profile_id": 1}]},
                {"id": "person-b", "handles": [],
                 "android_room": [{"file": second.relative_to(root).as_posix(), "profile_id": 1}]},
            ]}), encoding="utf-8")

            output = StringIO()
            with redirect_stdout(output):
                main([str(captures), "--roster", str(roster),
                      "--android-room", str(room), "--android-room", str(second)])
            rows = list(csv.DictReader(StringIO(output.getvalue())))
            self.assertEqual(len(rows), 10)
            classic = next(r for r in rows if r["source"] == "stored Classic")
            observed = next(r for r in rows if r["source"] == "observed motor")
            self.assertEqual((classic["start_utc"], classic["active_seconds"], classic["person"]),
                             (timestamp, "0.5", "person-a"))
            self.assertEqual((observed["active_seconds"], observed["app_duration_seconds"]), ("90", ""))
            room_rows = [r for r in rows if r["source"] == "Android Room"]
            self.assertEqual({(r["file"], r["person"]) for r in room_rows},
                             {(str(room), "person-a"), (str(second), "person-b")})
            self.assertEqual({r["start_utc"] for r in room_rows}, {timestamp})
            self.assertTrue(all((r["profile"], r["active_seconds"], r["app_duration_seconds"])
                                == ("", "", "90") for r in room_rows))
            by_id = {r["room_row_id"]: r for r in room_rows if r["file"] == str(room)}
            self.assertEqual((by_id["5"]["source_line"], by_id["5"]["room_profile_id"]), ("1", "1"))
            self.assertEqual((by_id["5"]["coverage_status"], by_id["5"]["surfaces_with_times"],
                              by_id["5"]["default_checkup_percent"]), ("decoded", "16", "8"))
            self.assertEqual((by_id["6"]["coverage_status"], by_id["6"]["surfaces_with_times"],
                              by_id["6"]["default_checkup_percent"]), ("decoded", "1", ""))
            self.assertEqual((by_id["7"]["room_locally_deleted"], by_id["7"]["coverage_status"]),
                             ("1", "absent"))
            self.assertEqual((by_id["8"]["room_fake_brushing"], by_id["8"]["coverage_status"]),
                             ("1", "unsupported"))
            room_only = StringIO()
            with redirect_stdout(room_only):
                main(["--android-room", str(room)])
            self.assertEqual(list(row["room_row_id"] for row in csv.DictReader(StringIO(room_only.getvalue()))),
                             ["5", "6", "7", "8"])

    def test_reports_malformed_export_line_and_duplicate_input(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            room = root / "archive.jsonl"
            room.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"archive.jsonl:1: .*id"):
                timeline(root, android_room=[room])
            with self.assertRaisesRegex(ValueError, "supplied more than once"):
                timeline(root, android_room=[room, room.resolve()])

    def test_orphan_rows_keep_table_provenance_and_only_explicit_assignments(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            regular = root / "regular.jsonl"
            orphan = root / "orphan.jsonl"
            regular.write_text(json.dumps(dict(id=1, profile_id=88, duration=70, timestamp=1700000000,
                                               processed_data=None)) + "\n", encoding="utf-8")
            base = dict(room_table="orphan_brushing", timestamp=1700000000, duration=70, profile_id=88,
                        toothbrush_serial="synthetic source-only identifier")
            records = (dict(base, id=1, assigned_profile_id=None, processed_data=None),
                       dict(base, id=2, assigned_profile_id=88, processed_data=FIXTURE.read_text(encoding="utf-8")),
                       dict(base, id=3, assigned_profile_id=89, processed_data=None))
            orphan.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
            roster = root / "roster.json"
            roster.write_text(json.dumps({"people": [
                {"id": "Casey", "handles": [], "android_room": [{"file": regular.name, "profile_id": 88}]},
                {"id": "Blake", "handles": [], "android_room": [{"file": orphan.name, "profile_id": 88}]},
            ]}), encoding="utf-8")
            original = orphan.read_bytes()
            output = StringIO()
            with redirect_stdout(output):
                main(["--roster", str(roster), "--android-room", str(regular), "--android-room", str(orphan)])
            result = csv.DictReader(StringIO(output.getvalue()))
            rows = {(row["source"], row["room_row_id"]): row for row in result}
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows["Android Room", "1"]["person"], "Casey")
            pending = rows[ROOM_ORPHAN_SOURCE, "1"]
            self.assertEqual((pending["person"], pending["room_profile_id"], pending["source_line"]), ("", "", "1"))
            assigned = rows[ROOM_ORPHAN_SOURCE, "2"]
            self.assertEqual((assigned["person"], assigned["room_profile_id"], assigned["source_line"]),
                             ("Blake", "88", "2"))
            self.assertEqual((assigned["active_seconds"], assigned["app_duration_seconds"],
                              assigned["surfaces_with_times"], assigned["default_checkup_percent"],
                              assigned["coverage_status"], assigned["room_fake_brushing"]),
                             ("", "70", "16", "8", "decoded", ""))
            self.assertEqual(assigned["start_utc"], "2023-11-14T22:13:20+00:00")
            self.assertEqual((rows[ROOM_ORPHAN_SOURCE, "3"]["person"], rows[ROOM_ORPHAN_SOURCE, "3"]["room_profile_id"]),
                             ("", "89"))
            self.assertNotIn("synthetic source-only identifier", output.getvalue())
            self.assertEqual(orphan.read_bytes(), original)
