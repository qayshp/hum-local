import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch
from zipfile import ZipFile

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import consolidation_bundle as bundle, encrypted_history as encrypted
from hum_local.consolidation import HistoryStore
from hum_local.consolidation_demo import CLASSIC, pair


class EncryptedHistoryTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.root / "original.sqlite"
        self.archive = self.root / "original.zip"
        self.key = self.root / "separate.key"
        self.snapshot = self.root / "generation"
        self.destination = self.root / "new"
        encrypted.keygen(self.key)
        with HistoryStore(self.db, create=True) as store:
            for name, data in zip("AB", pair(), strict=True):
                store.import_bytes(data, installation=name, kind="coach")
            store.export(self.archive)
            self.view = store.snapshot()

    def test_consolidated_drill_recovers_earlier_reviews_and_originals(self):
        result = encrypted.rehearse()
        self.assertIn("one pending review", result)
        self.assertIn("byte-identical ZIP", result)

    def test_database_capture_validates_one_transaction_without_plaintext_zip(self):
        extra = dict(format="hum-local-colgate-recovered-history", version=1,
                     source_file="example.jsonl", source_sha256="a" * 64,
                     records=[dict(realm_row=1, source_line=1, duration_ms=123.5,
                                   coverage_status="decoded",
                                   surfaces=[dict(zone="LoIncExt", effective_ms=0)])])
        with HistoryStore(self.db) as source:
            source.import_bytes(json.dumps(extra).encode(), kind="recovered", installation="R")
            source.import_bytes(CLASSIC, kind="frame", installation="desk", handle="fixture")
            expected = source.snapshot()
            state, objects = source.collection()
            source._db.execute("BEGIN IMMEDIATE")
            source._db.execute("DELETE FROM history")
            with (patch.object(bundle, "_write", wraps=bundle._write) as write,
                  patch.object(encrypted, "HistoryStore", wraps=HistoryStore) as database):
                encrypted.backup(self.db, self.snapshot, self.key)
                database.assert_called_once_with(self.db, read_only=True)
                self.assertIsInstance(write.call_args.args[0], io.BytesIO)
            source._db.rollback()
        self.db.unlink()
        encrypted.verify(self.snapshot, self.key)
        encrypted.restore(self.snapshot, self.destination, self.key)
        with HistoryStore(self.destination) as restored:
            self.assertEqual(restored.snapshot(), expected)
            self.assertEqual(restored.collection(), (state, objects))
            self.assertTrue(expected["candidates"])
            self.assertEqual(len(objects), 4)
            self.assertEqual(restored._db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertFalse(restored._db.execute("PRAGMA foreign_key_check").fetchall())

    def test_interoperable_zip_randomized_capture_and_owner_permissions(self):
        encrypted.backup(self.db, self.snapshot, self.key)
        second = self.root / "second"
        encrypted.seal(self.archive, second, self.key)
        self.assertNotEqual(second.read_bytes(), self.snapshot.read_bytes())
        for path in (second, self.snapshot):
            encrypted.verify(path, self.key)
            self.assertNotIn(b"manifest.json", path.read_bytes())
            self.assertNotIn(self.key.read_bytes()[-32:], path.read_bytes())
            unpacked = self.root / (path.name + ".zip")
            encrypted.unseal(path, unpacked, self.key)
            self.assertEqual(unpacked.read_bytes(), self.archive.read_bytes())
        encrypted.restore(second, self.destination, self.key)
        with HistoryStore(self.destination) as store:
            self.assertEqual(store.snapshot(), self.view)
            store.export(self.root / "restored.zip")
        self.assertEqual((self.root / "restored.zip").read_bytes(), self.archive.read_bytes())
        if os.name != "nt":
            for path in self.root.iterdir():
                self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_sealed_zip_preserves_even_noncanonical_member_order(self):
        other = self.root / "different.zip"
        with ZipFile(self.archive) as source, ZipFile(other, "w") as output:
            for name in reversed(source.namelist()):
                output.writestr(name, source.read(name))
        self.assertNotEqual(other.read_bytes(), self.archive.read_bytes())
        encrypted.seal(other, self.snapshot, self.key)
        encrypted.unseal(self.snapshot, self.destination, self.key)
        self.assertEqual(self.destination.read_bytes(), other.read_bytes())

    def assert_rejected(self, key):
        with self.assertRaises(ValueError):
            encrypted.verify(self.snapshot, key)
        for operation in (encrypted.restore, encrypted.unseal):
            with self.assertRaises(ValueError):
                operation(self.snapshot, self.destination, key)
            self.assertFalse(self.destination.exists())

    def test_authentication_precedes_parsing_and_any_destination_writes(self):
        encrypted.backup(self.db, self.snapshot, self.key)
        raw = self.snapshot.read_bytes()
        wrong = self.root / "wrong"
        encrypted.keygen(wrong)
        with patch.object(bundle, "read_bundle_bytes", side_effect=AssertionError):
            self.assert_rejected(wrong)
            for bad in (b"", os.urandom(32), self.key.read_bytes() + b"x",
                        b"x" * len(wrong.read_bytes())):
                wrong.write_bytes(bad)
                self.assert_rejected(wrong)
            for index in (0, len(encrypted._HEADER) - 1, len(encrypted._HEADER), len(raw) // 2, -1):
                broken = bytearray(raw)
                broken[index] ^= 1
                self.snapshot.write_bytes(broken)
                self.assert_rejected(self.key)
            for broken in (b"", raw[:-1], raw + b"x", self.archive.read_bytes()):
                self.snapshot.write_bytes(broken)
                self.assert_rejected(self.key)

    def test_even_authenticated_invalid_collections_fail_before_sqlite(self):
        state, objects = bundle.read_bundle(self.archive)
        for raw in (bundle.bundle_bytes(dict(state, identities={}), objects),
                    bundle.bundle_bytes(state, {}),
                    bundle.bundle_bytes(dict(state, readers=["old"]), objects),
                    self.archive.read_bytes().replace(b"Fixture brush", b"Damaged brush"), b"bad"):
            self.archive.write_bytes(raw)
            with self.assertRaises(ValueError):
                encrypted.seal(self.archive, self.destination, self.key)
            self.assertFalse(self.destination.exists())
            # Construct a valid envelope around invalid data, bypassing the writer's checks.
            nonce = os.urandom(12)
            cipher = AESGCM(self.key.read_bytes()[-32:])
            header = encrypted._HEADER
            self.snapshot.write_bytes(header + nonce + cipher.encrypt(nonce, raw, header))
            with patch.object(encrypted, "HistoryStore", side_effect=AssertionError):
                self.assert_rejected(self.key)

    def test_size_limits_apply_before_cryptography_and_zip_parsing(self):
        encrypted.seal(self.archive, self.snapshot, self.key)
        with (patch.object(bundle, "MAX_BUNDLE_BYTES", 1),
              patch.object(encrypted, "_cipher", side_effect=AssertionError),
              patch.object(bundle, "read_bundle_bytes", side_effect=AssertionError)):
            self.assert_rejected(self.key)
            with self.assertRaises(ValueError):
                encrypted.seal(self.archive, self.destination, self.key)

    def test_existing_files_and_orphan_sqlite_sidecars_survive(self):
        encrypted.backup(self.db, self.snapshot, self.key)
        originals = {p: p.read_bytes() for p in self.root.iterdir()}
        for operation, args in ((encrypted.keygen, (self.key,)),
                                (encrypted.backup, (self.db, self.snapshot, self.key)),
                                (encrypted.seal, (self.archive, self.key, self.key)),
                                (encrypted.unseal, (self.snapshot, self.archive, self.key)),
                                (encrypted.restore, (self.snapshot, self.db, self.key))):
            with self.assertRaises(FileExistsError):
                operation(*args)
        self.assertEqual(originals, {p: p.read_bytes() for p in self.root.iterdir()})
        for suffix in ("-wal", "-journal", "-shm"):
            sidecar = self.root / ("new" + suffix)
            sidecar.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                encrypted.restore(self.snapshot, self.destination, self.key)
            self.assertFalse(self.destination.exists())
            self.assertEqual(sidecar.read_bytes(), b"keep")
            sidecar.unlink()

    def test_corrupt_local_index_and_failed_outputs_leave_no_partial_files(self):
        encrypted.seal(self.archive, self.snapshot, self.key)
        before = set(self.root.iterdir())
        with HistoryStore(self.db) as source:
            source._db.execute("DELETE FROM history")
        with self.assertRaises(ValueError):
            encrypted.backup(self.db, self.destination, self.key)
        with patch.object(HistoryStore, "restore_collection", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                encrypted.restore(self.snapshot, self.destination, self.key)
        with patch.object(os, "fsync", side_effect=OSError):
            with self.assertRaises(OSError):
                encrypted.unseal(self.snapshot, self.destination, self.key)
        self.assertEqual(set(self.root.iterdir()), before)

    def test_cli_does_not_echo_private_paths_or_key_bytes(self):
        def run(*args):
            result = subprocess.run([sys.executable, "-B", "-m", "hum_local.encrypted_history",
                                     *args, "--key-file", self.key], capture_output=True)
            messages = result.stdout + result.stderr
            self.assertNotIn(os.fsencode(self.key), messages)
            self.assertNotIn(self.key.read_bytes()[-32:], messages)
            self.assertNotIn(b"private-placeholder", messages)
            self.assertNotIn(b"Traceback", messages)
            return result.returncode

        self.assertEqual(run("backup", self.db, self.snapshot), 0)
        self.assertEqual(run("verify", self.snapshot), 0)
        self.assertNotEqual(run("verify", self.snapshot, "--password", "private-placeholder"), 0)
        self.assertEqual(run("restore", self.snapshot, self.destination), 0)
        self.assertNotEqual(run("restore", self.snapshot, self.destination), 0)
        encrypted.keygen(self.root / "other")
        self.key = self.root / "other"
        self.assertNotEqual(run("verify", self.snapshot), 0)
