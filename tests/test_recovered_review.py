"""Lose a never-synced correction, recover it and resolve a competing review."""

from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import dashboard, sync_lab as lab, sync_recovery
from hum_local.consolidation import HistoryStore
from hum_local.sync_evidence import checkpoint
from hum_local.sync_permissions import ScopedRelay, populate
from hum_local.sync_status import ClientStatus


def review(client, view, receipt, person, reason, replaces=()):
    return client.review_assignment(
        receipt, person, expected_revision=HistoryStore.revision(view), replaces=replaces,
        review=dict(by=f"Fictional reviewer {client.phone}", at="2026-12-26T12:00:00Z", reason=reason))


class RecoveredReviewTests(TestCase):
    def assert_converged(self, a, b, revision, expected_person):
        proof = checkpoint(a)
        self.assertEqual(proof, checkpoint(b))
        self.assertEqual((proof["revision"], proof["pending"], proof["decisions"]),
                         (revision, 0, revision - 2))
        self.assertEqual((proof["motor_ms"], proof["receipts"], proof["scores"]), ([500, 16000], 3, [8]))
        self.assertEqual(proof["conflicts"], int(expected_person == "review"))
        data = dashboard.sessions(a.snapshot())
        scored, = [r for r in data.records if r.times]
        self.assertEqual((scored.person, scored.duration_ms), (expected_person, 16000))
        self.assertEqual(sorted(scored.times.values()), [0] * 14 + [2500, 3500])

    def test_replace_offline_reviewer_after_another_client_clears_the_session(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        archive, recovery_key = root / "pending", root / "key"
        sync_recovery.keygen(recovery_key)
        relay = self.enterContext(ScopedRelay(root / "relay", {}, root / "policy", create=True))
        b = self.enterContext(lab.Client(root / "b", "B"))
        with TemporaryDirectory(dir=root) as lost, lab.Client(Path(lost) / "a", "A") as a:
            ids = populate(relay, a, b)
            initial = a.snapshot()
            scored = initial["sessions"][ids[16000]]
            left, right = scored["receipts"]
            first, second = initial["sessions"][ids[500]]["person"], scored["person"]
            self.assert_converged(a, b, 4, second)
            old, peer = relay.keys["A"], relay.keys["B"]
            old_request = a.request(old)  # No edits yet. Retain only to test revocation.
            a.opt_in(False)
            b.opt_in(False)
            move = review(a, initial, left, first, "Move to the first person")
            with self.assertRaises(PermissionError):
                a.request(old)
            before = checkpoint(a)
            self.assertEqual((before["revision"], before["pending"]), (4, 1))
            self.assertEqual(a.snapshot()["sessions"][ids[16000]]["person"], first)
            status = ClientStatus()
            status.backup(a, archive, recovery_key)
            self.assertIn("Backup verified", status.describe(a))
        self.assertFalse(Path(lost).exists())
        relay.revoke("A")
        with self.assertRaises(PermissionError):
            relay.exchange("A", old_request)

        clear = review(b, initial, right, None, "Clear this assignment")
        self.assertEqual(relay._read()[1], 4)
        with self.assertRaises(PermissionError):
            b.request(peer)
        b.opt_in(True)
        b.sync(relay, peer)
        self.assertEqual((relay._read()[1], b.pending), (5, 0))
        self.assertEqual(checkpoint(b)["attribution"], "unassigned")

        fresh = relay.reenroll("A", household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                               expires=int(time.time()) + 600)
        destination = root / "replacement"
        with self.assertRaises(PermissionError):
            relay.exchange("A", old_request)
        with self.assertRaises(PermissionError):
            relay.provision("A", old, archive, destination, recovery_key)
        self.assertFalse(destination.exists())
        relay.provision("A", fresh, archive, destination, recovery_key)
        a = self.enterContext(lab.Client(destination, "A"))
        self.assertEqual(checkpoint(a), before)
        self.assertEqual(relay._read()[1], 5)
        with self.assertRaises(PermissionError):
            a.request(fresh)
        status = ClientStatus()
        self.assertIn("Pending 1 · Last sync unknown · Backup unknown", status.describe(a))
        status.backup(a, root / "restored", recovery_key)
        a.opt_in(True)
        exchange = relay.exchange

        def miss_reply(phone, token):
            exchange(phone, token)
            raise ConnectionError("Synthetic reply loss")

        with patch.object(relay, "exchange", side_effect=miss_reply), self.assertRaises(ConnectionError):
            status.sync(a, relay, fresh)
        self.assertEqual(checkpoint(a), before)
        self.assertIn("Pending 1 · Last sync unknown (attempt failed) · Backup verified",
                      status.describe(a))
        committed, revision, _ = relay._read()
        self.assertEqual(revision, 6)
        self.assertEqual([(e["phone"], e["id"], e["base"]) for e in committed[4:]],
                         [("B", clear, 4), ("A", move, 4)])
        status.sync(a, relay, fresh)
        self.assertEqual(relay._read()[0], committed)
        self.assertRegex(status.describe(a), r"Pending 0 · Last sync [0-9 :\-]+Z · Backup stale")
        b.sync(relay, peer)
        self.assert_converged(a, b, 6, "review")

        conflict = a.snapshot()
        with self.assertRaisesRegex(ValueError, "active"):
            review(a, conflict, left, second, "Missed the other decision", [move])
        self.assertEqual(a.pending, 0)
        resolved = review(a, conflict, left, second, "Restore original assignment", [clear, move])
        status.sync(a, relay, fresh)
        b.sync(relay, peer)
        self.assert_converged(a, b, 7, second)
        final = a.snapshot()
        for field in ("sources", "receipts", "sessions"):
            self.assertEqual(final[field], initial[field])
        self.assertEqual(final["decisions"].keys(), initial["decisions"].keys() | {move, clear, resolved})
        self.assertCountEqual(final["decisions"][resolved]["replaces"], [move, clear])
        status.backup(a, root / "resolved", recovery_key)
        self.assertIn("Backup verified", status.describe(a))
