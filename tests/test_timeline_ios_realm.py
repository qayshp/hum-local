from contextlib import redirect_stdout
import csv
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.timeline import main, timeline


FIXTURE = Path(__file__).parent / "fixtures" / "native-processed-v1.json"
CREATED = "2026-11-09T08:12:04.000Z"


def write_rows(path, *rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def realm_row(row, **fields):
    return {"source": "iOS Realm", "table": "KLBrushing", "row": row, "fields": fields}


def run_timeline(*options):
    output = StringIO()
    with redirect_stdout(output):
        main([str(option) for option in options])
    reader = csv.DictReader(StringIO(output.getvalue()))
    rows = list(reader)
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise AssertionError("The CSV header repeats a column name.")
    if any(None in row or None in row.values() for row in rows):
        raise AssertionError("A CSV row has a different number of values than the header.")
    return rows


class IOSRealmTimeline(TestCase):
    def test_combines_repeatable_realm_exports_with_capture_room_and_apple_health(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            captures = root / "captures"
            teal = captures / "teal"
            teal.mkdir(parents=True)
            start = "2026-11-09T08:12:04+00:00"
            write_rows(teal / "observed.jsonl",
                       dict(event="coach", kind="started", utc=start, profile="teal", elapsed_seconds=0),
                       dict(event="coach", kind="ended", utc=start, profile="teal", elapsed_seconds=90))

            first = captures / "iphone-a" / "export.jsonl"
            first.parent.mkdir()
            second = root / "export.jsonl"
            processed = FIXTURE.read_text(encoding="utf-8")
            copied = realm_row(7, profileObjectId="profile-a", createdByUserAt=CREATED,
                               assignedDate="2026-11-09T00:00:00.000-08:00", endDate="2026-11-09T08:14:08Z",
                               timestamp=44, durationMs=124010, duration=124, kmlJson=processed,
                               checkupAverage=82.5, game="co+")
            write_rows(first, copied,
                       realm_row(9, durationMs=31000, kmlJson="unknown coverage"))
            write_rows(second, copied)

            health = root / "health.jsonl"
            write_rows(health, dict(start=CREATED, end="2026-11-09T08:14:08Z",
                                    duration_seconds=124, source_name="Colgate Connect", source_version="2.20.0"))
            room = root / "android.jsonl"
            write_rows(room, dict(id=70, profile_id=5, duration=95,
                                  timestamp=int(datetime.fromisoformat(CREATED).timestamp()),
                                  processed_data=processed))
            roster = root / "roster.json"
            roster.write_text(json.dumps({"people": [
                {"id": "person-a", "handles": [{"id": "teal"}], "ios_realm": [
                    {"file": first.relative_to(root).as_posix(), "profile_object_id": "profile-a"},
                ]},
                {"id": "person-b", "handles": [], "ios_realm": [
                    {"file": second.name, "profile_object_id": "profile-a"},
                ]},
            ]}), encoding="utf-8")

            rows = run_timeline(captures, "--roster", roster, "--ios-realm", first, "--ios-realm", second,
                                "--apple-health", "person-a", health, "--android-room", room)
            self.assertCountEqual([row["source"] for row in rows],
                                  ["observed motor", "Android Room", "Apple Health",
                                   "iOS Realm", "iOS Realm", "iOS Realm"])
            observed = next(row for row in rows if row["source"] == "observed motor")
            health_row = next(row for row in rows if row["source"] == "Apple Health")
            room_row = next(row for row in rows if row["source"] == "Android Room")
            self.assertEqual((observed["start_utc"], observed["active_seconds"], observed["person"]),
                             (start, "90", "person-a"))
            self.assertEqual((health_row["start_utc"], health_row["source_line"],
                              health_row["apple_health_elapsed_seconds"], health_row["person"]),
                             (start, "1", "124", "person-a"))
            self.assertEqual((room_row["start_utc"], room_row["source_line"], room_row["room_row_id"],
                              room_row["app_duration_seconds"], room_row["default_checkup_percent"]),
                             (start, "1", "70", "95", "8"))
            for row in (observed, health_row, room_row):
                self.assertEqual((row["ios_realm_row"], row["ios_duration_ms"], row["ios_coverage_status"]),
                                 ("", "", ""))

            realm = [row for row in rows if row["source"] == "iOS Realm"]
            for row in realm:
                self.assertEqual(
                    (row["start_utc"], row["active_seconds"], row["app_duration_seconds"],
                     row["default_checkup_percent"], row["apple_health_elapsed_seconds"]),
                    ("", "", "", "", ""),
                )
            self.assertCountEqual([(row["file"], row["ios_realm_row"], row["source_line"], row["person"])
                                   for row in realm],
                                  [(str(first), "7", "1", "person-a"), (str(second), "7", "1", "person-b"),
                                   (str(first), "9", "2", "")])
            for row in (row for row in realm if row["ios_realm_row"] == "7"):
                self.assertEqual(row["ios_activity_code"], "co+")
                self.assertEqual(
                    (row["ios_profile_object_id"], row["ios_duration_ms"], row["ios_reported_duration"],
                     row["ios_created_by_user_at"], row["ios_coverage_status"], row["ios_surfaces_with_times"]),
                    ("profile-a", "124010", "124", CREATED, "decoded", "16"),
                )
                self.assertEqual(
                    (row["ios_assigned_date"], row["ios_end_date"], row["ios_reported_timestamp"],
                     row["ios_reported_checkup_average"]),
                    ("2026-11-09T00:00:00.000-08:00", "2026-11-09T08:14:08Z", "44", "82.5"),
                )
            undated = next(row for row in realm if row["ios_realm_row"] == "9")
            self.assertEqual(undated["ios_activity_code"], "")
            self.assertIs(rows[-1], undated)
            self.assertEqual(
                (undated["ios_profile_object_id"], undated["ios_duration_ms"], undated["ios_reported_duration"],
                 undated["ios_created_by_user_at"], undated["ios_coverage_status"], undated["ios_surfaces_with_times"]),
                ("", "31000", "", "", "unsupported", ""),
            )

    def test_retains_unmapped_rows_with_identical_fields(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "export.jsonl"
            repeated = {"profileObjectId": "unmapped", "durationMs": 124010}
            write_rows(path, realm_row(7, **repeated), realm_row(8, **repeated))
            rows = run_timeline("--ios-realm", path)
            self.assertEqual([(row["ios_realm_row"], row["source_line"]) for row in rows],
                             [("7", "1"), ("8", "2")])
            for row in rows:
                self.assertNotIn("person", row)
                self.assertEqual((row["ios_profile_object_id"], row["ios_coverage_status"], row["start_utc"]),
                                 ("unmapped", "absent", ""))

    def test_reports_duplicate_profile_mappings_and_paths(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "export.jsonl"
            write_rows(path, realm_row(1, profileObjectId="profile-a"))
            roster = root / "roster.json"
            mapping = {"file": path.name, "profile_object_id": "profile-a"}
            roster.write_text(json.dumps({"people": [
                {"id": "person-a", "handles": [], "ios_realm": [mapping]},
                {"id": "person-b", "handles": [], "ios_realm": [mapping]},
            ]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"[Dd]uplicate .*profile"):
                timeline(None, roster, ios_realm=[path])
            with self.assertRaisesRegex(ValueError, "supplied more than once"):
                timeline(None, ios_realm=[path, path.resolve()])

    def test_typed_profile_ids_match_only_roster_entries_of_the_same_type(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "export.jsonl"
            object_id = "000000000000000000000042"
            uuid = "00000000-0000-4000-8000-000000000042"
            write_rows(path, realm_row(1, profileObjectId=object_id),
                       dict(realm_row(2, profileObjectId=object_id), profile_object_id_type="objectId"),
                       dict(realm_row(3, profileObjectId=uuid), profile_object_id_type="uuid"),
                       realm_row(4, profileObjectId=uuid))
            roster = root / "roster.json"
            roster.write_text(json.dumps({"people": [
                {"id": "text-owner", "handles": [], "ios_realm": [
                    {"file": path.name, "profile_object_id": object_id},
                ]},
                {"id": "typed-owner", "handles": [], "ios_realm": [
                    {"file": path.name, "profile_object_id": object_id, "profile_object_id_type": "objectId"},
                    {"file": path.name, "profile_object_id": uuid, "profile_object_id_type": "uuid"},
                ]},
            ]}), encoding="utf-8")

            rows = run_timeline("--roster", roster, "--ios-realm", path)
            self.assertEqual([(row["ios_profile_object_id"], row["ios_profile_object_id_type"], row["person"])
                              for row in rows], [(object_id, "", "text-owner"),
                                                (object_id, "objectId", "typed-owner"),
                                                (uuid, "uuid", "typed-owner"), (uuid, "", "")])

    def test_reports_invalid_export_shape_with_line_provenance(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "export.jsonl"
            valid = realm_row(1, profileObjectId="profile-a")
            for invalid in ({**valid, "table": "Other"}, {**valid, "fields": []},
                            dict(valid, profile_object_id_type="unknown"),
                            dict(realm_row(1, profileObjectId=42), profile_object_id_type="uuid")):
                with self.subTest(invalid=invalid):
                    write_rows(path, valid, invalid)
                    with self.assertRaisesRegex(ValueError, r"export.jsonl:2:"):
                        timeline(None, ios_realm=[path])
