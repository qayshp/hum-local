"""Drive the actual Family Coach / history Tk controls using disposable Phase 2 inputs."""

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

from hum_local import coach, consolidated_viewer as viewer, dashboard_demo
from hum_local.consolidation import HistoryStore
from hum_local.legacy_history import ZONES


def values(table):
    return [table.item(key, "values") for key in table.get_children()]


def choose(combo, prefix):
    index, = [i for i, label in enumerate(combo.cget("values")) if label.startswith(prefix)]
    combo.current(index)
    combo.event_generate("<<ComboboxSelected>>")


class DashboardWindowTests(TestCase):
    def setUp(self):
        gc.collect()
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.folder / "Synthetic #1.sqlite"
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.errors = []
        self.root.report_callback_exception = lambda _, exc, tb: self.errors.append(exc)

    def wait(self, window):
        deadline = monotonic() + 10
        while window.pending and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.root.update()
        self.assertIsNone(window.pending)
        self.assertFalse(self.errors)
        return window.dashboard

    def load(self):
        with HistoryStore(self.path, create=True) as store:
            dashboard_demo.populate(store)
        return self.path.read_bytes()

    def test_coach_open_filter_by_person_brush_and_period_then_inspect_original_rows(self):
        before = self.load()
        coach_window = coach.CoachWindow(self.root, demo=False, interactive=True, family_mode=True)
        opened = []
        real_viewer = viewer.ConsolidatedViewer
        with (patch.object(viewer.filedialog, "askopenfilename", return_value=str(self.path)),
              patch.object(viewer, "ConsolidatedViewer",
                           side_effect=lambda *a, **kw: opened.append(real_viewer(*a, **kw)))):
            coach_window.history_button.invoke()
        window, = opened
        self.wait(window)
        window.search.set("Unassigned")
        window.toggle.invoke()
        pane = self.wait(window)
        self.assertEqual([v["text"] for v, _ in pane.metrics], ["12", "8 / 12", "102.67 s", "65.4%"])
        self.assertIn("Android 2.27.0 ARM64", pane.provenance["text"])
        self.assertIn("Undated 1", pane.range["text"])
        self.assertEqual(pane.status["text"].count("unknown"), 3)
        pane.set_status("This session · Pending 2 · Last sync unknown · Backup verified")
        self.assertIn("Pending 2", pane.status["text"])
        people = {r[0].split(" · ")[0]: r[1] for r in values(pane.by_person)}
        self.assertEqual(people, {"Alexis": "4", "Robin": "5", "Unknown": "1", "Unassigned": "1",
                                  "Needs review": "1"})
        choose(pane.person, "Robin")
        choose(pane.brush, "Coral")
        self.assertEqual(len(pane.records), 3)
        choose(pane.period, "Latest 7")
        self.assertEqual(len(pane.records), 1)
        self.assertIn("Period ends 2026-11-25", pane.range["text"])
        self.assertEqual(values(pane.weekly)[0][:3], ("2026-11-23", "1", "1/1"))
        self.assertEqual(values(pane.weekly)[0][4], "81.0%  (1/1)")
        pane.open.invoke()
        self.wait(window)
        self.assertEqual(window.search.get(), "")
        only, = window.shown
        self.assertEqual(only.record_id, pane.records[0].key)
        self.assertIn("Tablet / Coral", window.detail.get("1.0", "end"))
        window.toggle.invoke()
        self.assertEqual(len(pane.records), 1)
        choose(pane.person, "Alexis")
        self.assertFalse(pane.records)
        self.assertTrue(pane.open.instate(["disabled"]))
        self.assertFalse(values(pane.weekly))
        pane.reset.invoke()
        self.assertIn("Backup verified", pane.status["text"])
        choose(pane.person, "Needs review")
        pane.open.invoke()
        self.assertEqual(len(window.shown), 1)
        self.assertEqual(window.shown[0].values[1], "Needs review")
        self.assertEqual(window.detail.get("1.0", "end").count("Decision ·"), 2)
        window.clear_selection.invoke()
        self.assertEqual(len(window.shown), 12)
        self.assertFalse(self.errors)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.folder.iterdir()), [self.path])

    def test_trends_surface_membership_missing_measured_zero_and_source_switch(self):
        before = self.load()
        window = viewer.ConsolidatedViewer(tk.Toplevel(self.root), self.path, dashboard=True)
        pane = self.wait(window)
        self.assertEqual([r[1] for r in values(pane.weekly)], ["2", "3", "3", "3"])
        choose(pane.period, "2026-11")
        self.assertEqual(len(pane.records), 11)
        choose(pane.period, "Undated")
        self.assertEqual(len(pane.records), 1)
        self.assertFalse(values(pane.weekly))
        self.assertEqual(pane.metrics[3][0]["text"], "—")
        pane.buttons["Recovered"].invoke()
        if self.root.tk.call("tk", "windowingsystem") == "aqua":
            self.assertEqual(pane.buttons["Recovered"]["text"], "✓ Recovered reports")
            self.assertEqual(pane.buttons["Sessions"]["text"], "Brush sessions")
            self.assertEqual(str(pane.buttons["Recovered"]["fg"]), "systemControlTextColor")
        self.assertTrue(pane.brush.instate(["disabled"]))
        self.assertEqual(pane.period.get(), "All dates")
        self.assertEqual([v["text"] for v, _ in pane.metrics], ["3", "2 / 3", "96.00 s", "1"])
        self.assertEqual(len(values(pane.surfaces)), 16)
        for zone, mean, count in (("UpIncExt", "3.80 s", "2/3"), ("LoIncExt", "0.00 s", "1/3"),
                                  ("LoIncInt", "—", "0/3")):
            i = ZONES.index(zone)
            row = values(pane.surfaces)[i]
            self.assertEqual((row[1], row[3]), (mean, count))
            pane.zone.current(i)
            pane.zone.event_generate("<<ComboboxSelected>>")
            week, = values(pane.weekly)
            self.assertEqual(week[0], "2026-10-26")
            self.assertEqual(week[-1], f"{mean}  ({count})")
        window.root.geometry("760x520")
        pane.tabs.select(2)
        self.root.update()
        window.root.geometry("1040x720")
        self.root.update()
        pane.open.invoke()
        self.assertEqual(window.section, "Recovered")
        self.assertEqual(len(window.shown), 3)
        self.assertIn("Source SHA-256", window.detail.get("1.0", "end"))
        window.buttons["Sessions"].invoke()
        if self.root.tk.call("tk", "windowingsystem") == "aqua":
            self.assertEqual(window.buttons["Sessions"]["text"], "✓ Sessions  12")
            self.assertEqual(window.buttons["Recovered"]["text"], "Recovered  3")
        self.assertEqual(len(window.shown), 12)
        self.assertFalse(self.errors)
        self.assertEqual(self.path.read_bytes(), before)

    def test_refresh_replaces_snapshot_resets_filters_and_drops_data_on_error(self):
        with HistoryStore(self.path, create=True):
            pass
        window = viewer.ConsolidatedViewer(tk.Toplevel(self.root), self.path, dashboard=True)
        pane = self.wait(window)
        self.assertEqual(pane.metrics[0][0]["text"], "0")
        with HistoryStore(self.path) as store:
            dashboard_demo.populate(store)
        window.refresh_button.invoke()
        pane = self.wait(window)
        self.assertEqual(len(pane.records), 12)
        choose(pane.person, "Unassigned")
        self.assertEqual(len(pane.records), 1)
        window.refresh_button.invoke()
        self.assertEqual(len(self.wait(window).records), 12)
        self.path.unlink()
        window.refresh_button.invoke()
        self.assertIsNone(self.wait(window))
        self.assertFalse(window.datasets or window.tables or window.shown)
        self.assertTrue(window.toggle.instate(["disabled"]))
        self.assertFalse(self.path.exists())
        self.assertIn("Could not open", window.status.get())
