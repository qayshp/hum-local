import base64
from contextlib import closing
import json
from pathlib import Path
import plistlib
import shutil
import sqlite3
import tempfile
import unittest
from uuid import UUID

from hum_local.watch_history import WATCH_SOURCE, extract_brushings, read_brushings


# Current KLCDBrushing entity hashes in the signed Watch VersionInfo.plist files.
HASHES = {
    1: "a60b28a51343f4a8b38036af9c4e641504822f02d2df2409ccefd8a06ae3bbf1",
    2: "c4e48221994b65b33210f115b67415197234a987692404e049c4c8ffb3963c32",
    3: "9f0ee7f511d6d0e55172d4830707ed527f883032f1a944bb754b86c81beec749",
}
HEALTH_UUID = "11223344-5566-7788-99aa-bbccddeeff00"
PAYLOAD = b"\x00\xffwatch"


def make_watch_store(path: Path, version: int = 3):
    """Create a synthetic saved snapshot with one assigned brushing, local row 1."""
    dates = ["ZDATE"] if version < 3 else ["ZCREATEDBYUSERAT", "ZENDDATE"]
    date_columns = ", ".join(name + " TIMESTAMP" for name in dates)
    handles = ", ZTOOTHBRUSHMACADDRESS VARCHAR, ZTOOTHBRUSHMODEL VARCHAR, ZTOOTHBRUSHSERIAL VARCHAR"
    metadata = {"NSStoreModelVersionHashes": {"KLCDBrushing": bytes.fromhex(HASHES[version])}}
    with closing(sqlite3.connect(path)) as db:
        db.executescript(f"""
            CREATE TABLE Z_METADATA (Z_VERSION INTEGER PRIMARY KEY, Z_UUID VARCHAR, Z_PLIST BLOB);
            CREATE TABLE ZKLCDASSIGNABLEDATE (Z_PK INTEGER PRIMARY KEY, ZYEAR INTEGER,
                                              ZMONTH INTEGER, ZDAY INTEGER);
            CREATE TABLE ZKLCDPROFILE (Z_PK INTEGER PRIMARY KEY, ZREMOTEOBJECTID INTEGER);
            CREATE TABLE ZKLCDBRUSHING (Z_PK INTEGER PRIMARY KEY, Z_ENT INTEGER, Z_OPT INTEGER,
                ZACCOUNTREMOTEOBJECTID INTEGER, ZDURATION INTEGER, ZGOALDURATION INTEGER,
                ZISFAKE INTEGER, ZISREMOTEBRUSHING INTEGER, ZPROFILEREMOTEOBJECTID INTEGER,
                ZRAWMARKEDFORDELETION INTEGER, ZRAWUPLOADSTATUS INTEGER, ZREMOTEOBJECTID INTEGER,
                ZTIMEZONEOFFSET INTEGER, ZASSIGNEDDATE INTEGER, ZPROFILE INTEGER, {date_columns},
                ZGAME VARCHAR, ZKEY VARCHAR, ZHEALTHKITUUID BLOB, ZJSONDATA BLOB
                {handles if version >= 2 else ""});
            INSERT INTO ZKLCDASSIGNABLEDATE VALUES (3, 2026, 12, 3);
            INSERT INTO ZKLCDPROFILE VALUES (7, 8765);
        """)
        db.execute("INSERT INTO Z_METADATA VALUES (1, NULL, ?)", (plistlib.dumps(metadata, fmt=plistlib.FMT_BINARY),))
        db.execute(f"""INSERT INTO ZKLCDBRUSHING
            (Z_PK, ZASSIGNEDDATE, ZPROFILE, ZPROFILEREMOTEOBJECTID, ZACCOUNTREMOTEOBJECTID,
             ZHEALTHKITUUID, ZDURATION, ZGOALDURATION, ZTIMEZONEOFFSET, ZJSONDATA, {dates[0]})
            VALUES (1, 3, 7, 8765, 12, ?, 123, 120, -8, ?, ?)""",
                   (UUID(HEALTH_UUID).bytes, PAYLOAD, 12345.25))
        if version == 3:
            db.execute("UPDATE ZKLCDBRUSHING SET ZENDDATE = 12405.5")
        db.commit()


