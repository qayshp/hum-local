import gc
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError as exc:
    raise SkipTest("Tk is not installed") from exc

from hum_local import coach, consolidated_viewer as viewer, history_viewer
from hum_local.consolidation import HistoryStore
from hum_local.consolidation_demo import pair
from test_consolidation import REVIEW, confirm, encoded, owner
from test_consolidation_inputs import report


class FamilyDatabaseWindowTests(TestCase):
    def setUp(self):
        gc.collect()
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.folder / "Family #1.sqlite"
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.errors = []
        self.root.report_callback_exception = lambda _, exc, tb: self.errors.append(exc)

    def load(self):
        with HistoryStore(self.path, create=True) as db:
            for name, raw in zip("AB", pair()):
                db.import_bytes(raw, kind="coach", installation=name)
            confirm(db)
            db.import_bytes(encoded(report(duration_ms=123.5)), kind="recovered", installation="realm")

    def wait(self, window):
        limit = monotonic() + 5
        while window.pending and monotonic() < limit:
            self.root.update()
            sleep(0.01)
        self.root.update()
        self.assertFalse(self.errors)
        self.assertIsNone(window.pending)
        return window

    def from_button(self, invoke):
        opened = []

        def create(root, path, **options):
            opened.append(window_type(root, path, **options))

        window_type = viewer.ConsolidatedViewer
        with (patch.object(viewer.filedialog, "askopenfilename", return_value=str(self.path)),
              patch.object(viewer, "ConsolidatedViewer", side_effect=create)):
            invoke()
        window, = opened
        return self.wait(window)

    def test_coach_picker_filters_receipts_and_refreshes_decisions_without_roster(self):
        self.load()
        before = self.path.read_bytes()
        app = coach.CoachWindow(self.root, demo=False, interactive=True, family_mode=True)
        with patch.object(viewer.filedialog, "askopenfilename", return_value=""):
            app.history_button.invoke()
        self.assertFalse(any(isinstance(w, tk.Toplevel) for w in self.root.winfo_children()))
        window = self.from_button(app.history_button.invoke)
        self.assertIsNotNone(window.review_button)
        self.assertEqual(window.badge["text"], "Review available")
        self.assertEqual(len(window.shown), 2)
        window.search.set("8%")
        self.root.update()
        self.assertEqual(len(window.shown), 1)
        self.assertIn("Processed time 15500 ms", window.detail.get("1.0", "end"))
        window.buttons["Recovered"].invoke()
        self.assertEqual(window.search.get(), "")
        self.assertEqual(window.table.item("0", "values")[2], "123.5 ms")
        self.assertIn("0 ms", window.detail.get("1.0", "end"))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.folder.iterdir()), [self.path])
        with HistoryStore(self.path) as db:
            snapshot = db.snapshot()
            receipt = next(s["receipts"][0] for s in snapshot["sessions"].values() if s["scores"])
            db.assign(receipt, None, review=REVIEW)
            db.assign(receipt, owner(snapshot), review=REVIEW)
        window.buttons["Sessions"].invoke()
        window.refresh_button.invoke()
        self.assertIn("Needs review", {row.values[1] for row in self.wait(window).shown})
        self.assertFalse(app.selected.get())

    def test_database_opens_separately_from_capture_timeline_and_roster(self):
        self.load()
        history = history_viewer.HistoryWindow(self.root, self.folder / "nonexistent.json")
        history.load_records([dict(person="Existing")], "Saved report")
        menus = {}
        for panel in self.root.winfo_children():
            for button in panel.winfo_children():
                if isinstance(button, ttk.Menubutton):
                    menus[button.cget("text")] = self.root.nametowidget(button.cget("menu"))
        for label in ("Add source", "Open source"):
            menu = menus[label]
            matches = [i for i in range(menu.index("end") + 1) if menu.type(i) == "command"
                       and "Consolidated" in menu.entrycget(i, "label")]
            if label == "Add source":
                self.assertFalse(matches)
            else:
                index, = matches
                window = self.from_button(lambda: menu.invoke(index))
                self.assertIsNone(window.review_button)
                self.assertEqual(window.badge["text"], "Read only")
                self.assertEqual(len(window.shown), 2)
        self.assertEqual(history.records, [dict(person="Existing")])
        self.assertEqual(history.loaded_sources, ())

    def test_empty_invalid_and_large_recovered_only_store(self):
        with HistoryStore(self.path, create=True):
            pass
        window = self.wait(viewer.ConsolidatedViewer(self.root, self.path))
        self.assertEqual(window.shown, [])
        data = report()
        data["records"] = [dict(data["records"][0], realm_row=i, source_line=i, person=f"Row {i}")
                           for i in range(1, viewer.PAGE_SIZE + 2)]
        with HistoryStore(self.path) as db:
            db.import_bytes(encoded(data), kind="recovered", installation="realm")
        window.reload()
        self.assertEqual(self.wait(window).section, "Recovered")
        self.assertEqual(len(window.shown), viewer.PAGE_SIZE)
        window.next_button.invoke()
        self.assertEqual(len(window.shown), 1)
        window.search.set("No results")
        self.assertEqual(window.shown, [])
        window.search.set("")
        self.assertEqual(window.page, 0)
        self.path.unlink()
        window.reload()
        self.assertFalse(self.wait(window).tables)
        self.assertFalse(self.path.exists())
        self.assertIn("Could not open", window.status.get())
        self.assertNotIn("Realm row", window.detail.get("1.0", "end"))

    def test_standalone_entry_and_close_during_load(self):
        self.load()
        windows = []

        def open_window(root, path):
            windows.append(window_type(root, path))

        window_type = viewer.ConsolidatedViewer
        with (patch.object(history_viewer.tk, "Tk", return_value=self.root),
              patch.object(self.root, "mainloop"),
              patch.object(viewer, "ConsolidatedViewer", side_effect=open_window) as show):
            history_viewer.main(["--consolidated", str(self.path)])
        show.assert_called_once_with(self.root, self.path)
        self.assertIsNone(windows[0].review_button)
        self.assertEqual(len(self.wait(windows[0]).shown), 2)
        with patch.object(viewer, "_read"):
            closing = viewer.ConsolidatedViewer(tk.Toplevel(self.root), self.path)
            self.assertIsNotNone(closing.pending)
            closing.root.destroy()
            self.assertIsNone(closing.pending)
        self.root.update()
        self.assertFalse(self.errors)
