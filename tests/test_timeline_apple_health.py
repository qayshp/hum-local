from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.timeline import main, timeline


FIELDS = ("start", "end", "duration_seconds", "source_name", "source_version")
RECORD = {
    "start": "2026-11-01T01:59:00-07:00",
    "end": "2026-11-01T01:01:00-08:00",
    "duration_seconds": "120",
    "source_name": "Colgate Connect",
    "source_version": "2.20.0",
}


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def run_timeline(*options):
    output = StringIO()
    with redirect_stdout(output):
        main([str(option) for option in options])
    return list(csv.DictReader(StringIO(output.getvalue())))


class AppleHealthTimeline(TestCase):
    def test_combined_rows_keep_duration_and_metadata_provenance_separate(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            captures = root / "captures"
            teal = captures / "teal"
            teal.mkdir(parents=True)
            start = "2026-11-01T08:59:00+00:00"
            (teal / "live.jsonl").write_text("".join(json.dumps(event) + "\n" for event in [
                dict(event="coach", kind="started", utc=start, profile="teal", elapsed_seconds=0),
                dict(event="coach", kind="ended", utc=start, profile="teal", elapsed_seconds=90),
            ]), encoding="utf-8")
            room = root / "brushings.jsonl"
            room.write_text(json.dumps(dict(id=1, profile_id=7, duration=95,
                                           timestamp=1793523540, processed_data=None)) + "\n", encoding="utf-8")

            health_csv = root / "ios times.csv"
            write_csv(health_csv, (*FIELDS, "extra_column"), [(), (*RECORD.values(), "preserved in input")])
            sidecar = captures / "health-account" / "metadata.jsonl"
            sidecar.parent.mkdir()
            sidecar.write_text(json.dumps(dict(RECORD, metadata_entries=[
                {"key": "unknown", "value": "remain private in the input"},
            ])) + "\n", encoding="utf-8")
            roster = root / "roster.json"
            roster.write_text(json.dumps({"people": [{
                "id": "person-a", "handles": [{"id": "teal"}],
                "android_room": [{"file": room.name, "profile_id": 7}],
            }]}), encoding="utf-8")

            rows = run_timeline(captures, "--roster", roster, "--android-room", room,
                                "--apple-health", "person-a", health_csv,
                                "--apple-health", "teal", sidecar)
            self.assertEqual(len(rows), 4)
            self.assertEqual(len({r["start_utc"] for r in rows}), 1)
            live = next(r for r in rows if r["source"] == "observed motor")
            cached = next(r for r in rows if r["source"] == "Android Room")
            health = [r for r in rows if r["source"] == "Apple Health"]
            self.assertEqual((live["active_seconds"], live["app_duration_seconds"]), ("90", ""))
            self.assertEqual((cached["active_seconds"], cached["app_duration_seconds"]), ("", "95"))
            self.assertEqual({(r["profile"], r["file"], r["source_line"]) for r in health},
                             {("person-a", str(health_csv), "3"), ("teal", str(sidecar), "1")})
            self.assertTrue(all((r["active_seconds"], r["app_duration_seconds"], r["person"])
                                == ("", "", "person-a") for r in health))
            self.assertTrue(all(
                (r["apple_health_end_utc"], r["apple_health_elapsed_seconds"],
                 r["apple_health_source_name"], r["apple_health_source_version"])
                == ("2026-11-01T09:01:00+00:00", "120", "Colgate Connect", "2.20.0")
                for r in health
            ))

    def test_health_only_accepts_empty_source_and_preserves_distinct_export_rows(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "ios.csv"
            repeat = dict(RECORD, source_name="", source_version="")
            write_csv(path, FIELDS, [tuple(repeat.values()), tuple(repeat.values())])
            rows = run_timeline("--apple-health", "profile-a", path)
            self.assertEqual([r["source_line"] for r in rows], ["2", "3"])
            self.assertEqual([r["profile"] for r in rows], ["profile-a", "profile-a"])
            self.assertEqual(rows[0]["apple_health_source_name"], "")
            self.assertNotIn("app_duration_seconds", rows[0])
            self.assertNotIn("person", rows[0])

    def test_rejects_duplicate_paths_invalid_datetimes_and_inconsistent_duration(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "ios.csv"
            for fields, record, problem in [
                (FIELDS, dict(RECORD, duration_seconds="NaN"), "duration_seconds"),
                (FIELDS, dict(RECORD, duration_seconds="119"), "duration_seconds"),
                (FIELDS, dict(RECORD, end="2026-11-01T09:01:00"), "explicit time zones"),
                (FIELDS[:-1], RECORD, "Expected Apple Health export columns"),
            ]:
                with self.subTest(record=record, fields=fields):
                    write_csv(path, fields, [[record[field] for field in fields]])
                    with self.assertRaisesRegex(ValueError, f"ios.csv:[12]: .*{problem}"):
                        timeline(None, apple_health=[("person-a", path)])
            with self.assertRaisesRegex(ValueError, "supplied more than once"):
                timeline(None, apple_health=[("person-a", path), ("person-b", path.resolve())])
