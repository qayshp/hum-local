"""Show motor-timed coaching with optional HE1 angle guidance."""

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

from . import device_info, transport
from .cli import observe
from .coach_audio import COMPLETE_PROMPT, WindowsSpeech, quadrant_prompt
from .family import Family
from .motor import MotorCoach, MotorStatus, QUADRANTS, QUADRANT_SECONDS, TARGET_SECONDS
from .transport import connect, connect_device, discover_devices, handle_alias


ANGLE_MODES = {"Timed quadrants": None, "HE1 angles • right hand": "right", "HE1 angles • left hand": "left"}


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
    def __init__(self, root, demo, interactive=False, calibrating=False, garden=False, speak=False,
                 family_mode=False, angles=None, allow_angles=True):
        self.root = root
        self.closed = False
        self.running_since = None
        self.elapsed = 0.0
        self.seen_motor = False
        self.speed = 8 if demo else 1
        self.cells = {}
        self.area = None
        self.speech = None
        self.angle_hand = angles
        self.mode_picker = None
        self.speech_controls = None
        self.last_cue = None
        available = set(font.families(root))
        family = next((f for f in ("Atkinson Hyperlegible Next", "Inter", "Roboto") if f in available),
                      font.nametofont("TkDefaultFont").actual("family"))
        title = "Brushing garden" if garden else "Brushing coach"
        self.family_mode = family_mode
        root.title(("Family coach" if family_mode else title) + (" • Demo" if demo else ""))
        choose_mode = interactive and allow_angles and not (garden or calibrating)
        extra = (50 if family_mode else 0) + (36 if choose_mode else 0)
        root.geometry(f"620x{(560 if garden else 535) + extra}")
        root.minsize(520, 475 + extra)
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
            if family_mode:
                row = ttk.Frame(root, padding=(8, 5))
                row.pack(fill="x", padx=24, pady=(0, 4))
                self.assignment = tk.StringVar()
                self.add_button = ttk.Button(row, text="Add brush…", state="disabled")
                self.add_button.pack(side="right")
                self.history_button = ttk.Button(row, text="History…", command=self.open_history)
                self.history_button.pack(side="right", padx=(0, 6))
                label = ttk.Label(row, textvariable=self.assignment)
                label.pack(side="left", fill="x", expand=True)
                label.bind("<Configure>", lambda e: label.configure(wraplength=max(1, e.width - 4)))
        if calibrating:
            from .coach_calibration import CalibrationPanel
            root.title("Brush motion calibration")
            tk.Label(root, textvariable=self.heading, font=(family, 19), wraplength=470,
                     bg="#f3faf7", fg="#12372d").pack(pady=(18, 6))
            self.calibration = CalibrationPanel(root)
            return
        if choose_mode:
            modes = ttk.Frame(root)
            modes.pack(pady=(4, 0))
            ttk.Label(modes, text="Practice mode").pack(side="left", padx=(0, 8))
            self.mode_picker = ttk.Combobox(modes, state="readonly", width=27, values=list(ANGLE_MODES))
            self.mode_picker.set(next(label for label, hand in ANGLE_MODES.items() if hand == angles))
            self.mode_picker.pack(side="left")
            self.mode_picker.bind("<<ComboboxSelected>>", self.change_mode)
        if platform == "win32":
            self.speech = WindowsSpeech()
            self.spoken_cues = tk.BooleanVar(value=speak)
            self.speech_status = tk.StringVar()
            controls = ttk.Frame(root, padding=(6, 0))
            self.speech_controls = controls
            controls.pack(pady=(6, 0))
            ttk.Checkbutton(controls, text="Spoken cues", variable=self.spoken_cues,
                            command=self.toggle_speech).pack(side="left")
            ttk.Label(controls, textvariable=self.speech_status, wraplength=300).pack(side="left", padx=8)
            if speak:
                self.toggle_speech()
        self.timer = tk.Frame(root, bg="#f3faf7")
        self.timer.pack(fill="x")
        for variable, style in [(self.heading, (family, 19)), (self.clock, (family, 52, "bold"))]:
            tk.Label(self.timer, textvariable=variable, font=style, wraplength=425,
                     bg="#f3faf7", fg="#12372d").pack(pady=6)
        if garden:
            from .garden import GardenScene
            self.garden = GardenScene(root, family)
            caption = "Demo at 8× speed" if demo else "Each flower grows for 30 seconds of brushing"
            tk.Label(root, text=caption, bg="#f3faf7", fg="#47695d", font=(family, 12)).pack(pady=10)
            return
        ttk.Progressbar(root, maximum=TARGET_SECONDS, variable=self.progress).pack(fill="x", padx=44, pady=(0, 4))
        grid = tk.Frame(root, bg="#f3faf7")
        self.quadrants = grid
        for i, name in enumerate(["Upper left", "Upper right", "Lower left", "Lower right"]):
            cell = tk.Label(grid, text=name, font=(family, 16), bg="#dce9e3", fg="#26453b")
            cell.grid(row=i // 2, column=i % 2, padx=4, pady=4, sticky="nsew")
            grid.grid_rowconfigure(i // 2, weight=1)
            grid.grid_columnconfigure(i % 2, weight=1, uniform="areas")
            self.cells[name] = cell
        self.timed_caption = "Demo at 8× speed" if demo else "Timed prompts • Follow the highlighted area"
        self.angle_caption = ("Simulated motion • 4× speed" if demo
                              else "Experimental • Uses motion • No session saved")
        self.caption = tk.Label(root, bg="#f3faf7", fg="#47695d", font=(family, 12), wraplength=455)
        self.caption.pack(side="bottom", pady=8)
        self.angle_panel = tk.Frame(root, bg="#085647")
        self.target = tk.StringVar()
        self.feedback = tk.StringVar()
        tk.Label(self.angle_panel, textvariable=self.target, bg="#085647", fg="white",
                 font=(family, 20, "bold"), wraplength=430).pack(expand=True)
        self.cue = tk.Label(self.angle_panel, textvariable=self.feedback, bg="#dce9e3", fg="#12372d",
                            font=(family, 15), wraplength=430)
        self.cue.pack(fill="x", ipady=6)
        self.set_practice()

    def change_mode(self, _event=None):
        self.angle_hand = ANGLE_MODES[self.mode_picker.get()]
        self.reset("Select Connect to begin")
        self.set_practice()

    def set_practice(self):
        self.quadrants.pack_forget()
        self.angle_panel.pack_forget()
        if self.angle_hand:
            if self.speech_controls is not None:
                self.spoken_cues.set(False)
                self.speech_controls.pack_forget()
            self.caption.configure(text=self.angle_caption)
            self.clear_angle()
            self.angle_panel.pack(expand=True, fill="both", padx=24, pady=12)
        else:
            if self.speech_controls is not None:
                self.speech_controls.pack(before=self.timer, pady=(6, 0))
            self.caption.configure(text=self.timed_caption)
            self.quadrants.pack(expand=True, fill="both", padx=24, pady=12)

    def clear_angle(self):
        self.last_cue = None
        self.target.set("16 timed surfaces")
        self.feedback.set("Angle fit only • No coverage score")
        self.cue.configure(bg="#dce9e3")

    def show_angle(self, elapsed_ms, index, status):
        from .coach_angles import AREA_MS, FEEDBACK, TARGETS
        self.elapsed = elapsed_ms / 1000
        remaining = (AREA_MS - elapsed_ms % AREA_MS + 999) // 1000
        cue = index, status, remaining
        if self.closed or cue == self.last_cue:
            return
        if index is None:
            self.clear_angle()
            self.heading.set(status)
        else:
            self.heading.set(f"Target {index + 1} of {len(TARGETS)} • {remaining} s left")
            self.target.set(TARGETS[index])
            self.feedback.set(FEEDBACK[status])
            self.cue.configure(bg={"fits": "#b7f3d4", "check": "#ffe0a6"}.get(status, "#dce9e3"))
        self.last_cue = cue

    def open_history(self):
        from .consolidated_viewer import choose_database
        choose_database(self.root, allow_review=True)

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
        if self.angle_hand:
            self.clear_angle()
        if self.speech is not None:
            self.speech.stop()
        self.heading.set(message)
        self.refresh()

    def show_choices(self, choices, selected_identifier):
        labels = list(choices)
        self.selector.configure(values=labels)
        default = next((label for label in labels if choices[label].address == selected_identifier), None)
        self.selected.set(default or (labels[0] if labels and not self.family_mode else ""))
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
    family_dir = getattr(args, "family", None)
    window = CoachWindow(root, args.demo, interactive, calibrating=hand is not None,
                         garden=getattr(args, "garden", False), speak=getattr(args, "speak", False),
                         family_mode=family_dir is not None, angles=getattr(args, "angles", None),
                         allow_angles=not args.archive)
    choices = {}
    family = None
    task = None

    async def watch(identifier=None, device=None):
        angles = window.angle_hand
        if args.demo:
            if angles:
                from .coach_angles import demo_angles
                await demo_angles(window.show_angle)
            else:
                await demo(window)
            return
        if family is not None or angles:
            device, model, _ = await transport.find_for_inventory(identifier)
            if model is None or model.model_code != 6:
                raise ValueError("Could not confirm HE1. Wake the brush and scan again.")
        connection = connect(identifier) if device is None else connect_device(device)
        async with connection as client:
            profile = args.profile or (handle_alias(identifier) if interactive or args.archive else "local")
            if family is not None or angles:
                async with asyncio.timeout(20):
                    if (await device_info.read_versions(client))["mode"] != "normal":
                        raise ValueError("The brush is not running normal firmware.")
                    if family is not None:
                        family.verify(identifier, await device_info.read_serial(client))
            if angles:
                from .coach_angles import watch_angles
                await watch_angles(client, angles, window.show_angle)
                return
            if hand:
                await calibration_session(client, window, args, profile)
                return
            path = args.out
            archive = family.captures if family is not None else args.archive
            if archive:
                folder = archive / profile
                folder.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                path = folder / f"{stamp}-{token_hex(4)}.jsonl"
            options = SimpleNamespace(profile=profile, out=path, seconds=float("inf"))
            await observe(client, options, on_event=window.receive)

    async def scan():
        nonlocal choices, family
        selected = choices.get(window.selected.get())
        choices = {}
        if family_dir is not None:
            family = Family(family_dir)
        choices = choices_for(await discover_devices(6))
        window.show_choices(choices, selected.address if selected else None)

    def selection_changed(_event=None):
        if task is not None:
            return
        device = choices.get(window.selected.get())
        if family_dir is not None:
            person = family.person_for(device.address) if device else None
            window.assignment.set(f"Coaching for {person}" if person else
                                  "New to this roster" if device else "Select a brush from the list")
            window.add_button.configure(state="normal" if device and not person else "disabled")
            window.connect_button.configure(state="normal" if person else "disabled")
        else:
            window.connect_button.configure(state="normal" if device else "disabled")

    async def add_brush(device):
        from .brush_setup import AddBrushDialog

        report = await device_info.initialization_for(device.address)
        family.check_new(device.address, report)
        if window.closed:
            return
        person = AddBrushDialog(root, window.selected.get(), report, family.people).result
        if person is None:
            window.heading.set("Cancelled • No assignment saved")
            return
        family.add(device.address, report, person)
        window.heading.set("Brush added • Select Connect")

    def find():
        nonlocal task
        if task is not None:
            return
        window.scan_button.configure(state="disabled")
        window.connect_button.configure(state="disabled")
        window.selector.configure(state="disabled")
        if window.mode_picker is not None:
            window.mode_picker.configure(state="disabled")
        if family_dir is not None:
            window.add_button.configure(state="disabled")
            window.assignment.set("")
        window.reset("Looking for nearby brushes…")
        task = asyncio.create_task(scan())

    def toggle_connection(adding=False):
        nonlocal task
        if task is not None:
            task.cancel()
            if window.angle_hand:
                window.clear_angle()
            window.connect_button.configure(state="disabled")
            return
        device = choices.get(window.selected.get())
        if device is None:
            return
        window.reset("Checking brush…" if adding else "Connecting…")
        window.scan_button.configure(state="disabled")
        window.selector.configure(state="disabled")
        if window.mode_picker is not None:
            window.mode_picker.configure(state="disabled")
        if family_dir is not None:
            window.add_button.configure(state="disabled")
            # The native file picker would block the coaching event loop.
            window.history_button.configure(state="disabled")
        window.connect_button.configure(text="Cancel" if adding else "Disconnect", state="normal")
        task = asyncio.create_task(add_brush(device) if adding else watch(device.address, device))

    if interactive:
        window.scan_button.configure(command=find)
        window.connect_button.configure(command=toggle_connection)
        if family_dir is not None:
            window.add_button.configure(command=lambda: toggle_connection(adding=True))
            window.selector.bind("<<ComboboxSelected>>", selection_changed)
        find()
    else:
        task = asyncio.create_task(watch(args.identifier))
    try:
        while not window.closed:
            root.update()
            if task is not None and task.done():
                if not task.cancelled() and (error := task.exception()):
                    if window.angle_hand:
                        window.clear_angle()
                    window.heading.set(str(error) or type(error).__name__)
                elif task.cancelled():
                    window.heading.set("Disconnected")
                task = None
                if interactive:
                    window.selector.configure(state="readonly")
                    if window.mode_picker is not None:
                        window.mode_picker.configure(state="readonly")
                    window.scan_button.configure(state="normal")
                    window.connect_button.configure(text="Connect")
                    if family_dir is not None:
                        window.history_button.configure(state="normal")
                    selection_changed()
            window.refresh()
            await asyncio.sleep(0.05)
    finally:
        try:
            if task is not None:
                if not task.cancelling():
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
    group.add_argument("--family", type=Path, help="add HE1 brushes and save family sessions in a private folder")
    parser.add_argument("--profile", help="alias for a directly selected handle")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--garden", action="store_true", help="grow a garden as you follow the timed prompts")
    mode.add_argument("--angles", choices=("left", "right"),
                      help="16 timed HE1 targets with experimental angle feedback, no session file")
    mode.add_argument("--calibrate", choices=("left", "right"), help="record an observer-guided motion trial")
    parser.add_argument("--speak", action="store_true", help="start with spoken cues on Windows")
    parser.add_argument("--person", help="private person alias for the calibration manifest")
    parser.add_argument("--model", choices=("HE1", "HB1"), help="brush model for calibration")
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument("--out", type=Path, help="new observation log file for a directly selected handle")
    destination.add_argument("--archive", type=Path, help="save observations in per-handle folders")
    args = parser.parse_args(argv)
    if args.angles and (args.archive or args.out or args.speak):
        parser.error("--angles is visual practice only. Omit --archive, --out and --speak.")
    if args.family and (args.archive or args.calibrate):
        parser.error("--family uses its own captures folder and cannot be combined with --archive or --calibrate")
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
