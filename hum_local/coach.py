"""Show the local motor-timed quadrant coach in a desktop window."""

import argparse
import asyncio
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import font

from .cli import observe
from .motor import MotorCoach, MotorStatus
from .transport import connect


class CoachWindow:
    def __init__(self, root, demo):
        self.root = root
        self.closed = False
        self.running_since = None
        self.elapsed = 0.0
        self.seen_motor = False
        self.speed = 8 if demo else 1
        self.cells = {}
        available = set(font.families(root))
        family = next((f for f in ("Atkinson Hyperlegible Next", "Inter", "Roboto") if f in available),
                      font.nametofont("TkDefaultFont").actual("family"))
        root.title("Brushing coach" + (" • Demo" if demo else ""))
        root.geometry("560x460")
        root.minsize(460, 400)
        root.configure(bg="#f3faf7")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.heading = tk.StringVar(value="Timed practice" if demo else "Looking for your brush…")
        self.clock = tk.StringVar(value="0:00")
        for variable, style in [(self.heading, (family, 19)), (self.clock, (family, 52, "bold"))]:
            tk.Label(root, textvariable=variable, font=style, wraplength=425,
                     bg="#f3faf7", fg="#12372d").pack(pady=6)
        grid = tk.Frame(root, bg="#f3faf7")
        grid.pack(expand=True, fill="both", padx=24, pady=12)
        for i, name in enumerate(["Upper left", "Upper right", "Lower left", "Lower right"]):
            cell = tk.Label(grid, text=name, font=(family, 16), bg="#dce9e3", fg="#26453b")
            cell.grid(row=i // 2, column=i % 2, padx=4, pady=4, sticky="nsew")
            grid.grid_rowconfigure(i // 2, weight=1)
            grid.grid_columnconfigure(i % 2, weight=1, uniform="areas")
            self.cells[name] = cell
        caption = "Demo at 8× speed" if demo else "Timed prompts • Follow the highlighted area"
        tk.Label(root, text=caption, bg="#f3faf7", fg="#47695d", font=(family, 12)).pack(pady=10)

    def close(self):
        self.closed = True

    def refresh(self):
        elapsed = self.elapsed
        if self.running_since is not None:
            elapsed += (monotonic() - self.running_since) * self.speed
        minutes, seconds = divmod(int(elapsed), 60)
        self.clock.set(f"{minutes}:{seconds:02d}")

    def receive(self, row):
        if row["event"] == "begin":
            if not self.seen_motor:
                self.heading.set("Ready • Start your brush")
            return
        if row["event"] == "end":
            self.heading.set("Monitoring finished" if row["connected"] else "Brush disconnected")
            self.running_since = None
            return
        if row["event"] != "coach":
            return
        kind = row["kind"]
        self.seen_motor = True
        self.elapsed = row["elapsed_seconds"]
        self.running_since = monotonic() if kind in {"started", "resumed", "prompt", "target_reached"} else None
        if kind in {"started", "ended", "interrupted", "target_reached"}:
            for cell in self.cells.values():
                cell.configure(bg="#dce9e3", fg="#26453b")
        if kind == "prompt":
            for name, cell in self.cells.items():
                active = name == row["prompt"]
                cell.configure(bg="#085647" if active else "#dce9e3", fg="white" if active else "#26453b")
            self.heading.set("Brush your " + row["prompt"].lower())
        elif kind in {"paused", "ended", "interrupted", "target_reached", "resumed"}:
            self.heading.set({"paused": "Paused", "ended": "Brushing finished",
                              "interrupted": "Observation ended", "target_reached": "Two minutes!",
                              "resumed": "Keep brushing"}[kind])
        self.refresh()


async def demo(window):
    coach = MotorCoach()
    start = monotonic()
    window.receive(dict(event="begin"))
    for event in coach.update(MotorStatus(True, True), 0):
        window.receive(dict(event="coach", **asdict(event)))
    while (elapsed := (monotonic() - start) * window.speed) < 120:
        for event in coach.tick(elapsed):
            window.receive(dict(event="coach", **asdict(event)))
        await asyncio.sleep(0.05)
    for event in coach.update(MotorStatus(False, False), 120):
        window.receive(dict(event="coach", **asdict(event)))


async def display(args):
    root = tk.Tk()
    window = CoachWindow(root, args.demo)

    async def watch():
        if args.demo:
            await demo(window)
            return
        async with connect(args.identifier) as client:
            await observe(client, args, on_event=window.receive)

    task = asyncio.create_task(watch())
    try:
        while not window.closed:
            root.update()
            if task.done() and not task.cancelled() and (error := task.exception()):
                window.heading.set(str(error) or type(error).__name__)
            window.refresh()
            await asyncio.sleep(0.05)
    finally:
        task.cancel()
        try:
            await asyncio.gather(task, return_exceptions=True)
        finally:
            with suppress(tk.TclError):
                root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--identifier", help="selected handle identifier from hum-local scan")
    parser.add_argument("--profile", default="local", help="alias for this handle")
    parser.add_argument("--out", type=Path, help="new observation log file (live mode)")
    args = parser.parse_args()
    args.seconds = 300
    asyncio.run(display(args))


if __name__ == "__main__":
    main()
