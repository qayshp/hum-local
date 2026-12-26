"""Queue reviewed assignments without a Tk dependency or a second writable copy."""

from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local.consolidation import HistoryStore
from hum_local.sync_lab import Client
from hum_local.sync_permissions import ScopedRelay, populate


REVIEW = dict(by="Synthetic reviewer", at="2026-12-26T13:00:00Z", reason="Fixture correction")


class JournalReviewTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.keys = {}
        self.relay = self.enterContext(ScopedRelay(self.root / "relay", self.keys,
                                                   self.root / "policy", create=True))
        self.a = self.enterContext(Client(self.root / "a", "A"))
        self.b = self.enterContext(Client(self.root / "b", "B"))
        ids = populate(self.relay, self.a, self.b)
        self.before = self.a.snapshot()
        self.revision = HistoryStore.revision(self.before)
        self.sid = ids[16000]
        scored = self.before["sessions"][self.sid]
        self.left, self.right = scored["receipts"]
        self.owner = scored["person"]
        self.other = self.before["sessions"][ids[500]]["person"]

    def test_offline_edits_survive_restart_lost_replies_and_explicit_resolution(self):
        for client in self.a, self.b:
            client.opt_in(False)
        clear = dict(REVIEW, by="Second reviewer", reason="Clear assignment")
        first = self.a.review_assignment(self.left, self.other, review=REVIEW, replaces=(),
                                         expected_revision=self.revision)
        second = self.b.review_assignment(self.right, None, review=clear, replaces=(),
                                          expected_revision=self.revision)
        self.assertEqual(self.relay._read()[1], 4)
        self.assertEqual((self.a.pending, self.b.pending), (1, 1))
        self.b.db.close()
        with Client(self.root / "b", "B") as b:
            self.assertEqual(b.snapshot()["decisions"][second]["review"], clear)
            with self.assertRaises(PermissionError):
                b.request(self.keys["B"])
            b.opt_in(True)
            for _ in range(2):
                self.relay.exchange("B", b.request(self.keys["B"]))  # Lose both replies.
            self.assertEqual(self.relay._read()[1], 5)
            self.assertEqual(b.pending, 1)
            self.a.opt_in(True)
            self.a.sync(self.relay, self.keys["A"])
            b.sync(self.relay, self.keys["B"])
            disputed = b.snapshot()
            self.assertEqual(disputed, self.a.snapshot())
            self.assertEqual(disputed["sessions"][self.sid]["attribution"], "review")
            self.assertEqual(disputed["decisions"][first]["review"], REVIEW)
            self.assertEqual(disputed["decisions"][second]["review"], clear)
            revision = HistoryStore.revision(disputed)
            unrelated = next(iter(self.before["decisions"]))
            for parents in [(), (first,), (second, second), (first, unrelated), (first, second, unrelated)]:
                with self.subTest(parents=len(parents)), self.assertRaisesRegex(ValueError, "active"):
                    b.review_assignment(self.left, self.owner, review=REVIEW, replaces=parents,
                                        expected_revision=revision)
            self.assertEqual(b.pending, 0)
            resolved = b.review_assignment(self.left, self.owner, review=REVIEW, replaces=[second, first],
                                           expected_revision=revision)
            b.sync(self.relay, self.keys["B"])
            self.a.sync(self.relay, self.keys["A"])
            final = b.snapshot()
            self.assertEqual(final, self.a.snapshot())
            self.assertEqual(final["sessions"], self.before["sessions"])
            self.assertEqual(final["receipts"], self.before["receipts"])
            self.assertEqual(final["decisions"][resolved]["replaces"], [second, first])
            self.assertEqual(set(final["decisions"]) - self.before["decisions"].keys(),
                             {first, second, resolved})
            self.assertEqual((self.a.pending, b.pending, self.relay._read()[1]), (0, 0, 7))

    def test_second_review_while_first_is_in_flight_remains_pending(self):
        key = self.keys["A"]
        first = self.a.review_assignment(self.left, None, review=REVIEW, replaces=(),
                                         expected_revision=self.revision)
        reply = self.relay.exchange("A", self.a.request(key))
        revision = HistoryStore.revision(self.a.snapshot())
        second = self.a.review_assignment(self.right, self.other, review=REVIEW, replaces=[first],
                                          expected_revision=revision)
        self.a.accept(key, reply)
        events, cursor, _ = self.a._read()
        self.assertEqual([e["id"] for e in events[cursor:]], [second])
        self.assertEqual(self.a.snapshot()["sessions"][self.sid]["person"], self.other)
        with self.assertRaisesRegex(ValueError, "active"):
            self.a.review_assignment(self.left, None, review=REVIEW, replaces=[first, second],
                                     expected_revision=HistoryStore.revision(self.a.snapshot()))
        self.a.sync(self.relay, key)
        self.b.sync(self.relay, self.keys["B"])
        self.assertEqual(self.a.snapshot(), self.b.snapshot())
        self.assertEqual(self.b.snapshot()["decisions"][second]["replaces"], [first])
        self.assertEqual((self.a.pending, self.relay._read()[1]), (0, 6))

    def test_stale_review_and_invalid_choices_leave_the_log_unchanged(self):
        valid = dict(receipt=self.left, person=None, review=REVIEW, replaces=(), expected_revision=self.revision)
        before = self.a._read()
        for bad in (dict(receipt=self.sid), dict(person=self.sid), dict(person=self.owner),
                    dict(expected_revision=None), dict(review=dict(REVIEW, reason=" ")), dict(replaces=None)):
            with self.subTest(field=list(bad)), self.assertRaises(ValueError):
                self.a.review_assignment(**(valid | bad))
            self.assertEqual(self.a._read(), before)
        with Client(self.root / "a", "A") as another:
            decision = another.review_assignment(**valid)
            current = another._read()
        with self.assertRaisesRegex(ValueError, "History changed"):
            self.a.review_assignment(**valid)
        with self.assertRaisesRegex(ValueError, "different assignment"):
            self.a.review_assignment(self.left, None, review=REVIEW, replaces=[decision],
                                     expected_revision=HistoryStore.revision(self.a.snapshot()))
        self.assertEqual(self.a._read(), current)

    def test_compare_and_save_share_writer_reservation_and_rollback(self):
        other = sqlite3.connect(self.root / "a", timeout=0)
        self.addCleanup(other.close)
        before = self.a._read()
        revision = HistoryStore.revision

        def compare(view):
            with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                other.execute("BEGIN IMMEDIATE")
            return revision(view)

        self.a.db.execute("CREATE TEMP TRIGGER stop BEFORE UPDATE ON lab "
                          "BEGIN SELECT RAISE(ABORT, 'Simulated write failure'); END")
        with (patch.object(HistoryStore, "revision", side_effect=compare) as check,
              self.assertRaisesRegex(sqlite3.IntegrityError, "Simulated")):
            self.a.review_assignment(self.left, None, review=REVIEW, replaces=(),
                                     expected_revision=self.revision)
        check.assert_called_once()
        self.assertEqual(self.a._read(), before)
        other.execute("BEGIN IMMEDIATE")
        other.rollback()
