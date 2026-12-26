from base64 import b64decode
from contextlib import closing
from pathlib import Path
import os
import sqlite3
from tempfile import TemporaryDirectory
import time
from unittest import SkipTest, TestCase, skipIf
from unittest.mock import patch
from uuid import uuid4

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_lab as lab, sync_recovery as recovery
from hum_local.consolidation_demo import CLASSIC
from hum_local.sync_evidence import checkpoint
from hum_local.sync_permissions import ScopedRelay, populate, read


REVIEW = dict(by="fictional reviewer", at="2026-12-26T11:00:00Z", reason="Fixture edit")


class ScopedTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.history = self.root / "relay"
        self.policy = self.root / "policy"
        self.copy = self.root / "before"
        self.keys = {}
        self.relay = self.enterContext(ScopedRelay(self.history, self.keys, self.policy, create=True))
        self.a = self.enterContext(lab.Client(self.root / "a", "A"))
        self.original = self.enterContext(TemporaryDirectory(dir=self.root))
        self.b = self.enterContext(lab.Client(Path(self.original) / "b", "B"))
        self.ids = populate(self.relay, self.a, self.b)
        self.old = self.keys["B"]
        self.full = dict(household=lab.HOUSEHOLD, profiles=lab.PROFILES, expires=int(time.time()) + 600)
        with closing(sqlite3.connect(self.copy)) as out:
            self.relay.db.backup(out, name="main")
        self.archive = self.root / "client-backup"
        self.key = self.root / "separate-key"
        self.fresh = self.root / "new"
        recovery.keygen(self.key)

    def test_restriction_survives_reopening_snapshot_without_key_rotation(self):
        sid = self.ids[16000]
        self.b.assign(self.b.snapshot()["sessions"][sid]["receipts"][0], None, REVIEW)
        prior = checkpoint(self.b)
        self.assertEqual(prior["pending"], 1)
        self.assertEqual(read(self.b, self.relay, self.old, "totals"), dict(sessions=2, scored=1))
        self.assertEqual(read(self.b, self.relay, self.old, "surfaces", session=sid)["coverage_percent"], 8)
        self.assertIn("zip_base64", read(self.b, self.relay, self.old, "export", revision=3))
        upload = self.b.request(self.old)
        token = lab._encrypt(self.old, "query", "B", nonce=str(uuid4()),
                             selection=dict(resource="totals", profile=lab.SECOND_PERSON))
        with ScopedRelay(self.copy, dict(self.keys), self.policy) as restored:
            # An already-open handle must see an operator's decision too.
            self.relay.restrict("B", {lab.PERSON})
            for relay in (self.relay, restored):
                with self.assertRaises(PermissionError):
                    relay.exchange("B", upload)
                with self.assertRaises(PermissionError):
                    relay.query("B", token)
                self.assertEqual(read(self.b, relay, self.old, "totals"), dict(sessions=1, scored=0))
                self.assertEqual(read(self.b, relay, self.old, "sessions"),
                                 dict(sessions=[dict(id=self.ids[500], motor_ms=500)]))
                allowed = read(self.b, relay, self.old, "frame", session=self.ids[500])
                self.assertEqual(b64decode(allowed["frame_base64"]), CLASSIC)
                for query in (dict(resource="session", session=sid),
                              dict(resource="surfaces", session=sid, profile=lab.PERSON),
                              dict(resource="frame", session=sid),
                              dict(resource="session", session=str(uuid4())),
                              dict(resource="sessions", profile=lab.SECOND_PERSON),
                              dict(resource="totals", profile=lab.SECOND_PERSON),
                              dict(resource="export"), dict(resource="export", revision=3)):
                    with self.assertRaisesRegex(PermissionError, "^Unavailable$"):
                        read(self.b, relay, self.old, **query)
                self.a.sync(relay, self.keys["A"])
        self.assertEqual(checkpoint(self.b), prior)  # Delivered evidence cannot be recalled.
        self.assertEqual(self.keys["B"], self.old)

    def test_snapshot_alone_or_wrong_authority_cannot_restore_access(self):
        with closing(sqlite3.connect(self.copy)) as db:
            self.assertEqual({r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")},
                             {"lab", "changes"})
        with self.assertRaises(ValueError):
            lab.Relay(self.copy, self.keys)
        missing = self.root / "missing"
        with self.assertRaises(sqlite3.OperationalError):
            ScopedRelay(self.copy, self.keys, missing)
        self.assertFalse(missing.exists())
        with ScopedRelay(self.root / "other", {}, self.root / "unrelated", create=True):
            with self.assertRaises(ValueError):
                ScopedRelay(self.copy, self.keys, self.root / "unrelated")
        with ScopedRelay(self.copy, {}, self.policy) as isolated:
            with self.assertRaises(PermissionError):
                read(self.b, isolated, self.old, "totals")

    @skipIf(os.name == "nt", "Windows locks the open SQLite file")
    def test_missing_or_replaced_live_authority_blocks_old_connection(self):
        saved = self.root / "moved"
        self.policy.rename(saved)
        with self.assertRaises(PermissionError):
            read(self.b, self.relay, self.old, "totals")
        self.policy.write_bytes(saved.read_bytes())
        with ScopedRelay(self.copy, self.keys, self.policy) as current:
            current.restrict("B", {lab.PERSON})
        with self.assertRaises(PermissionError):
            read(self.b, self.relay, self.old, "totals")

    def test_older_assignments_cannot_leak_through_stale_history(self):
        with ScopedRelay(self.copy, dict(self.keys), self.policy) as second:
            sid = self.ids[16000]
            receipt = self.a.snapshot()["sessions"][sid]["receipts"][0]
            self.a.assign(receipt, None, REVIEW)
            self.a.sync(self.relay, self.keys["A"])
            self.relay.restrict("B", {lab.SECOND_PERSON})
            self.assertEqual(read(self.b, self.relay, self.old, "totals"), dict(sessions=0, scored=0))
            with self.assertRaises(PermissionError):
                read(self.b, second, self.old, "session", session=sid)
        with self.assertRaises(PermissionError):
            ScopedRelay(self.copy, self.keys, self.policy)

    def test_expired_malformed_or_swapped_grants_are_denied(self):
        with patch.object(lab.time, "time", return_value=time.time() + 1200):
            with self.assertRaises(PermissionError):
                read(self.b, self.relay, self.old, "sessions")
        with self.assertRaises(PermissionError):
            read(self.b, self.relay, self.keys["A"], "sessions")
        for value in ("[]", "not-json", "[{}]", '["other"]'):
            self.relay.db.execute("UPDATE policy.grants SET profiles=? WHERE phone='B'", (value,))
            with self.assertRaises(PermissionError):
                read(self.b, self.relay, self.old, "sessions")

    def test_authenticated_bad_query_and_stale_reply(self):
        for selection in (dict(resource="sessions", profiles=["extra"]), {}, "frame"):
            invalid = lab._encrypt(self.old, "query", "B", nonce=str(uuid4()), selection=selection)
            with self.assertRaises(ValueError):
                self.relay.query("B", invalid)
        token = lab._encrypt(self.old, "query", "B", nonce=str(uuid4()), selection=dict(resource="totals"))
        previous = self.relay.query("B", token)
        with patch.object(self.relay, "query", return_value=previous), self.assertRaises(ValueError):
            read(self.b, self.relay, self.old, "totals")
        self.b.opt_in(False)
        with self.assertRaises(PermissionError):
            read(self.b, self.relay, self.old, "totals")

    def lose_device(self):
        recovery.backup(self.b, self.archive, self.key)
        self.b.db.close()
        Path(self.original, "b").unlink()
        Path(self.original).rmdir()
        self.assertFalse(Path(self.original).exists())
        self.relay.revoke("B")

    def test_replacement_cannot_recover_broader_access_from_a_backup(self):
        self.relay.restrict("B", {lab.PERSON})
        self.lose_device()
        with self.assertRaises(PermissionError):
            self.relay.reenroll("B", **self.full)
        with self.assertRaises(PermissionError):
            self.relay.reenroll("B", **(self.full | dict(household="other")))
        current = self.relay.reenroll("B", **(self.full | dict(profiles={lab.PERSON})))
        with ScopedRelay(self.copy, self.keys, self.policy) as restored:
            with self.assertRaises(PermissionError):
                restored.provision("B", current, self.archive, self.fresh, self.key)
            self.assertFalse(self.fresh.exists())
            with lab.Client(self.fresh, "B") as empty:
                empty.opt_in(True)
                with self.assertRaises(PermissionError):
                    read(empty, restored, self.old, "totals")
                self.assertEqual(read(empty, restored, current, "totals"), dict(sessions=1, scored=0))
                with self.assertRaises(PermissionError):
                    empty.sync(restored, current)

    def test_forked_phone_sequence_is_quarantined_before_provisioning(self):
        receipt = self.b.snapshot()["sessions"][self.ids[16000]]["receipts"][0]
        fork = self.root / "fork"
        with closing(sqlite3.connect(fork)) as out:
            self.b.db.backup(out)
        with lab.Client(fork, "B") as writer:
            writer.assign(receipt, None, REVIEW)
            writer.sync(self.relay, self.old)
        self.b.assign(receipt, None, dict(REVIEW, reason="Different edit"))
        self.lose_device()
        current = self.relay.reenroll("B", **self.full)
        before = self.relay._read()
        with self.assertRaisesRegex(ValueError, "reordered"):
            self.relay.provision("B", current, self.archive, self.fresh, self.key)
        self.assertFalse(self.fresh.exists())
        self.assertEqual(self.relay._read(), before)

    def test_reserved_sqlite_names_never_hold_a_database_backup_or_key(self):
        for suffix in ("-journal", "-shm", "-wal"):
            target = self.root / ("relay" + suffix)
            with self.assertRaises(ValueError):
                ScopedRelay(target, {}, self.root / "other-policy", create=True)
            with self.assertRaises(ValueError):
                recovery.keygen(target)
            with self.assertRaises(ValueError):
                recovery.backup(self.b, target, self.key)
            self.assertFalse(target.exists())
        self.assertFalse((self.root / "other-policy").exists())

    def test_replacement_resumes_lost_ack_and_unsent_edit_after_explicit_authorization(self):
        left, right = self.b.snapshot()["sessions"][self.ids[16000]]["receipts"]
        owner = self.b.snapshot()["sessions"][self.ids[16000]]["person"]
        self.b.assign(left, None, REVIEW)
        stale = self.relay.exchange("B", self.b.request(self.old))
        self.b.assign(right, owner, REVIEW)
        pending = checkpoint(self.b)
        with self.assertRaises(ValueError):
            self.relay.reenroll("B", **self.full)
        self.lose_device()
        with self.assertRaises(PermissionError):
            self.relay.provision("B", self.old, self.archive, self.fresh, self.key)
        current = self.relay.reenroll("B", **self.full)
        with self.assertRaises(PermissionError):
            self.relay.provision("B", self.old, self.archive, self.fresh, self.key)
        self.assertFalse(self.fresh.exists())
        self.relay.provision("B", current, self.archive, self.fresh, self.key)
        with lab.Client(self.fresh, "B") as replacement:
            self.assertEqual(checkpoint(replacement), pending)
            with self.assertRaises(PermissionError):
                replacement.sync(self.relay, current)
            replacement.opt_in(True)
            with self.assertRaises(PermissionError):
                replacement.accept(self.old, stale)
            replacement.sync(self.relay, current)
            replacement.sync(self.relay, current)
            self.a.sync(self.relay, self.keys["A"])
            self.assertEqual(checkpoint(replacement), dict(pending, pending=0, revision=6))
            self.assertEqual(checkpoint(replacement), checkpoint(self.a))
