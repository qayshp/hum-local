from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import encrypted_history, sync_lab as lab, sync_recovery as recovery


REVIEW = dict(by="fictional reviewer", at="2026-12-26T00:00:00Z", reason="Test")


class ClientRecoveryTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.key = self.root / "key"
        self.archive = self.root / "archive"
        self.target = self.root / "restored"
        recovery.keygen(self.key)
        self.client = self.enterContext(lab.Client(self.root / "client", "A"))
        self.client.capture()
        self.receipt = next(iter(self.client.snapshot()["receipts"]))

    def save(self):
        recovery.backup(self.client, self.archive, self.key)

    def restore(self, phone="A"):
        recovery.restore(self.archive, self.target, self.key, phone=phone)

    def plaintext(self):
        data = self.archive.read_bytes()
        start = len(recovery._HEADER)
        nonce = data[start:start + 12]
        return recovery._cipher(self.key).decrypt(nonce, data[start + 12:], recovery._HEADER)

    def seal(self, raw):
        nonce = os.urandom(12)
        sealed = recovery._cipher(self.key).encrypt(nonce, raw, recovery._HEADER)
        self.archive.write_bytes(recovery._HEADER + nonce + sealed)

    def test_lost_client_retries_committed_and_never_sent_changes_exactly_once(self):
        with redirect_stdout(StringIO()) as output:
            recovery.run()
        self.assertIn("revision 5 with empty queues", output.getvalue())

    def test_pending_capture_keeps_original_bytes_and_ids_without_exchange_state(self):
        self.client.opt_in(True)
        key = Fernet.generate_key()
        self.client.request(key)
        nonce = self.client._request[0]
        self.client.assign(self.receipt, None, REVIEW)
        query = "SELECT operation, body FROM changes ORDER BY position"
        rows = self.client.db.execute(query).fetchall()
        self.save()
        self.assertNotIn(rows[0][1], self.archive.read_bytes())
        raw = self.plaintext()
        self.assertNotIn(nonce.encode(), raw)
        self.assertNotIn(key, raw)
        self.assertEqual(set(json.loads(raw)),
                         set("version household profiles phone cursor prefix digest events".split()))
        self.restore()
        with lab.Client(self.target, "A") as restored:
            self.assertEqual(restored.db.execute(query).fetchall(), rows)
            self.assertEqual(restored._read()[1:], (0, 0))
            self.assertEqual(restored.pending, 2)
            self.assertIsNone(restored._request)
            with self.assertRaises(PermissionError):
                restored.request(key)
        self.assertEqual(self.client._request[0], nonce)

    def test_local_edit_based_on_an_earlier_cursor_is_retained(self):
        with lab.Relay(self.root / "relay", {}) as relay:
            key = relay.enroll("A", household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                               expires=int(time.time()) + 600)
            self.client.opt_in(True)
            reply = relay.exchange("A", self.client.request(key))
            self.client.assign(self.receipt, None, REVIEW)
            self.client.accept(key, reply)
        self.save()
        self.restore()
        with lab.Client(self.target, "A") as restored:
            self.assertEqual(restored._read()[:2], self.client._read()[:2])
            self.assertEqual(restored.pending, 1)
            self.assertEqual(restored._read()[0][-1]["base"], 0)

    def test_read_does_not_commit_or_include_uncommitted_work(self):
        with lab.Client(self.root / "client", "A") as other:
            other.db.execute("BEGIN IMMEDIATE")
            other.db.execute("DELETE FROM changes")
            with self.assertRaises(ValueError):
                recovery.backup(other, self.archive, self.key)
            self.assertTrue(other.db.in_transaction)
            self.save()
            other.db.rollback()
        self.restore()
        with lab.Client(self.target, "A") as restored:
            self.assertEqual(restored._read(), self.client._read())

    def test_damaged_source_wrong_owner_or_future_base_cannot_be_saved(self):
        self.client.assign(self.receipt, None, REVIEW)
        self.client.phone = "B"
        with self.assertRaises(ValueError):
            self.save()
        self.client.phone = "A"
        self.client.db.execute("PRAGMA user_version=2")
        with self.assertRaises(ValueError):
            self.save()
        self.client.db.execute("PRAGMA user_version=1")
        events = self.client._read()[0]
        events[1]["base"] = 1
        self.client.db.execute("UPDATE changes SET body=? WHERE position=2", (lab._encode(events[1]),))
        self.client.db.execute("UPDATE lab SET digest=?", (lab._prefix(events),))
        with self.assertRaises(ValueError):
            self.save()
        self.client.db.execute("DELETE FROM changes")
        with self.assertRaises(ValueError):
            self.save()
        self.assertFalse(self.archive.exists())

    def test_authentication_scope_limits_and_phase_2_separation(self):
        self.save()
        other = self.root / "other"
        recovery.keygen(other)
        with self.assertRaises(ValueError):
            recovery.restore(self.archive, self.target, other, phone="A")
        with self.assertRaises(ValueError):
            self.restore("B")
        phase2 = self.root / "phase2"
        encrypted_history.keygen(phase2)
        with self.assertRaises(ValueError):
            recovery.restore(self.archive, self.target, phase2, phone="A")
        with self.assertRaises(ValueError):
            encrypted_history.restore(self.archive, self.target, phase2)
        original = self.archive.read_bytes()
        for damaged in (original[:-1], original[1:], original + b"x", original[:50],
                        original[:-1] + bytes([original[-1] ^ 1]), b"x" * (lab._MAX_MESSAGE + 1)):
            self.archive.write_bytes(damaged)
            with self.assertRaises(ValueError):
                self.restore()
        self.archive.unlink()
        with self.assertRaises(ValueError):
            self.restore()
        self.assertFalse(self.target.exists())

    def test_authenticated_but_invalid_payloads_fail_before_staging(self):
        self.client.assign(self.receipt, None, REVIEW)
        self.save()
        raw = self.plaintext()
        for change in (
            lambda m: m.update(version=True),
            lambda m: m.update(version=999),
            lambda m: m.update(household="other"),
            lambda m: m.update(profiles=[lab.PERSON]),
            lambda m: m.update(enabled=1),
            lambda m: m.update(cursor=True),
            lambda m: m.update(cursor=1),
            lambda m: m.update(cursor=-1),
            lambda m: m.update(cursor=3),
            lambda m: m.update(prefix="0" * 64),
            lambda m: m["events"].pop(),
            lambda m: m["events"].reverse(),
        ):
            record = json.loads(raw)
            change(record)
            self.seal(lab._encode(record))
            with self.assertRaises(ValueError):
                self.restore()
        self.seal(raw + b" ")
        with self.assertRaises(ValueError):
            self.restore()
        self.assertFalse(self.target.exists())

    def test_replay_rejects_invalid_events_even_with_a_consistent_digest(self):
        self.client.assign(self.receipt, None, REVIEW)
        self.save()
        raw = self.plaintext()
        for change in (
            lambda m: m.update(phone="B"),  # A's pending operations cannot belong to B.
            lambda m: m["events"].reverse(),
            lambda m: m["events"][1].update(id=m["events"][0]["id"]),
            lambda m: m["events"][1].update(base=1),
            lambda m: m["events"][0]["body"].update(encoded="AAAA"),
        ):
            record = json.loads(raw)
            change(record)
            record["digest"] = lab._prefix(record["events"])
            self.seal(lab._encode(record))
            with self.assertRaises(ValueError):
                self.restore(record["phone"])
        self.assertFalse(self.target.exists())

    def test_no_overwrite_including_sqlite_sidecars(self):
        self.save()
        for path, operation in ((self.key, lambda: recovery.keygen(self.key)), (self.archive, self.save)):
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                operation()
            self.assertEqual(path.read_bytes(), before)
        for suffix in ("-shm", "-wal", "-journal", ""):
            existing = self.root / (self.target.name + suffix)
            existing.write_bytes(b"preserve")
            with self.assertRaises(FileExistsError):
                self.restore()
            self.assertEqual(existing.read_bytes(), b"preserve")
            existing.unlink()
            self.assertFalse(self.target.exists())

    def test_failed_write_or_reopen_check_never_publishes(self):
        self.save()
        before = set(self.root.iterdir())
        with patch.object(lab.Client, "_commit", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                self.restore()
        with patch.object(lab.Client, "_commit", return_value=None):
            with self.assertRaises(ValueError):
                self.restore()
        self.assertEqual(before, set(self.root.iterdir()))
