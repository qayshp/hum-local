"""Browse saved brushing history in a local desktop window."""

import argparse
import csv
from datetime import date, datetime
from math import isfinite
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk

from .timeline import FIELDS, report_columns, roster_handles, timeline


PAPER = "#f3faf7"
INK = "#17392e"
MUTED = "#48645b"
ACCENT = "#17614f"
MISSING = "—"
ALL_PEOPLE = "All people"
ALL_SOURCES = "All sources"
DURATION_FIELDS = (
    ("active_seconds", 1, "Motor time"),
    ("app_duration_seconds", 1, "Saved Android duration"),
    ("ios_duration_ms", 1000, "Saved iPhone duration"),
    ("apple_health_elapsed_seconds", 1, "Apple Health interval"),
)
DATE_FIELDS = (
    ("start_utc", "Recorded start"),
    ("ios_created_by_user_at", "Saved creation date"),
    ("ios_assigned_date", "Saved calendar date"),
    ("ios_end_date", "Saved end date"),
)


def read_report(path):
    """Read a Hum Local CSV while retaining the original history fields."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader, ())
            if not set(FIELDS).issubset(header) or len(set(header)) != len(header):
                raise ValueError("Expected a Hum Local CSV report with distinct column names.")
            records = []
            for values in reader:
                if not values:
                    continue
                if len(values) != len(header):
                    raise ValueError("A row does not match the report's columns.")
                records.append(dict(zip(header, values)))
            return records
        except (csv.Error, ValueError) as error:
            raise ValueError(f"{path.name}, line {reader.line_num or 1}. {error}") from error


def _person(record):
    person = record.get("person")
    if person:
        return f"Person · {person}", person
    alias = record.get("profile")
    if alias:
        kind = "Profile" if record.get("source") == "Apple Health" else "Handle"
        label = f"{kind} · {alias}"
        return label, label
    return "Unassigned", "Unassigned"


def _when(record):
    day_only = None
    for key, label in DATE_FIELDS:
        raw = record.get(key)
        if not raw:
            continue
        try:
            if len(raw) == 10:
                day = date.fromisoformat(raw)
                day_only = day_only or (day.toordinal(), -1, day.strftime("%d %b %Y"), label, raw)
                continue
            value = datetime.fromisoformat(raw)
            local = value.astimezone() if value.utcoffset() is not None else value
        except (TypeError, ValueError, OverflowError, OSError):
            continue
        time_of_day = local.hour * 3600 + local.minute * 60 + local.second + local.microsecond / 1e6
        return local.toordinal(), time_of_day, local.strftime("%d %b %Y, %H:%M"), label, raw
    return day_only or (0, -1, MISSING, "Date unavailable", "")


def _duration(record):
    for key, divisor, label in DURATION_FIELDS:
        try:
            seconds = float(record.get(key, "")) / divisor
        except (TypeError, ValueError, OverflowError):
            continue
        if not isfinite(seconds) or seconds < 0:
            continue
        minutes, remainder = divmod(round(seconds, 3), 60)
        shown = f"{int(minutes)}m {remainder:g}s" if minutes else f"{remainder:g}s"
        return shown, f"{label} · {seconds:g} s"
    return MISSING, "Duration unavailable"


def _coverage(record):
    percent = record.get("default_checkup_percent")
    if percent not in (None, ""):
        return f"{percent}%", f"{percent}% · Recomputed with the default Android scoring rule"
    surfaces = record.get("ios_surfaces_with_times") or record.get("surfaces_with_times")
    if surfaces not in (None, ""):
        return f"{surfaces} surfaces", f"{surfaces} surfaces have saved time data"
    if "unsupported" in (record.get("ios_coverage_status"), record.get("coverage_status")):
        return "Unreadable", "This record contains a coverage format the reader could not decode"
    return MISSING, "Coverage unavailable"


class HistoryWindow:
    def __init__(self, root, roster=None):
        self.root = root
        self.roster = roster
        self.records = []
        self.visible = {}
        self.report_title = ""
        self.loaded_input = None
        self.person_filter = tk.StringVar(value=ALL_PEOPLE)
        self.source_filter = tk.StringVar(value=ALL_SOURCES)
        self.status = tk.StringVar(value="Open a report or choose a folder of saved brush captures.")
        self.detail = tk.StringVar(value="Select a session to see its details.")

        root.title("Hum Local · Brushing history")
        root.configure(bg=PAPER)
        root.geometry("980x630")
        root.minsize(760, 480)
        available = set(font.families(root))
        family = next((name for name in ("Atkinson Hyperlegible Next", "Segoe UI") if name in available),
                      font.nametofont("TkDefaultFont").actual("family"))

        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("History.Treeview", background="white", fieldbackground="white", foreground=INK,
                        rowheight=32, font=(family, 11))
        style.configure("History.Treeview.Heading", background="#e1eee8", foreground=INK,
                        font=(family, 10, "bold"), padding=(9, 9))
        style.map("History.Treeview", background=[("selected", "#cfe6da")], foreground=[("selected", INK)])
        style.configure("History.TButton", padding=(10, 7), font=(family, 10))
        style.configure("History.Open.TButton", padding=(10, 7), font=(family, 10, "bold"),
                        background=ACCENT, foreground="white")
        style.map("History.Open.TButton", background=[("active", "#247764"), ("pressed", "#114a3d")])

        heading = tk.Frame(root, bg=PAPER)
        heading.pack(fill="x", padx=24, pady=(20, 8))
        tk.Label(heading, text="Brushing history", bg=PAPER, fg=INK,
                 font=(family, 24, "bold")).pack(side="left")
        actions = tk.Frame(root, bg=PAPER)
        actions.pack(fill="x", padx=24, pady=(0, 12))
        for text, command, button_style in (
            ("Open report…", self.open_report, "History.Open.TButton"),
            ("Open captures…", self.open_captures, "History.TButton"),
            ("Open archive…", self.open_archive, "History.TButton"),
            ("Open iPhone export…", self.open_iphone, "History.TButton"),
        ):
            ttk.Button(actions, text=text, style=button_style, command=command).pack(side="left", padx=(0, 6))

        filters = tk.Frame(root, bg=PAPER)
        filters.pack(fill="x", padx=24, pady=(0, 10))
        self.person_menu = ttk.Combobox(filters, textvariable=self.person_filter,
                                        values=(ALL_PEOPLE,), state="readonly", width=22)
        self.source_menu = ttk.Combobox(filters, textvariable=self.source_filter,
                                        values=(ALL_SOURCES,), state="readonly", width=21)
        for control in (self.person_menu, self.source_menu):
            control.pack(side="left", padx=(0, 8))
            control.bind("<<ComboboxSelected>>", self.refresh)
        ttk.Button(filters, text="Use roster…", style="History.TButton", command=self.open_roster).pack(side="right")
        tk.Label(filters, textvariable=self.status, anchor="w", bg=PAPER, fg=MUTED,
                 font=(family, 10)).pack(side="left", expand=True, fill="x", padx=(5, 0))

        table_frame = ttk.Frame(root)
        table_frame.pack(fill="both", expand=True, padx=24)
        columns = ("date", "person", "duration", "source", "coverage")
        self.table = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse",
                                  style="History.Treeview")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        for column, text, width, minimum in zip(
                columns, ("Date and time", "Person or brush", "Duration", "Source", "Coverage"),
                (190, 200, 100, 140, 120), (134, 124, 75, 110, 100), strict=True):
            self.table.heading(column, text=text, anchor="w")
            self.table.column(column, width=width, minwidth=minimum, anchor="w")
        self.table.tag_configure("alternate", background="#f4f8f6")
        self.table.bind("<<TreeviewSelect>>", self.show_detail)
        self.root.bind("<Control-o>", lambda event: self.open_report())

        panel = tk.Frame(root, bg="#e8f2ec")
        panel.pack(fill="x", padx=24, pady=(12, 20))
        detail = tk.Label(panel, textvariable=self.detail, anchor="w", justify="left", bg="#e8f2ec", fg=INK,
                          font=(family, 11), padx=14, pady=10)
        detail.pack(fill="x")
        panel.bind("<Configure>", lambda event: detail.configure(wraplength=max(1, event.width - 28)))

    def load_records(self, records, title):
        self.records = sorted(records, key=lambda record: _when(record)[:2], reverse=True)
        self.report_title = title
        people = sorted({_person(row)[0] for row in self.records}, key=str.casefold)
        sources = sorted({row.get("source") or "Unknown source" for row in self.records}, key=str.casefold)
        self.person_menu.configure(values=(ALL_PEOPLE, *people))
        self.source_menu.configure(values=(ALL_SOURCES, *sources))
        self.person_filter.set(ALL_PEOPLE)
        self.source_filter.set(ALL_SOURCES)
        self.refresh()

    def refresh(self, event=None):
        self.table.delete(*self.table.get_children())
        self.visible.clear()
        person, source = self.person_filter.get(), self.source_filter.get()
        for record in self.records:
            category, label = _person(record)
            origin = record.get("source") or "Unknown source"
            if person not in (ALL_PEOPLE, category) or source not in (ALL_SOURCES, origin):
                continue
            values = (_when(record)[2], label, _duration(record)[0], origin, _coverage(record)[0])
            entry = self.table.insert("", "end", values=values,
                                      tags=("alternate",) if len(self.visible) % 2 else ())
            self.visible[entry] = record
        self.status.set(f"{self.report_title} · {len(self.visible)} of {len(self.records)} sessions")
        self.show_detail()

    def show_detail(self, event=None):
        selection = self.table.selection()
        if not selection or selection[0] not in self.visible:
            self.detail.set("Select a session to see its details." if self.visible else "No sessions to show.")
            return
        record = self.visible[selection[0]]
        _, _, _, date_label, raw_date = _when(record)
        date_detail = f"{date_label} · {raw_date}" if raw_date else date_label
        source = record.get("source") or "Unknown source"
        notes = [source, date_detail, _duration(record)[1], _coverage(record)[1]]
        status = record.get("status")
        if status == "interrupted":
            notes.append("The motor observation was interrupted.")
        elif status == "capture ended without a stop":
            notes.append("The capture ended before the motor stop was observed.")
        if record.get("room_locally_deleted") == "1":
            notes.append("Marked deleted in the app cache")
        if record.get("room_fake_brushing") == "1":
            notes.append("Marked as a test session")
        provenance = record.get("file")
        if provenance:
            line = record.get("source_line")
            notes.append(f"{provenance} · Line {line}" if line else provenance)
        self.detail.set("\n".join(("   |   ".join(notes[:4]), *notes[4:])))

    def _load(self, path, kind):
        try:
            if kind == "report":
                records = read_report(path)
            else:
                ios = kind == "iPhone export"
                archive = kind == "Hum archive"
                rows = timeline(path if kind == "capture folder" else None, self.roster,
                                archives=(path,) if archive else (), ios_realm=(path,) if ios else ())
                columns = report_columns(roster=self.roster is not None, ios_realm=ios)
                records = [dict(zip(columns, row, strict=True)) for row in rows]
            self.load_records(records, path.name)
            self.loaded_input = path, kind
            return True
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not open brushing history", str(error), parent=self.root)
            return False

    def open_report(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a Hum Local report",
                                              filetypes=[("Hum Local CSV", "*.csv"), ("All files", "*")])
        if filename:
            self._load(Path(filename), "report")

    def open_captures(self):
        folder = filedialog.askdirectory(parent=self.root, title="Open a folder of brush captures", mustexist=True)
        if folder:
            self._load(Path(folder), "capture folder")

    def open_archive(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a Hum Local brushing archive",
                                              filetypes=[("SQLite archives", "*.sqlite3 *.sqlite *.db"),
                                                         ("All files", "*")])
        if filename:
            self._load(Path(filename), "Hum archive")

    def open_iphone(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a saved iPhone brushing export",
                                              filetypes=[("iPhone brushing rows", "*.jsonl"), ("All files", "*")])
        if filename:
            self._load(Path(filename), "iPhone export")

    def open_roster(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a family roster",
                                              filetypes=[("Family roster", "*.json"), ("All files", "*")])
        if not filename:
            return
        path = Path(filename)
        try:
            roster_handles(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not open family roster", str(error), parent=self.root)
            return
        previous, self.roster = self.roster, path
        if self.loaded_input and self.loaded_input[1] != "report":
            if not self._load(*self.loaded_input):
                self.roster = previous
        else:
            self.status.set("Roster selected for local history files.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--report", type=Path, help="open a saved Hum Local CSV report")
    start.add_argument("--captures", type=Path, help="open a directory of local capture subfolders")
    start.add_argument("--archive", type=Path, help="open a Hum Local brushing archive database")
    parser.add_argument("--roster", type=Path, help="optional family roster for local history files")
    options = parser.parse_args(argv)
    root = tk.Tk()
    window = HistoryWindow(root, options.roster)
    if options.report:
        root.after_idle(window._load, options.report, "report")
    elif options.archive:
        root.after_idle(window._load, options.archive, "Hum archive")
    elif options.captures and options.captures.is_dir():
        root.after_idle(window._load, options.captures, "capture folder")
    root.mainloop()


if __name__ == "__main__":
    main()
