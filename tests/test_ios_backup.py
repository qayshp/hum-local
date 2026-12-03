from contextlib import closing
from pathlib import Path
import plistlib
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.ios_backup import DOMAIN, GROUP_DOMAIN, inspect_backup


class BackupInspection(TestCase):
    def test_limits_output_to_connect_database_candidates(self):
        with TemporaryDirectory(prefix="backup with spaces ") as directory:
            root = Path(directory)
            (root / "Manifest.plist").write_bytes(plistlib.dumps({"IsEncrypted": False}))
            realm = "a" * 40
            absent = "b" * 40
            other = "c" * 40
            group_realm = "e" * 40
            realm_path = root / realm[:2] / realm
            realm_path.parent.mkdir()
            realm_path.write_bytes(bytes(16) + b"T-DB" + bytes(4))
            (root / group_realm).write_bytes(bytes(16) + b"T-DB" + bytes(8))
            manifest = root / "Manifest.db"
            with closing(sqlite3.connect(manifest)) as db, db:
                db.execute("CREATE TABLE Files (fileID TEXT PRIMARY KEY, domain, relativePath, flags, file)")
                db.executemany("INSERT INTO Files VALUES (?, ?, ?, ?, ?)", [
                    (realm, DOMAIN, "Library/Application Support/example.realm", 1, b"ignored"),
                    (absent, DOMAIN, "Documents/missing.db", 1, None),
                    (other, "AppDomain-elsewhere", "private.realm", 1, b"other-data"),
                    ("d" * 40, DOMAIN, "Library/config.plist", 1, b"private-preferences"),
                    (group_realm, GROUP_DOMAIN, "Library/Application Support/example.realm", 1, None),
                    ("f" * 40, GROUP_DOMAIN, "Library/settings.plist", 1, b"private-group-preferences"),
                    ("9" * 40, GROUP_DOMAIN + "-other", "private.realm", 1, b"unrelated-group-data"),
                    ("8" * 40, GROUP_DOMAIN, "not-a-file.db", 2, None),
                ])
            before = manifest.read_bytes()
            result = inspect_backup(root)
            self.assertEqual(manifest.read_bytes(), before)
            self.assertEqual(result["app_file_count"], 3)
            self.assertEqual(result["app_group_domain"], GROUP_DOMAIN)
            self.assertEqual(result["app_group_file_count"], 2)
            self.assertEqual(result["database_candidates"], [
                dict(domain=DOMAIN, app_path="Documents/missing.db", bytes=None,
                     backup_payload=None, header_signature=None),
                dict(domain=DOMAIN, app_path="Library/Application Support/example.realm", bytes=24,
                     backup_payload=f"aa/{realm}", header_signature="Realm"),
                dict(domain=GROUP_DOMAIN, app_path="Library/Application Support/example.realm", bytes=28,
                     backup_payload=group_realm, header_signature="Realm"),
            ])

    def test_rejects_encrypted_backups(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Manifest.plist").write_bytes(plistlib.dumps({"IsEncrypted": True}))
            with self.assertRaisesRegex(ValueError, "unencrypted"):
                inspect_backup(root)
