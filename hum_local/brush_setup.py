"""Review one selected HE1 and choose a local person after disconnecting."""

import tkinter as tk
from tkinter import simpledialog, ttk


def describe_brush(report):
    versions = report["versions"]
    battery = report.get("battery") or {}
    percent = battery.get("percent")
    count = report.get("pending_classic_brushings")
    owner, profile = report.get("owner"), report.get("profile")
    return [
        ("Model", f"Hum Electric HE1    •    Firmware {versions['firmware']}    •    Hardware {versions['hardware']}"),
        ("Serial", "Ending in " + report["serial"].strip()[-4:]),
        ("Battery", "Unknown" if percent is None else f"{percent}%" + (" (charging)" if battery.get("charging") else "")),
        ("Pending files", "Unknown" if count is None else str(count)),
        ("Owner marker", "Unknown" if owner is None else "Wildcard (0)" if owner == 0 else "Nonzero"),
        ("Brush profile", {None: "Unknown", 0: "Zero", 1: "Shared (1)"}.get(profile, "Other")),
    ]


class AddBrushDialog(simpledialog.Dialog):
    def __init__(self, parent, label, report, people):
        self.label, self.report, self.people = label, report, tuple(people)
        super().__init__(parent, title="Add brush to this computer")

    def body(self, master):
        panel = ttk.Frame(master, padding=(16, 12, 16, 0))
        panel.pack(fill="both")
        ttk.Label(panel, text=self.label, wraplength=420, font="TkHeadingFont").pack(anchor="w")
        details = ttk.Frame(panel, padding=(0, 10))
        details.pack(anchor="w")
        for row, (title, value) in enumerate(describe_brush(self.report)):
            ttk.Label(details, text=title).grid(row=row, column=0, sticky="w", padx=(0, 18))
            ttk.Label(details, text=value, wraplength=320).grid(row=row, column=1, sticky="w")
        ttk.Label(panel, text="Who will use this brush?", font="TkHeadingFont").pack(anchor="w")
        self.label_text = tk.StringVar(master=panel)
        self.person = ttk.Combobox(panel, values=self.people, textvariable=self.label_text)
        self.person.pack(fill="x", pady=5)
        ttk.Label(panel, text="Choose a person or type a new label. This saves a local assignment for "
                  "future coaching only. Setup sends no settings and reads no recordings. "
                  "These readings cannot establish previous use.", wraplength=420).pack(anchor="w")
        return self.person

    def buttonbox(self):
        bar = ttk.Frame(self, padding=(20, 8, 20, 14))
        bar.pack(fill="x")
        save = ttk.Button(bar, text="Add brush", command=self.ok)
        save.pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.cancel).pack(side="right", padx=8)
        self.bind("<Escape>", self.cancel)
        self.label_text.trace_add("write", lambda *_: save.configure(
            state="normal" if self.label_text.get().strip() else "disabled"))
        save.configure(state="disabled")

    def apply(self):
        self.result = self.person.get().strip()
