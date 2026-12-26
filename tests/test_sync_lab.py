from contextlib import redirect_stdout
from io import StringIO
import json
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

from hum_local import encrypted_history, sync_lab as lab
from hum_local.consolidated_rows import history_rows
from hum_local.consolidation import HistoryStore
from hum_local.consolidation_bundle import bundle_bytes


REVIEW = dict(by="fictional reviewer", at="2026-12-26T00:00:00Z", reason="Test")


def altered(key, token, change):
    """Construct an authenticated but invalid batch to test the receiving side."""
    cipher = Fernet(key)
    message = json.loads(cipher.decrypt(token))
    change(message)
    return cipher.encrypt(lab._encode(message))


def scored(client):
    row, = (s for s in client.snapshot()["sessions"].values() if s["scores"])
    return row


def handles(client):
    return {h["installation"]: key for key, h in client.snapshot()["brushes"].items()}


class ExchangeTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.keys = {}
        self.relay = self.enterContext(lab.Relay(self.root / "relay", self.keys))
        self.grant = dict(household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                          expires=int(time.time()) + 600)
        self.a = self.enterContext(lab.Client(self.root / "a", "A"))
        self.b = self.enterContext(lab.Client(self.root / "b", "B"))
        for c in (self.a, self.b):
            c.capture()
        self.ka = self.relay.enroll("A", **self.grant)
        self.kb = self.relay.enroll("B", **self.grant)

    def connect(self, *, first="A"):
        self.a.opt_in(True)
        self.b.opt_in(True)
        self.exchange(first)

    def exchange(self, first="A"):
        for c in ((self.a, self.b, self.a) if first == "A" else (self.b, self.a, self.b)):
            c.sync(self.relay, self.keys[c.phone])
        self.assertEqual(self.a.snapshot(), self.b.snapshot())

    def match(self):
        d = handles(self.a)
        self.a.match(d["B"], d["A"], REVIEW)
        self.exchange()

    def test_demo(self):
        conflict = self.root / "review.sqlite"
        with redirect_stdout(StringIO()) as output:
            lab.run(conflict_copy=conflict)
        self.assertIn("3 receipts, 2 sessions, one 8% score", output.getvalue())
        with HistoryStore(conflict, read_only=True) as store:
            self.assertEqual(scored(store)["attribution"], "review")
            self.assertEqual(len(store.snapshot()["decisions"]), 3)

    def test_unsafe_destinations_and_failed_exports_leave_no_partial_database(self):
        target = self.root / "copy.sqlite"
        for suffix in ("-wal", "-shm", "-journal"):
            sibling = self.root / (target.name + suffix)
            sibling.write_bytes(b"keep" * 144)
            for create in (self.a.materialize, lambda p: lab.Client(p, "A"),
                           lambda p: HistoryStore(p, create=True)):
                with self.assertRaises(FileExistsError):
                    create(target)
                self.assertFalse(target.exists())
                self.assertEqual(sibling.read_bytes(), b"keep" * 144)
            sibling.unlink()
        before = set(self.root.iterdir())
        with patch.object(HistoryStore, "restore_collection", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                self.a.materialize(target)
        self.assertEqual(before, set(self.root.iterdir()))

    def test_explicit_opt_in_and_opt_out_cancel_pending_reply(self):
        with self.assertRaises(PermissionError):
            self.a.request(self.ka)
        self.a.opt_in(True)
        reply = self.relay.exchange("A", self.a.request(self.ka))
        self.a.opt_in(False)
        with self.assertRaises(PermissionError):
            self.a.accept(self.ka, reply)
        self.assertEqual(self.a.pending, 1)
        self.a.opt_in(True)
        self.a.sync(self.relay, self.ka)
        self.assertEqual(self.a.pending, 0)
        self.assertEqual(len(self.a.snapshot()["sessions"]), 1)

    def test_lost_reply_restart_and_duplicate_delivery(self):
        self.a.opt_in(True)
        request = self.a.request(self.ka)
        self.relay.exchange("A", request)
        self.a.db.close()
        self.relay.db.close()
        with (lab.Client(self.root / "a", "A") as a,
              lab.Relay(self.root / "relay", self.keys) as relay):
            self.assertEqual(a.pending, 1)
            relay.exchange("A", request)
            a.sync(relay, self.ka)
            self.assertEqual(a.pending, 0)
            self.assertEqual(len(relay._read()[0]), 1)
            self.assertEqual(len(a.snapshot()["receipts"]), 1)
            bad = altered(self.ka, request, lambda m: m["pending"][0].update(sequence=2))
            with self.assertRaises(ValueError):
                relay.exchange("A", bad)

    def test_inflight_local_edit_survives_partial_acknowledgement(self):
        self.a.opt_in(True)
        reply = self.relay.exchange("A", self.a.request(self.ka))
        receipt = next(iter(self.a.snapshot()["receipts"]))
        decision = self.a.assign(receipt, None, REVIEW)
        self.a.accept(self.ka, reply)
        self.assertEqual(self.a.pending, 1)
        self.a.sync(self.relay, self.ka)
        self.assertEqual(self.a.pending, 0)
        self.assertIn(decision, self.a.snapshot()["decisions"])

    def test_incomplete_journal_never_reopens_as_empty(self):
        empty = self.root / "empty"
        empty.touch()
        with self.assertRaises(ValueError):
            lab.Client(empty, "A")
        self.assertEqual(empty.stat().st_size, 0)
        self.a.db.execute("ALTER TABLE changes RENAME TO missing")
        self.b.db.execute("DELETE FROM changes")
        for phone in "AB":
            with self.assertRaises(ValueError):
                lab.Client(self.root / phone.lower(), phone)

    def test_reorder_damaged_original_bad_version_and_deletion_roll_back_batch(self):
        self.a.opt_in(True)
        receipt = next(iter(self.a.snapshot()["receipts"]))
        self.a.assign(receipt, None, REVIEW)
        token = self.a.request(self.ka)
        for change in (
            lambda m: m["pending"].reverse(),
            lambda m: m["pending"][0]["body"].update(encoded="AAAA"),
            lambda m: m["pending"][1].update(action="delete"),
            lambda m: m["pending"][1].update(base=1),
            lambda m: m["pending"][1].update(phone="B"),
            lambda m: m.update(version=0),
            lambda m: m.update(version=True),
            lambda m: m.update(household="other"),
            lambda m: m.update(collection="research"),
        ):
            with self.assertRaises(ValueError):
                self.relay.exchange("A", altered(self.ka, token, change))
            self.assertEqual(self.relay._read()[0], [])
        self.assertEqual(self.a.pending, 2)
        self.a.sync(self.relay, self.ka)
        self.assertEqual(self.a.pending, 0)

    def test_interrupted_wrong_key_and_stale_or_incomplete_responses(self):
        self.a.opt_in(True)
        token = self.a.request(self.ka)
        for damaged in (token[:20], token[1:], self.a.request(self.kb)):
            with self.assertRaises(PermissionError):
                self.relay.exchange("A", damaged)
        stale = self.relay.exchange("A", token)
        reply = self.relay.exchange("A", self.a.request(self.ka))
        with self.assertRaises(PermissionError):
            self.a.accept(self.kb, Fernet(self.kb).encrypt(Fernet(self.ka).decrypt(reply)))
        with self.assertRaises(PermissionError):
            self.a.accept(self.ka, reply[:25])
        for bad in (stale, altered(self.ka, reply, lambda m: m.update(events=[])),
                    altered(self.ka, reply, lambda m: m.update(events=[{}]))):
            with self.assertRaises(ValueError):
                self.a.accept(self.ka, bad)
        self.assertEqual(self.a.pending, 1)
        self.a.accept(self.ka, reply)
        with self.assertRaises(PermissionError):
            self.a.accept(self.ka, reply)

    def test_rollback_or_substituted_history_blocked(self):
        self.connect()
        before = self.a.snapshot()
        with lab.Relay(self.root / "empty", {}) as lost:
            key = lost.enroll("A", **self.grant)
            with self.assertRaises(ValueError):
                self.a.sync(lost, key)
        token = self.a.request(self.ka)
        with self.assertRaises(ValueError):
            self.relay.exchange("A", altered(self.ka, token, lambda m: m.update(prefix="0"*64)))
        self.assertEqual(self.a.snapshot(), before)

    def test_wrong_household_partial_expired_or_missing_grants_deny_entire_collection(self):
        self.a.opt_in(True)
        for i, scope in enumerate((dict(household="other"), dict(profiles={lab.PERSON}),
                                   dict(profiles=set()), dict(expires=0), None)):
            with lab.Relay(self.root / f"denied-{i}", {}) as relay:
                key = self.ka if scope is None else relay.enroll("A", **(self.grant | scope))
                with self.assertRaises(PermissionError):
                    self.a.sync(relay, key)
                self.assertEqual(relay._read()[0], [])
        self.assertEqual(self.a.pending, 1)

    def test_revoked_after_restart_and_misplaced_keys_cannot_grant_access(self):
        self.connect()
        prior = dict(self.keys)
        self.relay.revoke("B")
        self.relay.db.close()
        for keyring in (prior, {}, {"A": Fernet.generate_key()}):
            with lab.Relay(self.root / "relay", keyring) as relay:
                with self.assertRaises(PermissionError):
                    self.b.sync(relay, self.kb)
                if keyring != prior:
                    with self.assertRaises(PermissionError):
                        self.a.sync(relay, keyring.get("A", self.ka))

    def test_older_relay_state_requires_separate_current_keys(self):
        self.connect()
        old = self.root / "before-revocation"
        copy = sqlite3.connect(old)
        try:
            self.relay.db.backup(copy)
        finally:
            copy.close()
        self.relay.revoke("B")
        with lab.Relay(old, {}) as isolated:
            with self.assertRaises(PermissionError):
                self.a.sync(isolated, self.ka)
        with lab.Relay(old, self.keys) as recovered:
            self.a.sync(recovered, self.ka)
            with self.assertRaises(PermissionError):
                self.b.sync(recovered, self.kb)

    def test_independent_capture_then_match_and_conflicting_corrections(self):
        self.connect(first="B")
        before = self.a.snapshot()
        self.assertEqual((len(before["sessions"]), len(before["candidates"])), (3, 1))
        d = handles(self.b)
        with self.assertRaises(ValueError):
            self.b.match(d["B"], d["A"], REVIEW)
        self.match()
        row = scored(self.a)
        owner = row["person"]
        self.assertEqual(self.a.snapshot()["people"][owner]["local_id"], lab.SECOND_PERSON)
        left, right = row["receipts"]
        edits = [self.a.assign(left, owner, REVIEW), self.b.assign(right, None, REVIEW)]
        self.exchange()
        self.assertEqual(scored(self.b)["attribution"], "review")
        self.assertIsNone(scored(self.b)["person"])
        self.assertEqual({r.values[1] for r in history_rows(self.a.snapshot())["Sessions"]},
                         {"Needs review", "Unknown"})
        self.b.assign(right, owner, REVIEW, replaces=edits)
        self.exchange(first="B")
        result = self.a.snapshot()
        self.assertEqual(len(result["decisions"]), 4)
        self.assertEqual(len(result["receipts"]), 3)
        self.assertEqual(sorted(s["motor_ms"] for s in result["sessions"].values()), [500, 16000])
        self.assertEqual(scored(self.a)["person"], owner)
        self.assertEqual(scored(self.b)["scores"][0]["report"]["coverage_percent"], 8)
        exports = []
        for client in (self.a, self.b):
            path = self.root / (client.phone + ".sqlite")
            client.materialize(path)
            with HistoryStore(path, read_only=True) as store:
                exports.append(bundle_bytes(*store.collection()))
                rows = history_rows(store.snapshot())["Sessions"]
                self.assertEqual(len(rows), 2)
                measured, = (r for r in rows if r.values[3] == "8%")
                self.assertIn(owner, measured.detail)
                self.assertEqual(measured.values[4], "2")
        self.assertEqual(*exports)

    def test_cannot_resolve_a_cross_receipt_edit_using_an_unseen_match(self):
        self.connect()
        left = next(k for k, r in self.a.snapshot()["receipts"].items()
                    if r["brush"] == handles(self.a)["A"])
        right = scored(self.b)["receipts"][0]
        prior = self.a.assign(left, None, REVIEW)
        self.exchange()
        self.b.assign(right, None, REVIEW)
        token = self.b.request(self.kb)
        d = handles(self.a)
        self.a.match(d["B"], d["A"], REVIEW)
        self.a.sync(self.relay, self.ka)
        bad = altered(self.kb, token, lambda m: m["pending"][0]["body"].update(replaces=[prior]))
        with self.assertRaises(ValueError):
            self.relay.exchange("B", bad)
        self.b.sync(self.relay, self.kb)
        self.assertEqual(len(self.b.snapshot()["decisions"]), 3)

    def test_expired_access_and_lost_relay_leave_pending_work_exportable(self):
        self.connect()
        self.match()
        with patch.object(lab.time, "time", return_value=self.grant["expires"]):
            for c in (self.a, self.b):
                with self.assertRaises(PermissionError):
                    c.sync(self.relay, self.keys[c.phone])
        self.relay.db.close()
        self.keys.clear()
        for c in (self.a, self.b):
            c.opt_in(False)
            row = scored(c)
            c.assign(row["receipts"][0], None, REVIEW)
            c.assign(row["receipts"][1], row["person"], REVIEW)
            self.assertEqual(c.pending, 2)
            db, key, archive, copy = (self.root / (c.phone + ext)
                                      for ext in (".sqlite", ".humkey", ".humbackup", ".copy"))
            c.materialize(db)
            encrypted_history.keygen(key)
            encrypted_history.backup(db, archive, key)
            encrypted_history.restore(archive, copy, key)
            with HistoryStore(copy) as store:
                self.assertEqual(store.snapshot(), c.snapshot())
                self.assertEqual(scored(store)["attribution"], "review")
                self.assertEqual({r.values[1] for r in history_rows(store.snapshot())["Sessions"]},
                                 {"Needs review", "Unknown"})
            with self.assertRaises(ValueError):
                lab.Client(copy, c.phone)

    def test_unexportable_or_oversized_edits_never_block_the_queue(self):
        self.a.opt_in(True)
        receipt = next(iter(self.a.snapshot()["receipts"]))
        for reason in ("\ud800", "x"*lab._MAX_PHONE_BYTES):
            with self.assertRaises(ValueError):
                self.a.assign(receipt, None, dict(REVIEW, reason=reason))
        self.assertEqual(self.a.pending, 1)
        self.a.sync(self.relay, self.ka)
        self.assertEqual(self.a.pending, 0)
