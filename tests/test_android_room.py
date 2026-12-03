import json
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from hum_local.android_room import extract_brushings
from hum_local.surfaces import default_checkup, surface_times


# Current Room table from ApiRoomDatabase_Impl in the signed Android packages.
TABLE = """CREATE TABLE brushing (
    id INTEGER PRIMARY KEY AUTOINCREMENT, game TEXT NOT NULL, duration INTEGER NOT NULL,
    timestamp INTEGER NOT NULL, timestampZoneOffset TEXT NOT NULL, profile_id INTEGER NOT NULL,
    coins INTEGER NOT NULL, issync INTEGER NOT NULL, goal_duration INTEGER NOT NULL,
    processed_data TEXT, backend_id INTEGER, is_deleted_locally INTEGER NOT NULL, serial TEXT,
    mac TEXT, model TEXT, app_version TEXT, app_build TEXT, uuid TEXT NOT NULL,
    is_fake_brushing INTEGER NOT NULL, save_water TEXT
)"""
INSERT = """INSERT INTO brushing (id, game, duration, timestamp, timestampZoneOffset,
    profile_id, coins, issync, goal_duration, processed_data, is_deleted_locally, uuid,
    is_fake_brushing) VALUES (?, 'Coach', 90, 1700000000, '-08:00', ?, 0, 1, 120, ?, ?, ?, 0)"""
FIXTURE = Path(__file__).parent / "fixtures" / "native-processed-v1.json"


class AndroidRoom(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.database = self.root / "com.kolibree.sdkws.db"
        self.output = self.root / "brushings.jsonl"

    def test_preserve_profiles_missing_coverage_and_deletion_flags(self):
        raw = FIXTURE.read_text(encoding="utf-8")
        with closing(sqlite3.connect(self.database)) as db:
            db.execute(TABLE)
            db.executemany(INSERT, [(9, 2, "unrecognized data", 1, "c"),
                                    (5, 1, raw, 0, "a"), (7, 2, None, 0, "b")])
            db.commit()
        self.assertEqual(extract_brushings(self.database, self.output), 3)
        rows = [json.loads(line) for line in self.output.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["id"] for r in rows], [5, 7, 9])
        self.assertEqual([r["profile_id"] for r in rows], [1, 2, 2])
        self.assertEqual([r["processed_data"] for r in rows], [raw, None, "unrecognized data"])
        self.assertEqual(rows[2]["is_deleted_locally"], 1)
        self.assertEqual(rows[0]["timestampZoneOffset"], "-08:00")
        one = self.root / "one.json"
        self.assertEqual(extract_brushings(self.database, one, row_id=5), 1)
        record = json.loads(one.read_text(encoding="utf-8"))
        self.assertEqual(record, rows[0])
        self.assertEqual(surface_times(record), surface_times(json.loads(raw)))
        self.assertEqual(default_checkup(record), default_checkup(json.loads(raw)))
        with self.assertRaises(FileExistsError):
            extract_brushings(self.database, one, row_id=7)
        self.assertEqual(json.loads(one.read_text(encoding="utf-8")), record)

    def test_reads_committed_wal_row_without_changing_source(self):
        original = self.root / "live.db"
        with closing(sqlite3.connect(original)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA wal_autocheckpoint=0")
            db.execute(TABLE)
            db.commit()
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            db.execute(INSERT, (1, 2, None, 0, "wal"))
            db.commit()
            for suffix in ("", "-wal"):
                shutil.copyfile(str(original) + suffix, str(self.database) + suffix)
        snapshots = {s: Path(str(self.database) + s).read_bytes() for s in ("", "-wal")}
        self.assertEqual(extract_brushings(self.database, self.output), 1)
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8"))["uuid"], "wal")
        self.assertFalse(Path(str(self.database) + "-shm").exists())
        for suffix, data in snapshots.items():
            self.assertEqual(Path(str(self.database) + suffix).read_bytes(), data)

    def test_older_profileid_empty_and_wrong_schemas(self):
        with closing(sqlite3.connect(self.database)) as db:
            db.execute(TABLE.replace("profile_id", "profileid"))
            db.commit()
        with self.assertRaisesRegex(ValueError, "No brushing with"):
            extract_brushings(self.database, self.output, row_id=8)
        self.assertFalse(self.output.exists())
        self.assertEqual(extract_brushings(self.database, self.output), 0)
        self.assertEqual(self.output.read_bytes(), b"")
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("ALTER TABLE brushing RENAME TO unrelated")
            db.execute("CREATE TABLE brushing (id INTEGER)")
            db.commit()
        with self.assertRaisesRegex(ValueError, "supported Android Room schema"):
            extract_brushings(self.database, self.root / "wrong.jsonl")
        self.assertFalse((self.root / "wrong.jsonl").exists())
