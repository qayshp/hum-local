"""Collect observer-marked practice sessions and index them for local evaluation."""

import argparse
import asyncio
from contextlib import ExitStack, contextmanager
import csv
from dataclasses import asdict
import json
import os
from pathlib import Path
from secrets import token_hex
from time import monotonic

from .labels import annotate, emit
from .legacy_history import ZONES
from .live_capture import host_clock_anchor


SURFACES = {
    "Upper left molars • outer": "UpMolLeExt",
    "Upper right molars • outer": "UpMolRiExt",
    "Lower left molars • outer": "LoMolLeExt",
    "Lower right molars • outer": "LoMolRiExt",
}


class MotionTrial:
    def __init__(self, directory, packets, events, intervals, profile, origin):
        self.directory = directory
        self.packets = packets
        self.events = events
        self.intervals = intervals
        self.profile = profile
        self.origin = origin
        self.mark = None
        self.last_sample = None
        self.motor_on = None
        self.ready = False
        self.saved = 0
        self.annotation_error = None

    def sample(self, elapsed_s, sample, packet):
        emit(self.packets, profile=self.profile, elapsed_s=elapsed_s, hex=packet.hex())
        if sample is not None:
            self.last_sample = elapsed_s

    def motor(self, elapsed_s, status, packet):
        emit(self.events, event="motor", elapsed_s=elapsed_s, hex=packet.hex(), **asdict(status))
        self.motor_on = status.motor_on
        if not self.motor_on:
            self.discard()

    def recent_motion(self, elapsed):
        return (self.ready and self.motor_on is True and self.last_sample is not None
                and 0 <= elapsed - self.last_sample <= 0.5)

    def start(self, elapsed, actual, prompt):
        if actual not in ZONES or prompt not in ZONES:
            raise ValueError("Choose the requested and observed surfaces.")
        if self.mark is not None or not self.recent_motion(elapsed):
            return False
        self.mark = (elapsed, actual, prompt)
        return True

    def finish(self, elapsed):
        if self.mark is None:
            return False
        start, actual, prompt = self.mark
        self.discard()
        if elapsed - start < 1 or not self.recent_motion(elapsed):
            return False
        self.intervals.writerow((start, elapsed, actual, prompt))
        self.saved += 1
        return True

    def discard(self):
        self.mark = None

    def status(self, elapsed_s, channel, state, detail):
        emit(self.events, event="capture_status", elapsed_s=elapsed_s,
             channel=channel, state=state, detail=detail)


