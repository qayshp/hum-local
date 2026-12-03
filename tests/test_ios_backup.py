from contextlib import closing, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import plistlib
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from hum_local.ios_backup import DOMAIN, GROUP_DOMAIN, copy_realm, inspect_backup, main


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


class RealmCopy(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="backup copy ")))
        self.backup = self.root / "Original iPhone backup"
        self.backup.mkdir()
        self.out = self.root / "Saved brushing.realm"
        self.app_path = "Library/Application Support/Brushes.realm"
        self.realm = b"\x00" * 16 + b"T-DB" + b"\x00" * 4 + b"synthetic data"
        (self.backup / "Manifest.plist").write_bytes(plistlib.dumps({"IsEncrypted": False}))
        self.manifest = self.backup / "Manifest.db"
        with closing(sqlite3.connect(self.manifest)) as db, db:
            db.execute("CREATE TABLE Files (fileID TEXT PRIMARY KEY, domain, relativePath, flags, file)")
        self.add_payload("a", GROUP_DOMAIN, self.app_path, self.realm)
        self.add_payload("b", DOMAIN, self.app_path, self.realm + b" other domain")
        self.add_payload("c", GROUP_DOMAIN, self.app_path + ".lock", b"sidecar")
        self.add_payload("d", GROUP_DOMAIN, "Documents/other.db", b"SQLite format 3\x00" + bytes(10))
        self.add_payload("e", "AppDomain-elsewhere", self.app_path, self.realm)

    def add_payload(self, prefix, domain, app_path, data):
        file_id = prefix * 40
        payload = self.backup / file_id[:2] / file_id
        payload.parent.mkdir()
        payload.write_bytes(data)
        with closing(sqlite3.connect(self.manifest)) as db, db:
            db.execute("INSERT INTO Files VALUES (?, ?, ?, ?, ?)",
                       (file_id, domain, app_path, 1, None))

    def test_cli_copies_only_the_exact_realm_and_preserves_backup(self):
        before = {path.relative_to(self.backup): path.read_bytes()
                  for path in self.backup.rglob("*") if path.is_file()}
        with redirect_stdout(StringIO()) as stdout:
            main([str(self.backup), "--copy-realm", GROUP_DOMAIN, self.app_path, "--out", str(self.out)])
        self.assertEqual(json.loads(stdout.getvalue()), {
            "domain": GROUP_DOMAIN, "app_path": self.app_path,
            "output": str(self.out.resolve()), "bytes": len(self.realm),
        })
        self.assertEqual(self.out.read_bytes(), self.realm)
        self.assertEqual(set(self.root.iterdir()), {self.backup, self.out})
        self.assertEqual({path.relative_to(self.backup): path.read_bytes()
                          for path in self.backup.rglob("*") if path.is_file()}, before)

    def test_rejects_missing_ambiguous_and_unapproved_candidates(self):
        for domain, app_path in ((GROUP_DOMAIN, self.app_path.lower()),
                                 (GROUP_DOMAIN, self.app_path + ".lock"),
                                 ("AppDomain-elsewhere", self.app_path)):
            with self.subTest(domain=domain, app_path=app_path):
                with self.assertRaisesRegex(ValueError, "exactly one database candidate"):
                    copy_realm(self.backup, domain, app_path, self.out)
        self.add_payload("f", GROUP_DOMAIN, self.app_path, self.realm)
        with self.assertRaisesRegex(ValueError, "exactly one database candidate"):
            copy_realm(self.backup, GROUP_DOMAIN, self.app_path, self.out)
        self.assertFalse(self.out.exists())

    def test_rejects_non_realm_and_inside_backup(self):
        with self.assertRaisesRegex(ValueError, "readable Realm header"):
            copy_realm(self.backup, GROUP_DOMAIN, "Documents/other.db", self.out)
        inside = self.backup / "aa" / "new.realm"
        with self.assertRaisesRegex(ValueError, "outside the backup folder"):
            copy_realm(self.backup, GROUP_DOMAIN, self.app_path, inside)
        self.assertFalse(self.out.exists())
        self.assertFalse(inside.exists())

    def test_preserves_existing_output(self):
        self.out.write_bytes(b"earlier output")
        with self.assertRaises(FileExistsError):
            copy_realm(self.backup, GROUP_DOMAIN, self.app_path, self.out)
        self.assertEqual(self.out.read_bytes(), b"earlier output")

    def test_removes_partial_copy_on_failure(self):
        with patch("hum_local.ios_backup.shutil.copyfileobj", side_effect=OSError("simulated write failure")):
            with self.assertRaisesRegex(OSError, "simulated write failure"):
                copy_realm(self.backup, GROUP_DOMAIN, self.app_path, self.out)
        self.assertEqual(list(self.root.iterdir()), [self.backup])
