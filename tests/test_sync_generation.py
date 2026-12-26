from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch
from uuid import uuid4

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_generation as generation, sync_lab as lab
from hum_local.sync_permissions import ScopedRelay, populate, read


def digests(archive, policy):
    return dict(archive_sha256=sha256(archive).hexdigest(), policy_sha256=sha256(policy).hexdigest())


class GenerationTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.active = self.root / "active"
        self.history, self.policy = self.root / "history", self.root / "policy"
        self.relay = self.enterContext(ScopedRelay(self.history, {}, self.policy, create=True))
        self.a = self.enterContext(lab.Client(self.root / "a", "A"))
        self.b = self.enterContext(lab.Client(self.root / "b", "B"))
        self.ids = populate(self.relay, self.a, self.b)
        self.keys = self.relay.keys.copy()
        self.key = Fernet.generate_key()
        self.archive = generation.seal(self.relay, self.key)
        self.old = generation.policy_snapshot(self.relay)
        self.relay.revoke("A")
        self.current = generation.policy_snapshot(self.relay)
        self.witness = digests(self.archive, self.current)

    def restore(self, **changes):
        inputs = dict(sealed=self.archive, key=self.key, policy=self.current, expected=self.witness,
                      folder=self.active, keys={"B": self.keys["B"]})
        return generation.restore(**(inputs | changes))

    def test_history_contains_only_the_scoped_log_and_reopens_under_current_grants(self):
        raw = Fernet(self.key).decrypt(self.archive)
        events, revision, _ = self.relay._read()
        self.assertEqual(json.loads(raw), dict(version=lab.VERSION, direction="generation",
                         household=lab.HOUSEHOLD, phone="relay", role=self.relay._role,
                         revision=revision, events=events))
        for key in [self.key, *self.keys.values()]:
            self.assertNotIn(key, raw)
            self.assertNotIn(key, self.current)
        self.assertNotIn(events[0]["id"].encode(), self.archive)
        originals = self.history.read_bytes(), self.policy.read_bytes()
        with self.restore(keys=self.keys.copy()) as restored:
            self.assertEqual(restored._read(), self.relay._read())
            with self.assertRaises(PermissionError):
                self.a.sync(restored, self.keys["A"])
            restored.restrict("B", {lab.PERSON})
        with ScopedRelay(self.active / "history.sqlite", {"B": self.keys["B"]},
                         self.active / "policy.sqlite") as reopened:
            self.assertEqual(read(self.b, reopened, self.keys["B"], "totals"), dict(sessions=1, scored=0))
            with self.assertRaises(PermissionError):
                self.b.sync(reopened, self.keys["B"])
        self.assertEqual(originals, (self.history.read_bytes(), self.policy.read_bytes()))

    def test_missing_or_stale_inputs_refused_before_decryption_or_policy_open(self):
        # Revocation changes permissions while leaving the very same sealed history current.
        self.assertNotEqual(self.old, self.current)
        with patch.object(lab, "_decrypt") as decrypt, patch.object(sqlite3, "connect") as connect:
            for change in (dict(policy=self.old), dict(policy=b""), dict(sealed=None),
                           dict(sealed=self.archive[:-1]), dict(policy=self.current[:-1]),
                           dict(expected=None), dict(expected={}), dict(expected=dict(self.witness, extra=1)),
                           dict(expected=digests(self.archive, self.old))):
                with self.assertRaises(ValueError):
                    self.restore(**change)
            decrypt.assert_not_called()
            connect.assert_not_called()
        self.assertFalse(self.active.exists())

    def test_wrong_generation_key_and_unavailable_client_keys(self):
        with self.assertRaises(PermissionError):
            self.restore(key=Fernet.generate_key())
        for change in (dict(key=None), dict(key=b""), dict(keys=None)):
            with self.assertRaises(ValueError):
                self.restore(**change)
        with self.restore(keys={}) as relay:
            with self.assertRaises(PermissionError):
                self.b.sync(relay, self.keys["B"])
            relay.keys["B"] = self.keys["A"]
            with self.assertRaises(PermissionError):
                self.b.sync(relay, self.keys["A"])
            relay.keys["B"] = self.keys["B"]
            self.b.sync(relay, self.keys["B"])
            self.assertEqual(relay._read(), self.relay._read())

    def test_inconsistent_pairs_fail_even_with_matching_file_digests(self):
        receipt = self.b.snapshot()["sessions"][self.ids[16000]]["receipts"][0]
        self.b.assign(receipt, None, dict(by="test", at="2026-12-26T11:00:00Z", reason="test"))
        self.b.sync(self.relay, self.keys["B"])
        latest = generation.policy_snapshot(self.relay)
        archive = generation.seal(self.relay, self.key)
        for sealed, policy in ((self.archive, latest), (archive, self.current)):
            with self.assertRaises(PermissionError):
                self.restore(sealed=sealed, policy=policy, expected=digests(sealed, policy))
        record = json.loads(Fernet(self.key).decrypt(self.archive))
        record["role"] = "scoped-" + str(uuid4())
        other = Fernet(self.key).encrypt(lab._encode(record))
        with self.assertRaises(PermissionError):
            self.restore(sealed=other, expected=digests(other, self.current))
        self.assertFalse(self.active.exists())

    def test_reject_invalid_authenticated_events_revision_and_scope(self):
        raw = Fernet(self.key).decrypt(self.archive)
        for change in (lambda r: r.update(revision=3), lambda r: r.update(role="relay"),
                       lambda r: r.update(direction="request"), lambda r: r.update(grants={}),
                       lambda r: r["events"][0].update(sequence=2),
                       lambda r: r["events"][1]["body"].update(encoded="AAAA")):
            record = json.loads(raw)
            change(record)
            invalid = Fernet(self.key).encrypt(lab._encode(record))
            with self.assertRaises(ValueError):
                self.restore(sealed=invalid, expected=digests(invalid, self.current))
        for policy in (b"missing", self.current[:1024], self.history.read_bytes()):
            with self.assertRaises(ValueError):
                self.restore(policy=policy, expected=digests(self.archive, policy))
        self.assertFalse(self.active.exists())

    def test_reads_exclude_uncommitted_changes_and_preserve_the_writers_transaction(self):
        with ScopedRelay(self.history, {}, self.policy) as writer:
            writer.db.execute("BEGIN IMMEDIATE")
            writer.db.execute("UPDATE policy.grants SET revoked=0")
            writer.db.execute("DELETE FROM changes")
            with self.assertRaises(ValueError):
                generation.seal(writer, self.key)
            with self.assertRaises(ValueError):
                generation.policy_snapshot(writer)
            self.assertTrue(writer.db.in_transaction)
            policy = generation.policy_snapshot(self.relay)
            archive = generation.seal(self.relay, self.key)
            writer.db.rollback()
        with self.restore(sealed=archive, policy=policy, expected=digests(archive, policy),
                          keys=self.keys.copy()) as relay:
            self.assertEqual(relay._read(), self.relay._read())
            with self.assertRaises(PermissionError):
                self.a.sync(relay, self.keys["A"])

    def test_policy_snapshot_includes_committed_restriction_in_the_wal(self):
        self.assertEqual(self.relay.db.execute("PRAGMA policy.journal_mode=WAL").fetchone(), ("wal",))
        self.relay.db.execute("PRAGMA wal_autocheckpoint=0")
        before = self.policy.read_bytes()
        self.relay.restrict("B", {lab.PERSON})
        self.assertEqual(self.policy.read_bytes(), before)
        current = generation.policy_snapshot(self.relay)
        with self.restore(policy=current, expected=digests(self.archive, current)) as relay:
            self.assertEqual(read(self.b, relay, self.keys["B"], "totals"), dict(sessions=1, scored=0))
            with self.assertRaises(PermissionError):
                self.b.sync(relay, self.keys["B"])

    def test_incomplete_or_stale_scoped_source_cannot_be_sealed(self):
        self.relay.db.execute("UPDATE lab SET revision=3")
        with self.assertRaises(ValueError):
            generation.seal(self.relay, self.key)
        self.relay.db.execute("UPDATE lab SET revision=4")
        self.relay.db.execute("UPDATE policy.authority SET head=?", (lab._prefix([]),))
        with self.assertRaises(PermissionError):
            generation.seal(self.relay, self.key)
        with self.assertRaises(ValueError):
            generation.seal(self.a, self.key)

    def test_failed_rebuild_or_publication_preserves_existing_files_and_cleans_staging(self):
        before = set(self.root.iterdir())
        with patch.object(lab._Journal, "_commit", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                self.restore()
        publish = generation.publish_new

        def fail_second(source, target):
            if target.name == "policy.sqlite":
                raise OSError("interrupted publication")
            publish(source, target)

        with patch.object(generation, "publish_new", side_effect=fail_second):
            with self.assertRaises(OSError):
                self.restore()
        with self.assertRaises(ValueError):
            self.restore(folder=self.root / "history-journal")
        self.assertEqual(set(self.root.iterdir()), before)
        self.active.mkdir()
        existing = self.active / "history.sqlite"
        existing.write_bytes(b"preserve")
        with self.assertRaises(FileExistsError):
            self.restore()
        self.assertEqual(existing.read_bytes(), b"preserve")
        self.assertEqual(list(self.active.iterdir()), [existing])
