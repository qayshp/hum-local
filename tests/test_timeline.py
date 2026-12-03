from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

from hum_local.timeline import FIELDS, main, timeline


class FamilyTimeline(unittest.TestCase):
    def test_roster_csv_keeps_independent_handles_and_skips_unseen_ones(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            roster = root / "roster.json"
            roster.write_text(json.dumps({"people": [
                {"id": "researcher", "handles": [{"id": "blue"}, {"id": "green", "color": "green"},
                                                   {"id": "unseen"}]},
                {"id": "observer", "handles": []}]}), encoding="utf-8")
            for alias in ("blue", "green"):
                folder = root / alias
                folder.mkdir()
                raw = json.dumps(dict(pending_count_before=1, pending_count_after=1, motor_on_ms=1500,
                                      timestamp_utc="2025-01-01T00:00:00+00:00"))
                for copy in ("one", "repeat"):
                    (folder / f"{copy}.legacy.json").write_text(raw, encoding="utf-8")
            def exported(args):
                output = StringIO()
                with redirect_stdout(output):
                    main([str(root), *args])
                return list(csv.reader(StringIO(output.getvalue())))
            old, mapped = exported([]), exported(["--roster", str(roster)])
            self.assertEqual(old[0], list(FIELDS))
            self.assertEqual([row[:-1] for row in mapped], old)
            self.assertEqual([(row[0], row[-1]) for row in mapped],
                             [("profile", "person"), ("blue", "researcher"), ("green", "researcher")])

    def test_roster_rejects_duplicates_and_missing_captured_handle(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            roster = root / "roster.json"
            (root / "blue").mkdir()
            (root / "blue" / "session.jsonl").write_text("", encoding="utf-8")
            for people, problem in [
                ([{"id": "a", "handles": []}, {"id": "a", "handles": []}], "Duplicate roster person"),
                ([{"id": p, "handles": [{"id": "blue"}]} for p in ("a", "b")], "Duplicate roster handle"),
                ([{"id": "a", "handles": []}], "Add this handle id"),
                ([{"id": "a", "handles": ["blue"]}], "nonempty string id"),
            ]:
                with self.subTest(problem=problem):
                    roster.write_text(json.dumps({"people": people}), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, problem):
                        timeline(root, roster)

    def test_duplicate_peek_and_independent_profiles(self):
        body = bytes.fromhex("04010b000000 01000000 00 0a00 f401 0200")
        record = body + zlib.crc32(body).to_bytes(4, "little")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("blue", "green"):
                folder = root / name
                folder.mkdir()
                (folder / "one.brush").write_bytes(record)
                (folder / "repeat.brush").write_bytes(record)
            rows = timeline(root)
        self.assertEqual([(r[0], r[2]) for r in rows], [("blue", 4.0), ("green", 4.0)])

    def test_observed_interruption_and_alias_check(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "blue"
            folder.mkdir()
            path = folder / "session.jsonl"
            first = dict(event="coach", kind="started", utc="2025-01-01T00:00:00+00:00",
                         profile="blue", elapsed_seconds=0)
            last = dict(first, kind="interrupted", elapsed_seconds=17)
            path.write_text("\n".join(map(json.dumps, [first, last])))
            self.assertEqual(timeline(root)[0][2:5], (17, "observed motor", "interrupted"))
            path.write_text(json.dumps(dict(first, profile="green")))
            with self.assertRaisesRegex(ValueError, "alias"):
                timeline(root)

    def test_legacy_record_identity_excludes_changing_queue_counts(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            record = dict(crc=123, timestamp_utc="2026-12-01T09:00:00+00:00",
                          timestamp_unix_s=1796115600, period_ms=500, sample_count=1,
                          motor_on_ms=500, samples=[dict(zone_word=16, motor_on=True)])
            for profile in ("blue", "green"):
                folder = root / profile
                folder.mkdir()
                for count in (1, 2):
                    peek = dict(record, pending_count_before=count, pending_count_after=count)
                    (folder / f"p{count}.legacy.json").write_text(
                        json.dumps(peek, sort_keys=count == 2), encoding="utf-8")
            different = dict(peek, samples=[dict(zone_word=32, motor_on=True)])
            (root / "blue" / "p3.legacy.json").write_text(json.dumps(different), encoding="utf-8")
            self.assertEqual([(r[0], r[-1]) for r in timeline(root)],
                             [("blue", "p1.legacy.json"), ("blue", "p3.legacy.json"),
                              ("green", "p1.legacy.json")])
            bad = dict(peek, pending_count_before=3)
            (root / "blue" / "p4.legacy.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Legacy count changed"):
                timeline(root)