class WatchHistory(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_numbered_models_keep_original_values(self):
        for version in HASHES:
            with self.subTest(version=version):
                db = self.root / f"watch{version}.sqlite"
                make_watch_store(db, version)
                row, = read_brushings(db)
                instant = "2001-01-01T03:25:45.250000+00:00"
                self.assertEqual(row, {
                    "source": WATCH_SOURCE, "model_version": version, "row_id": 1,
                    "date": instant if version < 3 else None,
                    "created_by_user_at": instant if version == 3 else None,
                    "end_date": "2001-01-01T03:26:45.500000+00:00" if version == 3 else None,
                    "assigned_date": "2026-12-03", "profile_local_id": 7,
                    "profile_remote_id": 8765, "account_remote_id": 12, "healthkit_uuid": HEALTH_UUID,
                    "reported_duration": 123, "reported_goal_duration": 120, "reported_timezone_offset": -8,
                    "saved_payload_bytes": len(PAYLOAD),
                    "json_data": {"encoding": "base64", "data": base64.b64encode(PAYLOAD).decode("ascii")},
                })

    def test_null_fields_differ_from_empty_blob_and_zero(self):
        db = self.root / "watch.sqlite"
        make_watch_store(db)
        with closing(sqlite3.connect(db)) as conn:
            conn.execute("INSERT INTO ZKLCDBRUSHING (Z_PK) VALUES (3)")
            conn.execute("INSERT INTO ZKLCDBRUSHING (Z_PK, ZJSONDATA, ZDURATION) VALUES (2, X'', 0)")
            conn.commit()
        output = self.root / "watch.jsonl"
        self.assertEqual(extract_brushings(db, output), 3)
        first, empty, missing = [json.loads(line) for line in output.read_text().splitlines()]
        self.assertEqual(base64.b64decode(first["json_data"]["data"], validate=True), PAYLOAD)
        self.assertEqual((empty["row_id"], empty["json_data"], empty["saved_payload_bytes"],
                          empty["reported_duration"]), (2, {"encoding": "base64", "data": ""}, 0, 0))
        self.assertEqual(missing["row_id"], 3)
        for field, value in missing.items():
            if field not in ("source", "model_version", "row_id"):
                self.assertIsNone(value, field)
        original = output.read_bytes()
        with self.assertRaises(FileExistsError):
            extract_brushings(db, output)
        self.assertEqual(output.read_bytes(), original)

    def test_committed_wal_is_visible_and_inputs_unchanged(self):
        original = self.root / "original.sqlite"
        saved = self.root / "copy.sqlite"
        make_watch_store(original)
        with closing(sqlite3.connect(original)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA wal_autocheckpoint=0")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.execute("INSERT INTO ZKLCDBRUSHING (Z_PK, ZJSONDATA) VALUES (2, X'FF')")
            conn.commit()
            for suffix in ("", "-wal"):
                shutil.copyfile(str(original) + suffix, str(saved) + suffix)
        bare = self.root / "without-wal.sqlite"
        shutil.copyfile(saved, bare)
        self.assertEqual(len(list(read_brushings(bare))), 1)
        before = {suffix: Path(str(saved) + suffix).read_bytes() for suffix in ("", "-wal")}
        self.assertEqual([r["row_id"] for r in read_brushings(saved)], [1, 2])
        for suffix, original_bytes in before.items():
            self.assertEqual(Path(str(saved) + suffix).read_bytes(), original_bytes)
        self.assertFalse(Path(str(saved) + "-shm").exists())

    def test_unknown_metadata_missing_columns_and_nonordinary_table(self):
        for issue, change, message in (
            ("badplist", "UPDATE Z_METADATA SET Z_PLIST = X'00'", "version hash"),
            ("badmodel", "UPDATE Z_METADATA SET Z_PLIST = ?", "Unrecognized"),
            ("nocolumn", "ALTER TABLE ZKLCDBRUSHING RENAME COLUMN ZJSONDATA TO OTHER", "ZJSONDATA"),
            ("view", "DROP TABLE ZKLCDASSIGNABLEDATE; CREATE VIEW ZKLCDASSIGNABLEDATE AS SELECT 1", "ordinary"),
        ):
            with self.subTest(issue=issue):
                db = self.root / (issue + ".sqlite")
                make_watch_store(db)
                with closing(sqlite3.connect(db)) as conn:
                    if issue == "badmodel":
                        metadata = {"NSStoreModelVersionHashes": {"KLCDBrushing": bytes(32)}}
                        conn.execute(change, (plistlib.dumps(metadata, fmt=plistlib.FMT_BINARY),))
                    else:
                        conn.executescript(change)
                    conn.commit()
                with self.assertRaisesRegex(ValueError, message):
                    list(read_brushings(db))

    def test_hot_journal_suppresses_uncommitted_changes_on_the_private_copy(self):
        original = self.root / "original.sqlite"
        saved = self.root / "snapshot.sqlite"
        make_watch_store(original)
        with closing(sqlite3.connect(original)) as conn:
            conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("PRAGMA cache_size=3")
            conn.execute("CREATE TABLE padding (payload BLOB)")
            conn.executemany("INSERT INTO padding VALUES (zeroblob(12000))", [()] * 16)
            conn.commit()
            # With only three pages cached the uncommitted duration reaches the main file.
            conn.execute("UPDATE ZKLCDBRUSHING SET ZDURATION = 999")
            conn.execute("UPDATE padding SET payload = randomblob(12000)")
            for suffix in ("", "-journal"):
                shutil.copyfile(str(original) + suffix, str(saved) + suffix)
            conn.rollback()
        bare = self.root / "without-journal.sqlite"
        shutil.copyfile(saved, bare)
        self.assertEqual(list(read_brushings(bare))[0]["reported_duration"], 999)
        before = {suffix: Path(str(saved) + suffix).read_bytes() for suffix in ("", "-journal")}
        self.assertEqual(list(read_brushings(saved))[0]["reported_duration"], 123)
        for suffix, original_bytes in before.items():
            self.assertEqual(Path(str(saved) + suffix).read_bytes(), original_bytes)

    def test_failed_row_removes_partial_output(self):
        db = self.root / "watch.sqlite"
        make_watch_store(db)
        with closing(sqlite3.connect(db)) as conn:
            conn.execute("INSERT INTO ZKLCDBRUSHING (Z_PK, ZHEALTHKITUUID) VALUES (2, X'01')")
            conn.commit()
        output = self.root / "broken.jsonl"
        with self.assertRaisesRegex(ValueError, "Watch brushing 2"):
            extract_brushings(db, output)
        self.assertFalse(output.exists())
        with self.assertRaisesRegex(ValueError, "separate"):
            extract_brushings(db, Path(str(db) + "-wal"))
        self.assertFalse(Path(str(db) + "-wal").exists())