@contextmanager
def recording(root, profile, person, model, hand, scales, *, clock=monotonic, utc_now=None):
    origin, utc, half_width = host_clock_anchor(clock, utc_now)
    session = utc.strftime("%Y%m%dT%H%M%SZ-") + token_hex(4)
    directory = root / session
    directory.mkdir(parents=True)
    metadata = {"session": session, "subject": person, "model": model,
                "profile": profile, "hand": hand,
                "clock_origin_utc": utc.isoformat(), "clock_anchor_half_width_s": half_width}
    (directory / "trial.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    motion, labels = directory / "motion.jsonl", directory / "observer.csv"
    trial = None
    try:
        with ExitStack() as stack:
            packets = stack.enter_context(motion.open("x", encoding="utf-8", buffering=1))
            events = stack.enter_context((directory / "events.jsonl").open("x", encoding="utf-8", buffering=1))
            observations = stack.enter_context(labels.open("x", encoding="utf-8", buffering=1, newline=""))
            intervals = csv.writer(observations)
            intervals.writerow(("start_s", "end_s", "actual_zone", "prompted_zone"))
            emit(packets, event="sensor_scales", hand=hand, profile=profile, factors=asdict(scales))
            trial = MotionTrial(directory, packets, events, intervals, profile, origin)
            yield trial
    finally:
        # Preserve confirmed intervals if the window closes or the connection drops.
        if trial is not None and trial.saved:
            try:
                annotate(motion, labels, directory / "labeled.jsonl", session)
            except (ValueError, OSError) as error:
                trial.annotation_error = str(error)


class CalibrationPanel:
    def __init__(self, parent):
        import tkinter as tk
        from tkinter import ttk

        self.trial = self.stop = None
        self.status = tk.StringVar(value="Connect to a brush to begin.")
        self.prompt = tk.StringVar(value=next(iter(SURFACES)))
        self.actual = tk.StringVar()
        self.surfaces = []
        frame = ttk.Frame(parent, padding=(24, 14))
        frame.pack(fill="both", expand=True)
        for label, variable in [("Requested surface", self.prompt), ("Surface you see being brushed", self.actual)]:
            ttk.Label(frame, text=label).pack(anchor="w", pady=(4, 0))
            picker = ttk.Combobox(frame, textvariable=variable, state="readonly", values=list(SURFACES))
            picker.pack(fill="x", pady=(3, 10))
            self.surfaces.append(picker)
        controls = ttk.Frame(frame)
        controls.pack(fill="x", pady=(7, 10))
        self.mark_button = ttk.Button(controls, text="Mark start", command=self.mark, state="disabled")
        self.mark_button.pack(side="left")
        self.discard_button = ttk.Button(controls, text="Discard interval", command=self.discard, state="disabled")
        self.discard_button.pack(side="left", padx=8)
        self.stop_button = ttk.Button(controls, text="Finish trial", command=self.end, state="disabled")
        self.stop_button.pack(side="right")
        ttk.Label(frame, textvariable=self.status, wraplength=420).pack(anchor="w", pady=6)

    def start_trial(self, trial):
        self.trial = trial
        self.stop = asyncio.Event()
        self.actual.set("")
        self.stop_button.configure(state="normal")
        self.status.set("Waiting for motion data. Start the brush when ready.")

    def progress(self, elapsed):
        if self.trial is None:
            return
        active = self.trial.mark is not None
        can_mark = self.actual.get() in SURFACES and self.trial.recent_motion(elapsed)
        state = "normal" if active or can_mark else "disabled"
        for picker in self.surfaces:
            picker.configure(state="disabled" if active else "readonly")
        self.mark_button.configure(text="Save interval" if active else "Mark start", state=state)
        self.discard_button.configure(state="normal" if active else "disabled")

    def mark(self):
        trial = self.trial
        elapsed = monotonic() - trial.origin
        if trial.mark is None:
            if trial.start(elapsed, SURFACES[self.actual.get()], SURFACES[self.prompt.get()]):
                self.status.set("Recording. Save the interval before the brush changes surfaces.")
        elif trial.finish(elapsed):
            self.actual.set("")
            self.status.set(f"Saved {trial.saved} intervals. Choose the next surface or finish.")
        else:
            self.status.set("Interval discarded. Record at least one second with live samples.")
        self.progress(elapsed)

    def discard(self):
        self.trial.discard()
        self.actual.set("")
        self.status.set("Interval discarded.")
        self.progress(monotonic() - self.trial.origin)

    def end(self):
        self.stop.set()

    def finish_trial(self):
        trial, self.trial = self.trial, None
        self.stop_button.configure(state="disabled")
        self.mark_button.configure(text="Mark start", state="disabled")
        self.discard_button.configure(state="disabled")
        for picker in self.surfaces:
            picker.configure(state="readonly")
        if error := trial.annotation_error:
            self.status.set(f"Saved the raw files in {trial.directory.name}. Labels unavailable. {error}")
        elif trial.saved:
            self.status.set(f"Saved {trial.saved} confirmed intervals in {trial.directory.name}.")
        else:
            self.status.set(f"Saved the raw files in {trial.directory.name}. No confirmed intervals.")


def index_trials(directory, output):
    rows = []
    for labeled in sorted(directory.glob("*/labeled.jsonl")):
        metadata = json.loads(labeled.with_name("trial.json").read_text(encoding="utf-8"))
        if not all(isinstance(metadata.get(field), str) and metadata[field].strip()
                   for field in ("subject", "model", "session")):
            raise ValueError(f"Missing subject, model or session in {labeled.parent.name}/trial.json")
        try:
            path = os.path.relpath(labeled.resolve(), output.parent.resolve())
        except ValueError:  # Drive letters can differ on Windows.
            path = str(labeled.resolve())
        rows.append((metadata["subject"], metadata["model"], path))
    if not rows:
        raise ValueError("No labeled calibration sessions found.")
    with output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("subject", "model", "file"))
        writer.writerows(rows)
    return len(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Index observer-labeled Hum calibration sessions.")
    parser.add_argument("directory", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args(argv)
    try:
        count = index_trials(args.directory, args.manifest)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not index calibration sessions. {error}\n")
    print(f"Indexed {count} sessions.")


if __name__ == "__main__":
    main()
