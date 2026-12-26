"""Drive confirmed and canceled corrections against the synthetic client journal."""

import gc
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
    import tkinter as tk
except ImportError as exc:
    raise SkipTest("Tk and the recovery-drill extra are required") from exc

from hum_local import assignment_review as review
from hum_local.consolidated_viewer import ConsolidatedViewer
from hum_local.sync_coach import ReviewDemo, _open_scored
from hum_local.sync_lab import Client
from hum_local.sync_peer import REVIEW
from hum_local.sync_permissions import ScopedRelay, populate


class ReviewWindowTests(TestCase):
    def setUp(self):
        gc.collect()
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.relay = self.enterContext(ScopedRelay(self.folder / "relay", {}, self.folder / "policy", create=True))
        self.a, self.b = [self.enterContext(Client(self.folder / p, p)) for p in ("A", "B")]
        ids = populate(self.relay, self.a, self.b)
        self.sid = ids[16000]
        view = self.a.snapshot()
        self.other = view["sessions"][ids[500]]["person"]
        self.owner = view["sessions"][self.sid]["person"]
        self.a.opt_in(False)
        self.b.opt_in(False)
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda _, exc, tb: self.errors.append(exc)
        self.error = self.enterContext(patch.object(review.messagebox, "showerror"))

    def tearDown(self):
        self.root.update()
        self.assertFalse(self.errors)

    def fill(self, person):
        self.root.update()
        dialog, = [w for w in self.root.winfo_children() if isinstance(w, review.AssignmentDialog)]
        dialog.person.current(dialog.options.index(person))
        dialog.person.event_generate("<<ComboboxSelected>>")
        dialog.reviewer.set("Fixture reviewer")
        dialog.reason.set("Confirmed from synthetic evidence")
        self.assertTrue(dialog.save.instate(["disabled"]))
        dialog.permission.invoke()
        return dialog

    def save(self, dialog, *, answer=True):
        with patch.object(review.messagebox, "askyesno", return_value=answer) as ask:
            dialog.save.invoke()
            self.root.update()
        ask.assert_called_once()
        self.assertIn("next sync", ask.call_args.args[1])

    def test_no_implicit_link_to_a_file_or_write_on_decline_or_stale_snapshot(self):
        with self.assertRaises(ValueError):
            ConsolidatedViewer(self.root, self.folder / "not-a-client", journal=self.a)
        before = self.a._read()
        window = ConsolidatedViewer(self.root, journal=self.a, allow_review=True)
        _open_scored(window)
        dialog = self.fill(None)
        self.save(dialog, answer=False)
        dialog.cancel.invoke()
        self.assertEqual(self.a._read(), before)
        _open_scored(window)
        stale = self.fill(None)
        self.a.assign(self.a.snapshot()["sessions"][self.sid]["receipts"][0], self.other, REVIEW)
        expected = self.a._read()
        self.save(stale)
        self.error.assert_called_once()
        self.assertIn("History changed", self.error.call_args.args[1])
        self.assertEqual(self.a._read(), expected)
        self.assertEqual(self.relay._read()[1], 4)

    def test_offline_reviews_conflict_and_resolve_in_the_demo(self):
        app = ReviewDemo(self.root, self.relay, self.a, self.b, self.folder)
        win = app.viewer
        app.backup.invoke()
        self.assertIn("Verified", app.message["text"])
        before = win.dashboard.status["text"]
        self.assertIn("Pending 0", before)
        self.assertIn("Backup verified", before)
        app.review.invoke()
        self.save(self.fill(self.other))
        self.assertNotEqual(before, win.journal_note["text"])
        self.assertIn("Pending 1", win.journal_note["text"])
        self.assertIn("Backup stale", win.journal_note["text"])
        app.backup.invoke()
        self.assertIn("Backup verified", win.journal_note["text"])
        self.assertEqual((self.a.pending, self.b.pending), (1, 0))
        app.choice.set("B")
        app.switch()
        self.assertIn("Backup unknown", win.dashboard.status["text"])
        app.review.invoke()
        self.save(self.fill(None))
        self.assertEqual((self.a.pending, self.b.pending), (1, 1))
        self.assertEqual(self.relay._read()[1], 4)
        app.sync.invoke()
        self.assertIn("Needs review 1", app.message["text"])
        self.assertEqual((self.a.pending, self.b.pending), (0, 0))
        self.assertIn("Pending 0", win.dashboard.status["text"])
        self.assertRegex(win.dashboard.status["text"], r"Last sync \d{4}-\d\d-\d\d .*Z")
        self.assertEqual(self.a.snapshot(), self.b.snapshot())
        app.choice.set("A")
        app.switch()
        self.assertIn("Backup stale", win.dashboard.status["text"])
        active = win.reviews[2][self.sid].active
        self.assertEqual(len(active), 2)
        app.review.invoke()
        self.save(self.fill(self.owner))
        self.assertIn("Correction queued", app.message["text"])
        self.assertEqual(self.b.snapshot()["sessions"][self.sid]["attribution"], "review")
        app.sync.invoke()
        self.assertIn("Needs review 0", app.message["text"])
        self.assertEqual(self.a.snapshot(), self.b.snapshot())
        self.assertEqual(self.a.snapshot()["sessions"][self.sid]["person"], self.owner)
        current, = win.reviews[2][self.sid].active
        self.assertEqual(set(self.a.snapshot()["decisions"][current]["replaces"]), set(active))
        self.assertEqual(self.relay._read()[1], 7)
        for client in (self.a, self.b):
            self.assertFalse(client._read()[2])
        self.error.assert_not_called()

    def test_refused_sync_keeps_pending_decision_and_disables_exchange(self):
        app = ReviewDemo(self.root, self.relay, self.a, self.b, self.folder)
        app.review.invoke()
        self.save(self.fill(None))
        self.relay.revoke("A")
        app.sync.invoke()
        self.assertIn("incomplete", app.message["text"])
        self.assertIn("attempt failed", app.viewer.dashboard.status["text"])
        self.assertEqual(self.a.pending, 1)
        self.assertEqual(self.relay._read()[1], 4)
        self.assertFalse(self.a._read()[2])
        self.assertNotEqual(self.a.snapshot(), self.b.snapshot())

    def test_commit_without_a_reply_does_not_claim_the_edit_is_private(self):
        app = ReviewDemo(self.root, self.relay, self.a, self.b, self.folder)
        app.review.invoke()
        self.save(self.fill(None))
        exchange = self.relay.exchange

        def drop_after_commit(phone, token):
            exchange(phone, token)
            raise OSError("Synthetic disconnect after commit")

        with patch.object(self.relay, "exchange", drop_after_commit):
            app.sync.invoke()
        self.assertIn("may already be shared", app.message["text"])
        self.assertFalse(self.a._read()[2])
        self.assertEqual((self.a.pending, self.relay._read()[1]), (1, 5))
        app.sync.invoke()
        self.assertEqual((self.a.pending, self.relay._read()[1]), (0, 5))
        self.assertEqual(self.a.snapshot(), self.b.snapshot())
