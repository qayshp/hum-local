"""Preserve independent prompt and observer choices through the desktop recorder."""

import asyncio
import csv
import gc
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, SkipTest
from unittest.mock import patch

from hum_local import coach_calibration, live_capture

try:
    from hum_local import coach
except ModuleNotFoundError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    raise SkipTest("Tk is not installed") from exc

if __package__:
    from .test_coach_angles import FakeBrush, MOTOR, RAW, wait_for
else:  # unittest discover -s tests
    from test_coach_angles import FakeBrush, MOTOR, RAW, wait_for


class CalibrationWindowTests(IsolatedAsyncioTestCase):
    def setUp(self):
        try:
            root = coach.tk.Tk()
        except coach.tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        root.withdraw()
        self.window = coach.CoachWindow(root, demo=False, calibrating=True)
        self.addCleanup(delattr, self, "window")
        root.update_idletasks()

    async def test_observed_surface_differs_from_request_in_indexed_trial(self):
        panel = self.window.calibration
        archive = Path(self.enterContext(TemporaryDirectory()))
        args = SimpleNamespace(archive=archive, person="adult-a", model="HE1", calibrate="right")
        brush = FakeBrush()

        async with asyncio.TaskGroup() as tasks:
            task = tasks.create_task(coach.calibration_session(brush, self.window, args, "synthetic"))
            await wait_for(lambda: panel.trial is not None and panel.trial.ready)
            # Advance packet arrivals and button presses together without changing asyncio's clock.
            start = now = panel.trial.origin + 1
            with (patch.object(live_capture, "monotonic", lambda: now),
                  patch.object(coach_calibration, "monotonic", lambda: now)):
                prompt, observed = panel.surfaces
                prompt.set("Upper right molars • outer")
                observed.set("Lower left molars • outer")
                brush.send(MOTOR, bytes.fromhex("210101"))
                brush.send(RAW, struct.pack("<H9h", 0, *range(9)))
                await wait_for(lambda: panel.mark_button.instate(["!disabled"]))
                now = start + 0.01
                panel.mark_button.invoke()
                self.assertTrue(all(p.instate(["disabled"]) for p in panel.surfaces))
                for tick in range(1, 251):
                    now = start + tick / 50
                    brush.send(RAW, struct.pack("<H9h", tick, *range(9)))
                now = start + 5.01
                panel.mark_button.invoke()
                self.assertEqual(panel.trial.saved, 1)
                panel.stop_button.invoke()
                await asyncio.wait_for(task, timeout=3)

        self.assertIsNone(panel.trial)
        self.assertIn("confirmed intervals", panel.status.get())
        self.assertEqual(brush.writes, ["43", "01003201", "00003201"])
        self.assertFalse(brush.listeners)
        index = archive / "study.csv"
        self.assertEqual(coach_calibration.index_trials(archive, index), 1)
        with index.open(encoding="utf-8", newline="") as stream:
            row, = csv.DictReader(stream)
        self.assertEqual((row["subject"], row["model"]), ("adult-a", "HE1"))
        with (archive / row["file"]).open(encoding="utf-8") as stream:
            samples = [s for s in map(json.loads, stream) if s["event"] == "sample"]
        self.assertEqual([s["tick"] for s in samples], list(range(1, 251)))
        self.assertEqual({(s["actual_zone"], s["prompted_zone"]) for s in samples},
                         {("LoMolLeExt", "UpMolRiExt")})
