"""Exercise the scoped Tk controls without opening a household database."""

from datetime import date
import gc
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import Mock

try:
    import tkinter as tk
except ImportError as exc:
    raise SkipTest("Tk is not installed") from exc

from hum_local.dashboard import Dataset, Record
from hum_local.legacy_history import ZONES
from hum_local.scoped_view import ScopedViewer


def choose(combo, index):
    combo.current(index)
    combo.event_generate("<<ComboboxSelected>>")


class ScopedWindowTests(TestCase):
    def setUp(self):
        gc.collect()
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.errors = []
        self.root.report_callback_exception = lambda _, exc, tb: self.errors.append(exc)
        self.short = Record("a", None, "one", "brush-1", 500, {})
        self.long = Record("b", date(2026, 11, 23), "two", "brush-2", 16000, {ZONES[0]: 0}, 8)
        self.both = Dataset([self.short, self.long], {"one": "Person 1", "two": "Person 2"},
                            {"brush-1": "Brush 1", "brush-2": "Brush 2"})
        self.first = Dataset([self.short], {"one": "Person 1"}, {"brush-1": "Brush 1"})

    def tearDown(self):
        self.root.update()
        self.assertFalse(self.errors)

    def test_filtered_details_and_refresh_under_a_smaller_grant(self):
        fetch = Mock(side_effect=[self.both, self.first])
        window = ScopedViewer(self.root, fetch)
        self.root.update()
        pane = window.pane
        self.assertIn("Read only", window.status.get())
        self.assertEqual(list(pane.buttons), ["Sessions"])
        choose(pane.person, 2)
        choose(pane.brush, 2)
        self.assertEqual(pane.records, [self.long])
        pane.open.invoke()
        text = window.detail.get("1.0", "end")
        self.assertIn("Person 2", text)
        self.assertNotIn("Person 1", text)
        self.assertIn("Coverage 8.0%", text)
        self.assertIn("0.00 s", text)
        self.assertIn("—", text)
        self.assertEqual(str(window.detail["state"]), "disabled")
        window.back.invoke()
        self.assertIsNone(window.detail)
        self.assertEqual(pane.records, [self.long])
        pane.open.invoke()
        detail = window.detail
        window.refresh_button.invoke()
        self.assertEqual(fetch.call_count, 2)
        self.assertFalse(detail.winfo_exists() or pane.winfo_exists())
        self.assertIsNone(window.detail)
        pane = window.pane
        self.assertEqual(pane.person["values"], ("All people", "Person 1"))
        self.assertEqual(pane.brush["values"], ("All brushes", "Brush 1"))
        self.assertNotIn("2026-11", pane.period["values"])
        self.assertFalse(pane.weekly.get_children())
        self.assertEqual([v["text"] for v, _ in pane.metrics], ["1", "0 / 1", "0.50 s", "—"])
        pane.open.invoke()
        text = window.detail.get("1.0", "end")
        self.assertIn("No estimate available", text)
        self.assertNotIn("Person 2", text)
        self.assertNotIn("8.0%", text)

    def test_clear_before_fetch_and_hide_denial_without_showing_stale_records(self):
        window = ScopedViewer(self.root, lambda: self.both)
        pane = window.pane
        pane.open.invoke()
        detail = window.detail
        observed = []

        def denied():
            observed.append((pane.winfo_exists(), detail.winfo_exists(), window.body.winfo_children()))
            raise PermissionError("sensitive denial reason")

        window.fetch = denied
        self.assertFalse(window.refresh())
        self.assertEqual(observed, [(0, 0, [])])
        self.assertIsNone(window.pane)
        self.assertIsNone(window.detail)
        self.assertFalse(window.body.winfo_children())
        self.assertIn("unavailable", window.status.get())
        self.assertNotIn("sensitive", window.status.get())
        window.fetch = lambda: self.first
        self.assertTrue(window.refresh())
        self.assertEqual(window.pane.records, [self.short])

    def test_empty_grant_view_and_unreferenced_labels(self):
        window = ScopedViewer(self.root, lambda: Dataset([], {}, {}))
        pane = window.pane
        self.assertEqual(list(pane.buttons), ["Sessions"])
        self.assertTrue(pane.open.instate(["disabled"]))
        self.assertFalse(pane.by_person.get_children())
        self.assertEqual(pane.metrics[0][0]["text"], "0")
        for data in (Dataset([], {"lost": "Person 2"}, {}), Dataset([], {}, {"extra": "Brush 2"})):
            window.fetch = lambda: data
            self.assertFalse(window.refresh())
            self.assertIsNone(window.pane)
            self.assertFalse(window.body.winfo_children())

    def test_relay_snapshot_then_narrow_and_revoke_without_replacing_the_key(self):
        try:
            import cryptography
        except ImportError:
            self.skipTest("Install the recovery-drill extra")
        from hum_local import sync_lab as lab
        from hum_local.scoped_dashboard import decode
        from hum_local.sync_permissions import ScopedRelay, populate, read

        folder = Path(self.enterContext(TemporaryDirectory()))
        keys = {}
        relay = self.enterContext(ScopedRelay(folder / "relay", keys, folder / "policy", create=True))
        a = self.enterContext(lab.Client(folder / "a", "A"))
        b = self.enterContext(lab.Client(folder / "b", "B"))
        ids = populate(relay, a, b)
        key = keys["B"]
        window = ScopedViewer(self.root, lambda: decode(read(b, relay, key, "dashboard")))
        self.assertEqual(len(window.pane.records), 2)
        window.pane.open.invoke()
        self.assertIn("Coverage 8.0%", window.detail.get("1.0", "end"))
        relay.restrict("B", {lab.PERSON})
        self.assertTrue(window.refresh())
        pane = window.pane
        self.assertEqual([r.key for r in pane.records], [ids[500]])
        self.assertEqual(len(pane.person["values"]), 2)
        self.assertEqual(len(pane.brush["values"]), 2)
        self.assertEqual(len(pane.by_person.get_children()), 1)
        self.assertEqual(len(pane.surfaces.get_children()), 16)
        self.assertEqual({pane.surfaces.item(k, "values")[3] for k in pane.surfaces.get_children()},
                         {"0/1"})
        pane.open.invoke()
        self.assertIn("No estimate available", window.detail.get("1.0", "end"))
        relay.revoke("B")
        self.assertFalse(window.refresh())
        self.assertIsNone(window.pane)
        self.assertIsNone(window.detail)
        self.assertFalse(window.body.winfo_children())
