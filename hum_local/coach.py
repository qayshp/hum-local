"""Show the local motor-timed quadrant coach in a desktop window."""

import argparse
import asyncio
from contextlib import suppress
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from secrets import token_hex
from sys import platform
from time import monotonic
import tkinter as tk
from tkinter import font, ttk
from types import SimpleNamespace

from .cli import observe
from .coach_audio import COMPLETE_PROMPT, WindowsSpeech, quadrant_prompt
from .motor import MotorCoach, MotorStatus, QUADRANTS, QUADRANT_SECONDS, TARGET_SECONDS
from .transport import connect, connect_device, discover_devices, handle_alias


def choices_for(scans):
    choices = {}
    for row, device in scans:
        name = row["name"] or "Unnamed brush"
        identifier = row["identifier"]
        label = f"{name}  ·  {identifier[-5:]}"
        if label in choices:
            label = f"{name}  ·  {identifier}"
        choices[label] = device
    return choices


class CoachWindow:
    def __init__(self, root, demo, interactive=False, calibrating=False, garden=False, speak=False):
        self.root = root
        self.closed = False
        self.running_since = None
        self.elapsed = 0.0
        self.seen_motor = False
        self.speed = 8 if demo else 1
        self.cells = {}
        self.area = None
        self.speech = None
        available = set(font.families(root))
        family = next((f for f in ("Atkinson Hyperlegible Next", "Inter", "Roboto") if f in available),
                      font.nametofont("TkDefaultFont").actual("family"))
        title = "Brushing garden" if garden else "Brushing coach"
        root.title(title + (" • Demo" if demo else ""))
        root.geometry("620x560" if garden else "620x535")
        root.minsize(520, 475)
        root.configure(bg="#f3faf7")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.heading = tk.StringVar(value="Timed practice" if demo else "Looking for your brush…")
        self.clock = tk.StringVar(value="0:00")
        self.progress = tk.DoubleVar()
        self.calibration = None
        self.garden = None
        if interactive:
            bar = tk.Frame(root, bg="#f3faf7")
            bar.pack(fill="x", padx=24, pady=(18, 6))
            self.selected = tk.StringVar()
            self.selector = ttk.Combobox(bar, state="readonly", textvariable=self.selected)
            self.selector.pack(side="left", fill="x", expand=True, padx=(0, 8))
            self.scan_button = ttk.Button(bar, text="Find brushes")
            self.scan_button.pack(side="left", padx=(0, 8))
            self.connect_button = ttk.Button(bar, text="Connect", state="disabled")
            self.connect_button.pack(side="left")
        if calibrating:
            from .coach_calibration import CalibrationPanel
            root.title("Brush motion calibration")
            tk.Label(root, textvariable=self.heading, font=(family, 19), wraplength=470,
                     bg="#f3faf7", fg="#12372d").pack(pady=(18, 6))
            self.calibration = CalibrationPanel(root)
            return
        if platform == "win32":
            self.speech = WindowsSpeech()
            self.spoken_cues = tk.BooleanVar(value=speak)
            self.speech_status = tk.StringVar()
            controls = ttk.Frame(root, padding=(6, 0))
            controls.pack(pady=(6, 0))
            ttk.Checkbutton(controls, text="Spoken cues", variable=self.spoken_cues,
                            command=self.toggle_speech).pack(side="left")
            ttk.Label(controls, textvariable=self.speech_status, wraplength=300).pack(side="left", padx=8)
            if speak:
                self.toggle_speech()
        for variable, style in [(self.heading, (family, 19)), (self.clock, (family, 52, "bold"))]:
            tk.Label(root, textvariable=variable, font=style, wraplength=425,
                     bg="#f3faf7", fg="#12372d").pack(pady=6)
        if garden:
            from .garden import GardenScene
            self.garden = GardenScene(root, family)
            caption = "Demo at 8× speed" if demo else "Each flower grows for 30 seconds of brushing"
            tk.Label(root, text=caption, bg="#f3faf7", fg="#47695d", font=(family, 12)).pack(pady=10)
            return
        ttk.Progressbar(root, maximum=TARGET_SECONDS, variable=self.progress).pack(fill="x", padx=44, pady=(0, 4))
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
        if self.speech is not None:
            self.speech.stop()

    def toggle_speech(self):
        self.speech_status.set("")
        if self.spoken_cues.get():
            self.speech.start()
            if self.running_since is not None and self.area is not None:
                self.speech.say(quadrant_prompt(self.area))
        else:
            self.speech.stop()

    def refresh(self):
        if self.speech is not None and self.spoken_cues.get() and (error := self.speech.poll()):
            self.speech.stop()
            self.spoken_cues.set(False)
            self.speech_status.set(error)
        elapsed = self.elapsed
        if self.running_since is not None:
            elapsed += (monotonic() - self.running_since) * self.speed
        minutes, seconds = divmod(int(elapsed), 60)
        self.clock.set(f"{minutes}:{seconds:02d}")
        self.progress.set(min(elapsed, TARGET_SECONDS))
        if self.garden is not None:
            self.garden.show(elapsed, self.running_since is not None)

    def reset(self, message):
        self.running_since = None
        self.elapsed = 0
        self.seen_motor = False
        self.show_area(None)
        if self.speech is not None:
            self.speech.stop()
        self.heading.set(message)
        self.refresh()

    def show_choices(self, choices, selected_identifier):
        labels = list(choices)
        self.selector.configure(values=labels)
        default = next((label for label in labels if choices[label].address == selected_identifier), None)
        self.selected.set(default or (labels[0] if labels else ""))
        self.heading.set("Choose a brush" if labels else "No brush found • Wake it and try again")

    def show_area(self, area):
        self.area = area
        for name, cell in self.cells.items():
            active = name == area
            cell.configure(bg="#085647" if active else "#dce9e3", fg="white" if active else "#26453b")
        if area is not None:
            self.heading.set("Brush your " + area.lower())

    def receive(self, row):
        if row["event"] == "begin":
            if not self.seen_motor:
                self.heading.set("Ready • Start your brush")
            return
        if row["event"] == "end":
            self.heading.set("Monitoring finished" if row["connected"] else "Brush disconnected")
            self.running_since = None
            self.show_area(None)
            if self.speech is not None:
                self.speech.stop()
            return
        if row["event"] != "coach":
            return
        kind = row["kind"]
        self.seen_motor = True
        self.elapsed = row["elapsed_seconds"]
        self.running_since = monotonic() if kind in {"started", "resumed", "prompt", "target_reached"} else None
        if kind in {"started", "ended", "interrupted", "target_reached"}:
            self.show_area(None)
        if self.speech is not None and not self.closed and self.spoken_cues.get():
            if kind == "prompt":
                self.speech.say(quadrant_prompt(row["prompt"]))
            elif kind == "target_reached":
                self.speech.say(COMPLETE_PROMPT)
            elif kind in {"started", "interrupted"} or (kind in {"paused", "ended"} and self.elapsed < TARGET_SECONDS):
                self.speech.stop()
        if kind == "prompt":
            self.show_area(row["prompt"])
        elif kind == "resumed" and self.elapsed < TARGET_SECONDS:
            area = QUADRANTS[int(self.elapsed // QUADRANT_SECONDS)]
            self.show_area(area)
        elif kind in {"paused", "ended", "interrupted", "target_reached", "resumed"}:
            self.heading.set({"paused": "Paused",
                              "ended": "Two minutes complete!" if self.elapsed >= TARGET_SECONDS else "Brushing finished",
                              "interrupted": "Observation ended", "target_reached": "Two minutes!",
                              "resumed": "Keep brushing"}[kind])
        self.refresh()


async def demo(window):
    coach = MotorCoach()
    start = monotonic()
    window.receive(dict(event="begin"))
    for event in coach.update(MotorStatus(True, True), 0):
        window.receive(dict(event="coach", **asdict(event)))
    while (elapsed := (monotonic() - start) * window.speed) < TARGET_SECONDS:
        for event in coach.tick(elapsed):
            window.receive(dict(event="coach", **asdict(event)))
        await asyncio.sleep(0.05)
    for event in coach.update(MotorStatus(False, False), TARGET_SECONDS):
        window.receive(dict(event="coach", **asdict(event)))


async def display(args):
    root = tk.Tk()
    interactive = not (args.demo or args.identifier)
    hand = getattr(args, "calibrate", None)
    window = CoachWindow(root, args.demo, interactive, calibrating=hand is not None,
                         garden=getattr(args, "garden", False), speak=getattr(args, "speak", False))
    choices = {}
    task = None

    async def watch(identifier=None, device=None):
        if args.demo:
            await demo(window)
            return
        connection = connect(identifier) if device is None else connect_device(device)
        async with connection as client:
            profile = args.profile or (handle_alias(identifier) if interactive or args.archive else "local")
            if hand:
                await calibration_session(client, window, args, profile)
                return
            path = args.out
            if args.archive:
                folder = args.archive / profile
                folder.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                path = folder / f"{stamp}-{token_hex(4)}.jsonl"
            options = SimpleNamespace(profile=profile, out=path, seconds=float("inf"))
            await observe(client, options, on_event=window.receive)

    async def scan():
        nonlocal choices
        selected = choices.get(window.selected.get())
        choices = choices_for(await discover_devices(6))
        window.show_choices(choices, selected.address if selected else None)

    def find():
        nonlocal task
        if task is not None:
            return
        window.scan_button.configure(state="disabled")
        window.connect_button.configure(state="disabled")
        window.reset("Looking for nearby brushes…")
        task = asyncio.create_task(scan())

    def toggle_connection():
        nonlocal task
        if task is not None:
            task.cancel()
            window.connect_button.configure(state="disabled")
            return
        device = choices.get(window.selected.get())
        if device is None:
            return
        window.reset("Connecting…")
        window.scan_button.configure(state="disabled")
        window.selector.configure(state="disabled")
        window.connect_button.configure(text="Disconnect")
        task = asyncio.create_task(watch(device.address, device))

    if interactive:
        window.scan_button.configure(command=find)
        window.connect_button.configure(command=toggle_connection)
        find()
    else:
        task = asyncio.create_task(watch(args.identifier))
    try:
        while not window.closed:
            root.update()
            if task is not None and task.done():
                if not task.cancelled() and (error := task.exception()):
                    window.heading.set(str(error) or type(error).__name__)
                elif task.cancelled():
                    window.heading.set("Disconnected")
                task = None
                if interactive:
                    window.selector.configure(state="readonly")
                    window.scan_button.configure(state="normal")
                    window.connect_button.configure(text="Connect",
                                                    state="normal" if choices else "disabled")
            window.refresh()
            await asyncio.sleep(0.05)
    finally:
        try:
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        finally:
            try:
                if window.speech is not None:
                    window.speech.close()
            finally:
                with suppress(tk.TclError):
                    root.destroy()


async def calibration_session(client, window, args, profile):
    from .coach_calibration import recording
    from .live_capture import capture_live
    from .sensors import read_scale_factors

    panel = window.calibration
    scales = await read_scale_factors(client)
    try:
        with recording(args.archive, profile, args.person, args.model, args.calibrate, scales) as trial:
            panel.start_trial(trial)

            def status(elapsed, channel, state, detail):
                trial.status(elapsed, channel, state, detail)
                if channel == "capture" and state == "ready":
                    trial.ready = True
                    if not panel.stop.is_set():
                        window.heading.set("Mark each observed surface")
                elif channel == "imu" and state == "receiving":
                    panel.status.set("Motion data received. Choose the observed surface, then mark its start.")
                elif channel == "imu" and state == "unavailable":
                    window.heading.set(f"Motion capture unavailable. {detail}")
                    panel.end()
                elif channel == "capture" and state == "disconnected":
                    window.heading.set("Brush disconnected")
                panel.progress(elapsed)

            def motor(elapsed, value, packet):
                marking = trial.mark is not None
                trial.motor(elapsed, value, packet)
                if marking and trial.mark is None:
                    panel.actual.set("")
                    panel.status.set("Interval discarded when the motor stopped.")

            await capture_live(client, seconds=300, right_handed=args.calibrate == "right",
                               origin=trial.origin, on_motor=motor, on_imu=trial.sample,
                               on_status=status, on_tick=panel.progress, stop_event=panel.stop)
            if not panel.stop.is_set() and client.is_connected:
                window.heading.set("Trial ended")
            elif panel.stop.is_set() and window.heading.get() == "Mark each observed surface":
                window.heading.set("Trial saved")
    finally:
        if panel.trial is not None:
            panel.finish_trial()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--demo", action="store_true")
    group.add_argument("--identifier", help="selected handle identifier from hum-local scan")
    parser.add_argument("--profile", help="alias for a directly selected handle")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--garden", action="store_true", help="grow a garden as you follow the timed prompts")
    mode.add_argument("--calibrate", choices=("left", "right"), help="record an observer-guided motion trial")
    parser.add_argument("--speak", action="store_true", help="start with spoken cues on Windows")
    parser.add_argument("--person", help="private person alias for the calibration manifest")
    parser.add_argument("--model", choices=("HE1", "HB1"), help="brush model for calibration")
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument("--out", type=Path, help="new observation log file for a directly selected handle")
    destination.add_argument("--archive", type=Path, help="save observations in per-handle folders")
    args = parser.parse_args(argv)
    if not args.identifier and (args.profile or args.out):
        parser.error("--profile and --out require --identifier")
    if args.archive and args.demo:
        parser.error("--archive captures live observations")
    if args.speak and (platform != "win32" or args.calibrate):
        parser.error("--speak is available for the Windows coach and garden")
    if args.calibrate and (not args.archive or not args.person or not args.person.strip() or not args.model):
        parser.error("--calibrate requires --archive, --person, and --model")
    if (args.person or args.model) and not args.calibrate:
        parser.error("--person and --model require --calibrate")
    if args.profile and args.archive and (Path(args.profile).name != args.profile or
                                          args.profile in {".", ".."} or ":" in args.profile or
                                          any(sep in args.profile for sep in "/\\")):
        parser.error("--profile must be one folder name when using --archive")
    asyncio.run(display(args))


if __name__ == "__main__":
    main()
