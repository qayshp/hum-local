from contextlib import closing, redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.timeline import main, timeline
from hum_local.watch_history import WATCH_SOURCE
from test_watch_history import HEALTH_UUID, PAYLOAD, make_watch_store


class WatchTimeline(TestCase):
    def test_combines_saved_watch_dates_without_using_raw_values_as_motor_time(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            old = base / "older.sqlite"
            new = base / "newer.sqlite"
            make_watch_store(old, version=1)
            make_watch_store(new, version=3)
            with closing(sqlite3.connect(new)) as connection, connection:
                connection.execute("INSERT INTO ZKLCDBRUSHING (Z_PK, ZCREATEDBYUSERAT, ZENDDATE, ZDURATION) "
                                   "VALUES (2, 12410, 12408, 123)")
            roster = base / "roster.json"
            roster.write_text(json.dumps({"people": [{"id": "Alex", "handles": [], "watch_coredata": [
                {"file": old.name, "profile_remote_id": 8765}]}]}), encoding="utf-8")
            health = base / "external.jsonl"
            health.write_text(json.dumps({"start": "2001-01-01T03:26:00+00:00",
                                          "end": "2001-01-01T03:27:00+00:00", "duration_seconds": 60,
                                          "source_name": "Synthetic Apple Health", "source_version": "1"}) + "\n",
                              encoding="utf-8")
            before = {path: path.read_bytes() for path in (old, new)}
            output = StringIO()
            with redirect_stdout(output):
                main(["--watch-coredata", str(new), "--watch-coredata", str(old), "--roster", str(roster),
                      "--apple-health", "unmatched", str(health)])
            rows = list(csv.DictReader(StringIO(output.getvalue())))
            self.assertEqual([row["source"] for row in rows], [WATCH_SOURCE, WATCH_SOURCE, "Apple Health", WATCH_SOURCE])
            current, previous, _, reversed_dates = rows
            self.assertEqual((current["watch_row_id"], current["watch_model_version"], current["person"]),
                             ("1", "3", ""))
            self.assertEqual((previous["watch_row_id"], previous["watch_model_version"], previous["person"]),
                             ("1", "1", "Alex"))
            self.assertEqual(current["watch_created_by_user_at"], "2001-01-01T03:25:45.250000+00:00")
            self.assertEqual((current["watch_elapsed_seconds"], previous["watch_elapsed_seconds"],
                              reversed_dates["watch_elapsed_seconds"]), ("60.25", "", ""))
            for row in (current, previous):
                self.assertEqual((row["active_seconds"], row["start_utc"], row["watch_reported_duration"],
                                  row["watch_reported_timezone_offset"], row["watch_saved_payload_bytes"]),
                                 ("", "", "123", "-8", str(len(PAYLOAD))))
                self.assertEqual(row["watch_healthkit_uuid"], HEALTH_UUID)
            self.assertNotIn("json_data", output.getvalue())
            self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_duplicate_watch_database_or_profile_mapping_is_rejected(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            store = base / "watch.sqlite"
            make_watch_store(store)
            with self.assertRaisesRegex(ValueError, "supplied more than once"):
                timeline(None, watch_coredata=(store, store.resolve()))
            roster = base / "roster.json"
            mapping = {"file": store.name, "profile_remote_id": 8765}
            roster.write_text(json.dumps({"people": [
                {"id": name, "handles": [], "watch_coredata": [mapping]} for name in ("Alex", "Morgan")
            ]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate Apple Watch remote profile"):
                timeline(None, roster, watch_coredata=(store,))
