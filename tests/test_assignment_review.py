"""Exercise the full-database correction flow with disposable synthetic inputs."""

from datetime import datetime, timedelta
import gc
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import tkinter as tk
except ImportError as exc:
    raise SkipTest("Tk is not installed") from exc

from hum_local import assignment_review as review, dashboard_demo
from hum_local.consolidated_viewer import ConsolidatedViewer
from hum_local.consolidation import HistoryStore
from hum_local.consolidation_demo import CLASSIC, pair
from test_consolidation import REVIEW, confirm, owner


def choose(combo, prefix):
    index, = [i for i, label in enumerate(combo["values"]) if label.startswith(prefix)]
    combo.current(index)
    combo.event_generate("<<ComboboxSelected>>")


class AssignmentReviewTests(TestCase):
    def setUp(self):
        gc.collect()
        self.path = Path(self.enterContext(TemporaryDirectory())) / "Demo #1.sqlite"
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.errors = []
        self.root.report_callback_exception = lambda _, exc, tb: self.errors.append(exc)

    def wait(self):
        deadline = monotonic() + 10
        while self.window.pending and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.root.update()
        self.assertIsNone(self.window.pending)
        self.assertFalse(self.errors)

    def load(self, *, dashboard=False):
        with HistoryStore(self.path, create=True) as db:
            dashboard_demo.populate(db)
        self.window = ConsolidatedViewer(tk.Toplevel(self.root), self.path,
                                         allow_review=True, dashboard=dashboard)
        self.wait()
        return self.window

    def open_review(self):
        self.window.review_button.invoke()
        self.root.update()
        self.assertFalse(self.errors)
        dialog, = [w for w in self.window.root.winfo_children() if isinstance(w, review.AssignmentDialog)]
        return dialog

    def fill(self, target):
        dialog = self.open_review()
        choose(dialog.person, target)
        dialog.reviewer.set(" Test reviewer ")
        dialog.reason.set(" Checked the synthetic recording ")
        dialog.permission.invoke()
        self.assertTrue(dialog.save.instate(["!disabled"]))
        return dialog

    def save(self, dialog):
        with patch.object(review.messagebox, "askyesno", return_value=True) as confirm_save:
            dialog.save.invoke()
        self.wait()
        confirm_save.assert_called_once()
        self.assertEqual(confirm_save.call_args.kwargs["default"], "no")
        return confirm_save.call_args.args[1]

    def test_cancel_and_decline_never_open_for_write_or_touch_the_database(self):
        window = self.load()
        before = self.path.read_bytes()
        for section in ("Recovered", "Live observations", "Sources"):
            window.buttons[section].invoke()
            self.assertTrue(window.review_button.instate(["disabled"]))
        window.buttons["Sessions"].invoke()
        window.search.set("absent")
        self.assertTrue(window.review_button.instate(["disabled"]))
        window.search.set("Needs review")
        with (patch.object(review, "HistoryStore") as writer,
              patch.object(review.messagebox, "askyesno", return_value=False) as ask):
            dialog = self.open_review()
            self.assertEqual(dialog.person.current(), -1)
            self.assertFalse(dialog.authorized.get())
            dialog.permission.invoke()
            dialog.reviewer.set(" ")
            dialog.reason.set("Synthetic trial")
            choose(dialog.person, "Robin")
            self.assertTrue(dialog.save.instate(["disabled"]))
            dialog.reviewer.set("Synthetic reviewer")
            dialog.reason.set(" ")
            self.assertTrue(dialog.save.instate(["disabled"]))
            dialog.reason.set("Synthetic trial")
            dialog.permission.invoke()
            self.assertTrue(dialog.save.instate(["disabled"]))
            dialog.save.invoke()
            ask.assert_not_called()
            dialog.permission.invoke()
            dialog.save.invoke()
            ask.assert_called_once()
            self.assertTrue(dialog.winfo_exists())
            dialog.cancel.invoke()
            self.assertFalse(self.open_review().authorized.get())
            writer.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertFalse(self.errors)

    def test_resolve_then_clear_preserves_prior_decisions_originals_and_dashboard_totals(self):
        window = self.load(dashboard=True)
        choose(window.dashboard.person, "Needs review")
        window.dashboard.open.invoke()
        row, = window.shown
        with HistoryStore(self.path, read_only=True) as db:
            before = db.snapshot()
            state, objects = db.collection()
        dialog = self.fill("Robin")
        self.assertEqual(dialog.evidence.get("1.0", "end").count("Active ·"), 2)
        summary = self.save(dialog)
        for item in ("Needs review", "Robin", row.record_id, "Test reviewer", "to supersede · 2"):
            self.assertIn(item, summary)
        self.assertIn("Decision saved", window.note["text"])
        self.assertEqual(len(window.shown), 12)
        self.assertIn(row.record_id, window.detail.get("1.0", "end"))
        with HistoryStore(self.path, read_only=True) as db:
            after = db.snapshot()
            entry, = [r for k, r in after["decisions"].items() if k not in before["decisions"]]
        self.assertEqual(entry["review"]["by"], "Test reviewer")
        self.assertEqual(entry["review"]["reason"], "Checked the synthetic recording")
        self.assertIn(entry["review"]["at"], summary)
        self.assertIn(entry["review"]["reason"], summary)
        self.assertEqual(datetime.fromisoformat(entry["review"]["at"]).utcoffset(), timedelta(0))
        self.assertEqual(entry["replaces"], [k for k, r in before["decisions"].items()
                                              if r.get("receipt") == entry["receipt"]])
        self.assertIn("Robin", after["people"][after["sessions"][row.record_id]["person"]]["names"].values())
        window.toggle.invoke()
        self.assertEqual(len(window.dashboard.records), 12)
        choose(window.dashboard.person, "Robin")
        self.assertEqual(len(window.dashboard.records), 6)
        window.toggle.invoke()
        dialog = self.fill("Unassigned")
        history = dialog.evidence.get("1.0", "end")
        self.assertEqual(history.count("Superseded ·"), 2)
        self.assertEqual(history.count("Active ·"), 1)
        self.assertIn("Test reviewer", history)
        self.assertFalse(any(label.startswith("Robin") for label in dialog.person["values"]))
        self.save(dialog)
        with HistoryStore(self.path, read_only=True) as db:
            updated, preserved = db.collection()
            snapshot = db.snapshot()
            db.export(self.path.with_suffix(".zip"))
        self.assertEqual(preserved, objects)
        self.assertEqual(updated["decisions"][:-2], state["decisions"])
        self.assertEqual(updated["decisions"][-1]["replaces"], [entry["id"]])
        self.assertEqual(updated["decisions"][-1]["person"], None)
        self.assertEqual(snapshot["sessions"][row.record_id]["attribution"], "unassigned")
        for field in before.keys() - {"sessions", "decisions"}:
            self.assertEqual(snapshot[field], before[field])
        for key, session in before["sessions"].items():
            expected = dict(session, attribution="unassigned", person=None) if key == row.record_id else session
            self.assertEqual(snapshot["sessions"][key], expected)
        with HistoryStore(self.path.with_name("replayed.sqlite"), create=True) as db:
            db.restore(self.path.with_suffix(".zip"))
            self.assertEqual(db.snapshot(), snapshot)

    def test_new_decision_while_confirming_is_kept_without_automatic_retry(self):
        window = self.load()
        window.search.set("Unknown")
        dialog = self.fill("Unassigned")
        with HistoryStore(self.path) as db:
            def concurrent_change(*args, **kwargs):
                db.assign(dialog.session.receipt, next(iter(db.snapshot()["people"])), review=REVIEW)
                return True

            count = len(db.snapshot()["decisions"])
            with (patch.object(review.messagebox, "askyesno", side_effect=concurrent_change),
                  patch.object(review.messagebox, "showerror") as error):
                dialog.save.invoke()
            self.wait()
            error.assert_called_once()
            self.assertIn("changed", error.call_args.args[1].lower())
            snapshot = db.snapshot()
            self.assertEqual(len(snapshot["decisions"]), count + 1)
            self.assertEqual(snapshot["sessions"][dialog.key]["attribution"], "assigned")
        self.assertFalse(dialog.winfo_exists())
        self.assertEqual(window.search.get(), "")
        self.assertFalse(any(r.values[1] == "Unknown" for r in window.shown))

    def test_only_explicit_unassignment_available_without_profiles(self):
        with HistoryStore(self.path, create=True) as db:
            db.import_bytes(CLASSIC, kind="frame", installation="Synthetic", handle="Blue")
        self.window = ConsolidatedViewer(tk.Toplevel(self.root), self.path, allow_review=True)
        self.wait()
        dialog = self.fill("Unassigned")
        self.assertEqual(tuple(dialog.person["values"]), ("Unassigned",))
        self.save(dialog)
        dialog = self.open_review()
        self.assertTrue(dialog.person.instate(["disabled"]))
        self.assertTrue(dialog.save.instate(["disabled"]))
        self.assertIn("No other profiles available", dialog.person.get())
        dialog.cancel.invoke()

    def test_conflicting_receipts_same_names_and_unrelated_same_time_session(self):
        with HistoryStore(self.path, create=True) as db:
            for name, raw in zip("AB", pair()):
                db.import_bytes(raw, installation=name, kind="coach")
            confirm(db)
            view = db.snapshot()
            short, scored = sorted(view["sessions"].values(), key=lambda r: r["motor_ms"])
            first, second = scored["receipts"]
            old = db.assign(first, None, review=REVIEW)
            a = db.assign(first, owner(view), review=REVIEW, replaces=[old])
            b = db.assign(second, None, review=REVIEW)
            db.assign(short["receipts"][0], None, review=REVIEW)
        self.window = ConsolidatedViewer(tk.Toplevel(self.root), self.path, allow_review=True)
        self.wait()
        self.window.search.set("Needs review")
        dialog = self.open_review()
        self.assertEqual(set(dialog.session.active), {a, b})
        self.assertIn("Original · B", dialog.evidence.get("1.0", "end"))
        self.assertEqual(sum(v.startswith("Sam") for v in dialog.person["values"]), 2)
        other, = view["people"].keys() - {owner(view)}
        dialog.person.current(dialog.options.index(other))
        dialog.reviewer.set("Reviewer")
        dialog.reason.set("Same name, other synthetic profile")
        dialog.permission.invoke()
        self.assertIn(other, self.save(dialog))
        with HistoryStore(self.path, read_only=True) as db:
            after = db.snapshot()
            decision = db.collection()[0]["decisions"][-1]
        self.assertEqual(set(decision["replaces"]), {a, b})
        self.assertEqual(decision["person"], other)
        short, scored = sorted(after["sessions"].values(), key=lambda r: r["motor_ms"])
        self.assertEqual(short["attribution"], "unassigned")
        self.assertEqual(scored["person"], other)
