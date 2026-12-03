"""Browse saved brushing history in a local desktop window."""

import argparse
import csv
from datetime import date, datetime
from math import isfinite
from pathlib import Path
from queue import Empty, SimpleQueue
import sqlite3
from threading import Thread
import struct
import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk

from .history_archive import ARCHIVE_SCORE_SOURCE
from .iphone_coach_history import HE1_MODEL_CODE
from .protocol import MODEL_NAMES
from .timeline import (COACH_OBSERVED, COACH_RECORDING, FIELDS, ROOM_ORPHAN_SOURCE, STORED_ACTIVITY_FIELDS,
                       UNRECOGNIZED_STORED, report_columns, roster_handles, timeline)
from .watch_history import WATCH_SOURCE
from .weekly_email import read_recaps, read_recaps_csv, write_recaps_csv


PAPER = "#f3faf7"
INK = "#17392e"
MUTED = "#48645b"
ACCENT = "#17614f"
MISSING = "—"
ALL_PEOPLE = "All people"
ALL_SOURCES = "All sources"
CHECKUP_ARCHIVE = "check-up archive"
HUM_ARCHIVE = "Hum archive"
HEALTH_EXPORT = "Apple Health export"
ANDROID_ROOM = "Android Room history"
IPHONE_EXPORT = "iPhone export"
IPHONE_COACH = "iPhone coach backup"
WATCH_CORE = "Apple Watch database"
DB_FILETYPES = [("SQLite archives", "*.sqlite3 *.sqlite *.db"), ("All files", "*")]
DURATION_FIELDS = (
    ("checkup_duration_seconds", 1, "Displayed check-up duration"),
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
    person = record.get("person") or record.get("checkup_person")
    if person:
        return f"Person · {person}", person
    alias = record.get("profile")
    if alias and record.get("source") not in (WATCH_SOURCE, COACH_OBSERVED, COACH_RECORDING):
        kind = "Profile" if record.get("source") == "Apple Health" else "Handle"
        label = f"{kind} · {alias}"
        return label, label
    return "Unassigned", "Unassigned"


def _when(record):
    day_only = None
    fields = DATE_FIELDS
    if record.get("source") == "Colgate check-up":
        fields = (("checkup_recorded_at", "Displayed check-up date"),)
    elif record.get("source") == WATCH_SOURCE:
        fields = (("watch_date", "Watch saved date"),
                  ("watch_created_by_user_at", "Watch saved creation date"),
                  ("watch_assigned_date", "Watch saved calendar date"),
                  ("watch_end_date", "Watch saved end"))
    elif record.get("source") == COACH_RECORDING:
        fields = (("start_utc", "Brush recording timestamp"), ("coach_saved_at", "Saved to the iPhone"))
    for key, label in fields:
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
        display = local.strftime("%d %b %Y, %H:%M")
        if key == "checkup_recorded_at":
            display = value.strftime("%d %b %Y, %H:%M")
            if value.utcoffset() is not None:
                display += " " + value.isoformat(timespec="minutes").split("T")[1][5:]
        return local.toordinal(), time_of_day, display, label, raw
    return day_only or (0, -1, MISSING, "Date unavailable", "")


def _duration(record):
    fields = DURATION_FIELDS
    if record.get("source") == WATCH_SOURCE:
        fields = (("watch_elapsed_seconds", 1, "Elapsed interval between saved Watch dates"),)
    for key, divisor, label in fields:
        try:
            seconds = float(record.get(key, "")) / divisor
        except (TypeError, ValueError, OverflowError):
            continue
        if not isfinite(seconds) or seconds < 0:
            continue
        minutes, remainder = divmod(round(seconds, 3), 60)
        shown = f"{int(minutes)}m {remainder:g}s" if minutes else f"{remainder:g}s"
        return shown, f"{label} · {seconds:g} s"
    raw = record.get("watch_reported_duration")
    if record.get("source") == WATCH_SOURCE and raw not in (None, ""):
        return MISSING, f"Watch reported duration · {raw} (unit unverified)"
    return MISSING, "Duration unavailable"


def _coverage(record):
    if record.get("source") == WATCH_SOURCE:
        return MISSING, "Watch surface coverage unavailable"
    displayed = record.get("checkup_coverage_percent")
    if displayed not in (None, ""):
        return f"{displayed}%", f"{displayed}% · Displayed check-up coverage"
    if record.get("source") == "Colgate check-up" and record.get("checkup_image"):
        return "See screenshot", "See the original check-up screenshots for coverage. No percentage was entered."
    model_percent = record.get("archive_default_checkup_percent")
    if record.get("archive_score_source") == ARCHIVE_SCORE_SOURCE and model_percent not in (None, ""):
        return f"{model_percent}%", f"{model_percent}% · Estimated coverage from {ARCHIVE_SCORE_SOURCE}"
    percent = record.get("default_checkup_percent")
    if percent not in (None, ""):
        return f"{percent}%", f"{percent}% · Recomputed with the default Android scoring rule"
    surfaces = record.get("ios_surfaces_with_times")
    if surfaces in (None, ""):
        surfaces = record.get("surfaces_with_times")
    if surfaces not in (None, ""):
        return f"{surfaces} surfaces", f"{surfaces} surfaces have saved time data"
    if record.get("source") == "stored legacy" and record.get("surface_times"):
        return "Surface times", "Times assigned to the device's primary zones"
    if "unsupported" in (record.get("ios_coverage_status"), record.get("coverage_status")):
        return "Unreadable", "This record contains a coverage format the reader could not decode"
    return MISSING, "Coverage unavailable"


def _stored_activity(record):
    """Show the brush's saved activity flags without interpreting mouth coverage."""
    if record.get("source") not in {"stored Classic", "stored Glimmer", COACH_RECORDING}:
        return ()
    try:
        values = tuple(float(record.get(field, "")) for field in STORED_ACTIVITY_FIELDS)
    except (TypeError, ValueError, OverflowError):
        return ()
    if any(not isfinite(value) or value < 0 for value in values):
        return ()
    span, inactive, pauses, pause_seconds, bouts, longest = values
    if not pauses.is_integer() or not bouts.is_integer():
        return ()
    activity = [
        f"Brush recording · {span:g} s total span, {inactive:g} s inactive",
        f"Active stretches · {bouts:g} (longest {longest:g} s)",
        f"Internal pauses · {pauses:g} ({pause_seconds:g} s)",
    ]
    if inactive > pause_seconds:
        activity.append(f"Inactive time outside internal pauses · {inactive - pause_seconds:g} s")
    return activity


def _timeline_records(path, kind, roster, on_coach_warning=None):
    include_surfaces = kind in {"capture folder", ANDROID_ROOM, IPHONE_EXPORT, HUM_ARCHIVE, IPHONE_COACH}
    include_activity = kind in {"capture folder", HUM_ARCHIVE, IPHONE_COACH}
    include_archive_scores = kind in {HUM_ARCHIVE, IPHONE_COACH}
    columns = report_columns(roster=roster is not None, android_room=kind == ANDROID_ROOM,
                             ios_realm=kind == IPHONE_EXPORT, apple_health=kind == HEALTH_EXPORT,
                             checkups=kind == CHECKUP_ARCHIVE, watch_coredata=kind == WATCH_CORE,
                             iphone_coach=kind == IPHONE_COACH,
                             include_surfaces=include_surfaces, include_activity=include_activity,
                             include_archive_scores=include_archive_scores)
    rows = timeline(path if kind == "capture folder" else None, roster,
                    archives=(path,) if kind == HUM_ARCHIVE else (),
                    android_room=(path,) if kind == ANDROID_ROOM else (),
                    ios_realm=(path,) if kind == IPHONE_EXPORT else (),
                    apple_health=((None, path),) if kind == HEALTH_EXPORT else (),
                    checkups=(path,) if kind == CHECKUP_ARCHIVE else (),
                    watch_coredata=(path,) if kind == WATCH_CORE else (),
                    iphone_coach=path if kind == IPHONE_COACH else None,
                    include_surfaces=include_surfaces, include_activity=include_activity,
                    include_archive_scores=include_archive_scores,
                    on_coach_warning=on_coach_warning)
    return [dict(zip(columns, row, strict=True)) for row in rows]


def _read_phone_records(path, kind, roster, request):
    try:
        if kind == IPHONE_COACH:
            notices = []
            request.put((_timeline_records(path, kind, roster, notices.append), None, notices))
        else:
            request.put((_timeline_records(path, kind, roster), None))
    except (OSError, ValueError, sqlite3.Error) as error:
        request.put((None, str(error)))


class HistoryWindow:
    def __init__(self, root, roster=None):
        self.root = root
        self.roster = roster
        self.records = []
        self.visible = {}
        self.report_title = ""
        self.loaded_input = None
        self.phone_request = None
        self.import_notices = ()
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
        ttk.Button(heading, text="Record check-up…", command=self.record_checkup,
                   style="History.Open.TButton").pack(side="right")
        ttk.Button(heading, text="Open check-ups…", command=self.open_checkups,
                   style="History.TButton").pack(side="right", padx=6)
        actions = tk.Frame(root, bg=PAPER)
        actions.pack(fill="x", padx=24, pady=(0, 12))
        for text, command, button_style in (
            ("Open report…", self.open_report, "History.Open.TButton"),
            ("Open captures…", self.open_captures, "History.TButton"),
            ("Open archive…", self.open_archive, "History.TButton"),
        ):
            ttk.Button(actions, text=text, style=button_style, command=command).pack(side="left", padx=(0, 6))
        exports = ttk.Menubutton(actions, text="Open phone history", padding=(10, 7))
        menu = tk.Menu(exports, tearoff=False)
        menu.add_command(label="Hum Coach iPhone backup…", command=self.open_iphone_coach)
        menu.add_command(label="iPhone Realm export…", command=self.open_iphone)
        menu.add_command(label="Apple Health export…", command=self.open_apple_health)
        menu.add_command(label="Apple Watch database…", command=self.open_watch)
        menu.add_command(label="Android database or export…", command=self.open_android)
        exports.configure(menu=menu)
        exports.pack(side="left")
        ttk.Button(actions, text="Weekly recaps…", command=self.open_weekly_recaps,
                   style="History.TButton").pack(side="left", padx=(6, 0))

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
        self.save_image_button = ttk.Button(panel, text="Save original screenshot…",
                                            command=self.export_screenshot, style="History.TButton")
        self.save_record_button = ttk.Button(panel, text="Save original recording…",
                                             command=self.export_recording, style="History.TButton")
        self.surface_button = ttk.Button(panel, text="View surface times…",
                                         command=self.show_surfaces, style="History.TButton")
        panel.bind("<Configure>", lambda event: detail.configure(wraplength=max(1, event.width - 28)))

    def load_records(self, records, title, notices=()):
        self.loaded_input = None
        self.import_notices = tuple(notices)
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
        notice = " · Backup has notices" if self.import_notices else ""
        self.status.set(f"{self.report_title} · {len(self.visible)} of {len(self.records)} records{notice}")
        self.show_detail()

    def show_detail(self, event=None):
        self.save_image_button.pack_forget()
        self.save_record_button.pack_forget()
        self.surface_button.pack_forget()
        selection = self.table.selection()
        if not selection or selection[0] not in self.visible:
            message = "Select a session to see its details." if self.visible else "No sessions to show."
            self.detail.set("\n".join((message, *self.import_notices)))
            return
        record = self.visible[selection[0]]
        _, _, _, date_label, raw_date = _when(record)
        date_detail = f"{date_label} · {raw_date}" if raw_date else date_label
        source = record.get("source") or "Unknown source"
        notes = [source, date_detail, _duration(record)[1], _coverage(record)[1], *_stored_activity(record)]
        if record.get("archive_score_source") == ARCHIVE_SCORE_SOURCE:
            try:
                seconds = float(record.get("archive_model_duration_ms", "")) / 1000
            except (TypeError, ValueError, OverflowError):
                seconds = None
            if seconds is not None and isfinite(seconds) and seconds >= 0:
                notes.append(f"Model-processed duration · {seconds:g} s")
        image_count = str(record.get("checkup_image_count") or 1)
        multiple = image_count.isdecimal() and image_count not in {"0", "1"}
        if record.get("checkup_image"):
            notes.append(f"{image_count} original screenshots · {record['checkup_image']} first" if multiple else
                         f"Original screenshot · {record['checkup_image']}")
        if self.loaded_input and self.loaded_input[1] == CHECKUP_ARCHIVE and record.get("checkup_row"):
            self.save_image_button.configure(text="Save original screenshots (.zip)…" if multiple
                                             else "Save original screenshot…")
            self.save_image_button.pack(anchor="w", padx=14, pady=(0, 10))
        if source != WATCH_SOURCE and isinstance(record.get("surface_times"), list) and record["surface_times"]:
            self.surface_button.pack(anchor="w", padx=14, pady=(0, 10))
        if self._recording_receipt_id(record) is not None:
            self.save_record_button.pack(anchor="w", padx=14, pady=(0, 10))
        status = record.get("status")
        if status == "interrupted":
            notes.append("The motor observation was interrupted.")
        elif status == "capture ended without a stop":
            notes.append("The capture ended before the motor stop was observed.")
        elif source == UNRECOGNIZED_STORED:
            notes.append(status or "The stored file layout is unsupported.")
        if source in (COACH_OBSERVED, COACH_RECORDING) and record.get("coach_brush_name"):
            brush_id = record.get("profile") or ""
            notes.append(f"{record['coach_brush_name']} · {brush_id[-4:]}" if brush_id else record["coach_brush_name"])
        model_code = str(record.get("coach_brush_model_code", ""))
        if source == COACH_RECORDING and len(model_code) <= 3 and model_code.isdecimal():
            code = int(model_code)
            model = "Hum Electric HE1" if code == HE1_MODEL_CODE else MODEL_NAMES.get(code)
            notes.append(f"Brush model · {model} (BLE code {code})" if model else f"Brush model · BLE code {code}")
        if source == COACH_RECORDING and record.get("coach_frame_suffix") == ".bin":
            notes.append(status or "Original file saved. Its internal format is unavailable.")
        if str(record.get("room_locally_deleted")) == "1":
            notes.append("Marked deleted in the app cache")
        if str(record.get("room_fake_brushing")) == "1":
            notes.append("Marked as a test session")
        if source == ROOM_ORPHAN_SOURCE:
            assigned = record.get("room_profile_id")
            notes.append(f"Saved Android profile assignment · {assigned}" if assigned not in (None, "")
                         else "No profile assignment saved in Android")
        if record.get("apple_health_source_name"):
            name, version = record["apple_health_source_name"], record.get("apple_health_source_version")
            notes.append(f"Written to Apple Health by {name}" + (f" · {version}" if version else ""))
        metadata_count = str(record.get("apple_health_metadata_count") or "")
        if metadata_count.isdecimal() and int(metadata_count) > 0:
            notes.append(f"Metadata entries in export · {metadata_count}")
        if source == WATCH_SOURCE:
            raw_duration = record.get("watch_reported_duration")
            if record.get("watch_elapsed_seconds") not in (None, "") and raw_duration not in (None, ""):
                notes.append(f"Watch reported duration · {raw_duration} (unit unverified)")
            payload_bytes = record.get("watch_saved_payload_bytes")
            if payload_bytes not in (None, ""):
                unit = "byte" if str(payload_bytes) == "1" else "bytes"
                notes.append(f"Saved Watch payload · {payload_bytes} {unit}")
        provenance = record.get("file")
        if provenance:
            line = record.get("source_line")
            health_record = record.get("apple_health_record")
            room_row = record.get("room_row_id")
            location = ""
            if line:
                location = f"Line {line}"
            elif health_record:
                location = f"Toothbrushing record {health_record}"
            elif room_row not in (None, ""):
                location = f"Room row {room_row}"
            elif source == WATCH_SOURCE and record.get("watch_row_id") not in (None, ""):
                location = f"Watch row {record['watch_row_id']}"
            notes.append(f"{provenance} · {location}" if location else provenance)
        self.detail.set("\n".join(("   |   ".join(notes[:4]), *notes[4:], *self.import_notices)))

    def show_surfaces(self):
        selection = self.table.selection()
        record = self.visible.get(selection[0], {}) if selection else {}
        times = record.get("surface_times")
        if not isinstance(times, list) or not times:
            return
        window = tk.Toplevel(self.root)
        window.title("Brushing surface times")
        window.transient(self.root)
        window.bind("<Escape>", lambda event: window.destroy())
        window.minsize(425, 300)
        ttk.Label(window, text=f"{_person(record)[1]}   ·   {_when(record)[2]}   ·   {record['source']}",
                  padding=(12, 10)).pack(fill="x")
        panel = ttk.Frame(window, padding=(12, 0, 12, 12))
        panel.pack(fill="both", expand=True)
        columns = ("surface", "time")
        if record["source"] != "stored legacy":
            columns += ("expected", "passes")
        table = ttk.Treeview(panel, columns=columns, show="headings", height=12, style="History.Treeview")
        scroll = ttk.Scrollbar(panel, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(side="left", expand=True, fill="both")
        model_times = record.get("archive_score_source") == ARCHIVE_SCORE_SOURCE
        time_heading = ("Model-assigned time", 132) if model_times else ("Recorded time", 120)
        headings = (("Surface", 230), time_heading, ("Saved goal", 115), ("Passes", 75))
        for column, (label, width) in zip(columns, headings):
            table.heading(column, text=label)
            table.column(column, anchor="w" if column == "surface" else "e", width=width, stretch=column == "surface")
        for row in times:
            recorded = f"{row.effective_ms / 1000:g} s" if row.effective_ms is not None else MISSING
            expected = f"{row.expected_ms / 1000:g} s" if row.expected_ms is not None else MISSING
            passes = row.passes if row.passes is not None else MISSING
            values = (row.surface, recorded, expected, passes)
            table.insert("", "end", values=values[:len(columns)])
        return table

    def _load(self, path, kind):
        self.phone_request = None
        if kind in {HEALTH_EXPORT, ANDROID_ROOM, WATCH_CORE, IPHONE_COACH}:
            self._start_phone_import(path, kind)
            return True
        try:
            records = read_report(path) if kind == "report" else _timeline_records(path, kind, self.roster)
            self.load_records(records, path.name)
            self.loaded_input = path, kind
            return True
        except (OSError, ValueError, sqlite3.Error) as error:
            messagebox.showerror("Could not open brushing history", str(error), parent=self.root)
            return False

    def _start_phone_import(self, path, kind):
        request = SimpleQueue()
        self.phone_request = path, kind, request
        self.status.set(f"Reading toothbrushing records from {path.name}…")
        Thread(target=_read_phone_records, args=(path, kind, self.roster, request), daemon=True).start()
        self._finish_phone_import(request)

    def _finish_phone_import(self, request):
        if not self.phone_request or self.phone_request[2] is not request:
            return  # A newer file was selected while this export was being read.
        try:
            records, error, *metadata = request.get_nowait()
        except Empty:
            self.root.after(60, self._finish_phone_import, request)
            return
        path, kind, _ = self.phone_request
        self.phone_request = None
        if error is not None:
            self.status.set(f"Could not open {path.name}")
            messagebox.showerror(f"Could not open {kind}", error, parent=self.root)
            return
        if metadata:
            self.load_records(records, path.name, metadata[0])
        else:
            self.load_records(records, path.name)
        self.loaded_input = path, kind

    def open_report(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a Hum Local report",
                                              filetypes=[("Hum Local CSV", "*.csv"), ("All files", "*")])
        if filename:
            self._load(Path(filename), "report")

    def open_weekly_recaps(self):
        filename = filedialog.askopenfilename(
            parent=self.root, title="Open saved Colgate weekly recaps",
            filetypes=[("Weekly recaps", "*.csv *.eml *.mbox"), ("All files", "*")])
        if filename:
            return WeeklyRecapWindow(self.root, Path(filename))

    def open_captures(self):
        folder = filedialog.askdirectory(parent=self.root, title="Open a folder of brush captures", mustexist=True)
        if folder:
            self._load(Path(folder), "capture folder")

    def open_archive(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a Hum Local brushing archive",
                                              filetypes=[("SQLite archives", "*.sqlite3 *.sqlite *.db"),
                                                         ("All files", "*")])
        if filename:
            self._load(Path(filename), HUM_ARCHIVE)

    def _archive_receipt_id(self, record):
        if not self.loaded_input or self.loaded_input[1] != HUM_ARCHIVE:
            return None
        prefix = f"{self.loaded_input[0]} (receipt "
        location = record.get("file") or ""
        if location.startswith(prefix) and location.endswith(")"):
            number = location[len(prefix):-1]
            if number.isascii() and number.isdecimal():
                return int(number)
        return None

    def _recording_receipt_id(self, record):
        if self.loaded_input and self.loaded_input[1] == IPHONE_COACH:
            return record.get("coach_record_id") if record.get("source") == COACH_RECORDING else None
        return self._archive_receipt_id(record)

    def export_recording(self):
        selection = self.table.selection()
        record = self.visible.get(selection[0], {}) if selection else {}
        identifier = self._recording_receipt_id(record)
        if identifier is None:
            return
        archive, kind = self.loaded_input
        unknown = record.get("source") == UNRECOGNIZED_STORED or record.get("coach_frame_suffix") == ".bin"
        suffix = ".bin" if unknown else ".brush"
        if kind == IPHONE_COACH:
            from .iphone_coach_history import export_record
            suggested = f"hum-{identifier[-64:-52]}{suffix}"
        else:
            from .history_archive import export_record
            suggested = f"record-{identifier:06d}{suffix}"
        filename = filedialog.asksaveasfilename(parent=self.root, title="Save original recording",
                                                initialfile=suggested, defaultextension=suffix)
        if filename:
            try:
                export_record(archive, identifier, Path(filename))
                self.status.set(f"Saved {Path(filename).name}")
            except (OSError, ValueError, sqlite3.Error) as error:
                messagebox.showerror("Could not save recording", str(error), parent=self.root)

    def open_checkups(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a check-up archive", filetypes=DB_FILETYPES)
        if filename:
            self._load(Path(filename), CHECKUP_ARCHIVE)

    def record_checkup(self):
        archive = self.loaded_input[0] if self.loaded_input and self.loaded_input[1] == CHECKUP_ARCHIVE else None
        return CheckupDialog(self, archive)

    def show_saved_checkup(self, path, row_id):
        if self._load(path, CHECKUP_ARCHIVE):
            for item, record in self.visible.items():
                if str(record.get("checkup_row")) == str(row_id):
                    self.table.selection_set(item)
                    self.table.see(item)
                    self.show_detail()
                    break
        else:
            self.status.set(f"Saved check-up {row_id} to {path.name}. Reopen the archive to view it.")

    def export_screenshot(self):
        from .checkups import save_screenshot, save_screenshots_zip

        selection = self.table.selection()
        if not selection or not self.loaded_input or self.loaded_input[1] != CHECKUP_ARCHIVE:
            return
        record = self.visible.get(selection[0], {})
        if not record.get("checkup_row"):
            return
        multiple = int(record.get("checkup_image_count") or 1) > 1
        original = Path(record["checkup_image"])
        suggested = f"{original.stem}-views.zip" if multiple else original.name
        filename = filedialog.asksaveasfilename(parent=self.root, title="Save original screenshots" if multiple
                                                else "Save original screenshot", initialfile=suggested)
        if filename:
            try:
                export = save_screenshots_zip if multiple else save_screenshot
                export(self.loaded_input[0], int(record["checkup_row"]), Path(filename))
                self.status.set(f"Saved {Path(filename).name}")
            except (OSError, ValueError, sqlite3.Error) as error:
                messagebox.showerror("Could not save screenshot", str(error), parent=self.root)

    def open_iphone(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a saved iPhone brushing export",
                                              filetypes=[("iPhone brushing rows", "*.jsonl"), ("All files", "*")])
        if filename:
            self._load(Path(filename), IPHONE_EXPORT)

    def open_iphone_coach(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a Hum Coach iPhone history backup",
                                              filetypes=[("Hum Coach backup", "*.json"), ("All files", "*")])
        if filename:
            self._load(Path(filename), IPHONE_COACH)

    def open_android(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a saved Android database or export",
                                              filetypes=[("Android history", "*.db *.sqlite *.sqlite3 *.jsonl kolibree-room-db"),
                                                         ("All files", "*")])
        if filename:
            self._load(Path(filename), ANDROID_ROOM)

    def open_watch(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a saved Apple Watch database",
                                              filetypes=DB_FILETYPES)
        if filename:
            self._load(Path(filename), WATCH_CORE)

    def open_apple_health(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open an Apple Health export",
                                              filetypes=[("Apple Health exports", "*.zip *.xml *.csv *.jsonl"),
                                                         ("All files", "*")])
        if filename:
            self._load(Path(filename), HEALTH_EXPORT)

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
        if self.phone_request and self.phone_request[1] == IPHONE_COACH:
            return
        if self.phone_request and self.phone_request[1] in {ANDROID_ROOM, WATCH_CORE}:
            self._load(*self.phone_request[:2])
            return
        if self.loaded_input and self.loaded_input[1] not in {"report", HEALTH_EXPORT, IPHONE_COACH}:
            if not self._load(*self.loaded_input):
                self.roster = previous
        else:
            self.status.set("Roster selected for local history files.")


class WeeklyRecapWindow(tk.Toplevel):
    def __init__(self, parent, path):
        super().__init__(parent)
        self.title("Hum Local · Colgate weekly recaps")
        self.transient(parent)
        self.minsize(940, 330)
        self.bind("<Escape>", lambda event: self.destroy())
        self.recaps = []
        self.request = SimpleQueue()
        self.status = tk.StringVar(self, value=f"Reading {path.name}…")
        ttk.Label(self, textvariable=self.status, padding=(12, 10)).pack(fill="x")
        panel = ttk.Frame(self, padding=(12, 0, 12, 0))
        panel.pack(fill="both", expand=True)
        headings = (
            ("Period", 222), ("Avg. coverage", 110), ("Avg. duration", 110),
            ("Brushings per day", 132), ("Smile points", 98), ("Offline brushings", 130), ("Activities", 80),
        )
        columns = ("period", "coverage", "duration", "frequency", "points", "offline", "activities")
        self.table = ttk.Treeview(panel, columns=columns, show="headings", height=11, style="History.Treeview")
        scroll = ttk.Scrollbar(panel, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        for column, (label, width) in zip(columns, headings, strict=True):
            self.table.heading(column, text=label)
            self.table.column(column, width=width, minwidth=width, anchor="w" if column == "period" else "e",
                              stretch=column == "period")
        self.table.tag_configure("alternate", background="#f4f8f6")
        footer = ttk.Frame(self, padding=12)
        footer.pack(fill="x")
        ttk.Label(footer, text="Colgate reported these figures for each period. Profile assignment is unverified.").pack(
            side="left")
        self.save_button = ttk.Button(footer, text="Save CSV…", command=self.save_csv, state="disabled",
                                      style="History.TButton")
        self.save_button.pack(side="right")
        self.poll = None
        Thread(target=self.read_file, args=(path, self.request), daemon=True).start()
        self.finish_read()

    @staticmethod
    def read_file(path, request):
        try:
            read = read_recaps_csv if path.suffix.lower() == ".csv" else read_recaps
            request.put((read(path), None))
        except (OSError, ValueError) as error:
            request.put(([], str(error)))

    def finish_read(self):
        self.poll = None
        try:
            recaps, error = self.request.get_nowait()
        except Empty:
            self.poll = self.after(60, self.finish_read)
            return
        if error is not None:
            self.status.set("Could not open the weekly recaps.")
            messagebox.showerror("Could not open weekly recaps", error, parent=self)
            return
        self.recaps = sorted(recaps, key=lambda recap: (recap.week_end, recap.week_start), reverse=True)
        for index, recap in enumerate(self.recaps):
            minutes, seconds = divmod(recap.average_duration_seconds, 60)
            values = (f"{recap.week_start} to {recap.week_end}", f"{recap.average_coverage_percent:g}%",
                      f"{minutes}:{seconds:02d}", str(recap.average_frequency_per_day), recap.smile_points,
                      recap.offline_brushings, recap.brushing_activities)
            self.table.insert("", "end", values=values, tags=("alternate",) if index % 2 else ())
        self.status.set(f"Showing {len(self.recaps)} weekly recap" + ("" if len(self.recaps) == 1 else "s"))
        if self.recaps:
            self.save_button.configure(state="normal")

    def save_csv(self):
        filename = filedialog.asksaveasfilename(parent=self, title="Save a copy of the weekly recaps",
                                                initialfile="colgate-weekly-recaps.csv", defaultextension=".csv",
                                                filetypes=[("CSV files", "*.csv")])
        if not filename:
            return
        path = Path(filename)
        try:
            with path.open("x", encoding="utf-8", newline="") as stream:
                write_recaps_csv(self.recaps, stream)
            self.status.set(f"Saved {len(self.recaps)} to {path.name}")
        except OSError as error:
            messagebox.showerror("Could not save weekly recaps", str(error), parent=self)

    def destroy(self):
        if self.poll is not None:
            self.after_cancel(self.poll)
        super().destroy()


class CheckupDialog(tk.Toplevel):
    def __init__(self, viewer, archive):
        super().__init__(viewer.root)
        self.viewer = viewer
        self.archive = archive
        self.images = ()
        self.title("Record a Colgate check-up")
        self.transient(viewer.root)
        self.configure(bg=PAPER)
        self.resizable(False, False)
        form = tk.Frame(self, bg=PAPER, padx=18, pady=16)
        form.pack(fill="both", expand=True)
        self.archive_label = tk.StringVar(self, value=archive.name if archive else "Choose a private archive")
        self.image_label = tk.StringVar(self, value="Choose one or more views of this check-up")
        self.fields = {}

        def label(text, row):
            tk.Label(form, text=text, anchor="w", bg=PAPER, fg=INK).grid(row=row, column=0, sticky="w",
                                                                       padx=(0, 12), pady=5)

        label("Archive", 0)
        tk.Label(form, textvariable=self.archive_label, anchor="w", bg=PAPER, fg=MUTED,
                 wraplength=330).grid(row=0, column=1, columnspan=2, sticky="w")
        ttk.Button(form, text="Open existing…", command=self.choose_existing).grid(row=1, column=1, sticky="ew")
        ttk.Button(form, text="Create new…", command=self.choose_new).grid(row=1, column=2, sticky="ew")
        for row, (key, caption) in enumerate((
                ("person", "Person"),
                ("recorded_at", "Displayed date and time (optional)"),
                ("duration", "Displayed duration (seconds or m:ss)"),
                ("coverage", "Displayed coverage % (optional)")), start=2):
            label(caption, row)
            value = tk.StringVar(self)
            self.fields[key] = value
            entry = ttk.Entry(form, textvariable=value, width=34)
            entry.grid(row=row, column=1, columnspan=2, sticky="ew")
            if key == "person":
                entry.focus_set()
        tk.Label(form, text="Enter a date such as 2026-12-01 or 2026-12-01T20:15-08:00.",
                 bg=PAPER, fg=MUTED).grid(row=6, column=0, columnspan=3, sticky="w", pady=(2, 10))
        label("Screenshots", 7)
        ttk.Button(form, text="Choose images…", command=self.choose_images, takefocus=True).grid(
            row=7, column=1, columnspan=2, sticky="ew")
        tk.Label(form, textvariable=self.image_label, bg=PAPER, fg=MUTED, wraplength=440,
                 justify="left").grid(row=8, column=0, columnspan=3, sticky="w")
        self.preview = tk.Label(form, bg=PAPER)
        self.thumbnail = None
        buttons = tk.Frame(form, bg=PAPER)
        buttons.grid(row=10, column=0, columnspan=3, sticky="e", pady=(14, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left", padx=5)
        ttk.Button(buttons, text="Save check-up", style="History.Open.TButton", command=self.save,
                   takefocus=True).pack(side="left")
        self.bind("<Control-s>", lambda event: self.save())
        self.bind("<Escape>", lambda event: self.destroy())
        self.grab_set()

    def choose_existing(self):
        filename = filedialog.askopenfilename(parent=self, title="Choose a check-up archive", filetypes=DB_FILETYPES)
        if filename:
            self.archive = Path(filename)
            self.archive_label.set(self.archive.name)

    def choose_new(self):
        filename = filedialog.asksaveasfilename(parent=self, title="Create a check-up archive", filetypes=DB_FILETYPES,
                                                defaultextension=".sqlite3", confirmoverwrite=False)
        if filename:
            path = Path(filename)
            if path.exists():
                messagebox.showerror("Archive already exists", "Use Open existing to add to this archive.", parent=self)
                return
            self.archive = path
            self.archive_label.set(path.name)

    def choose_images(self):
        files = filedialog.askopenfilenames(parent=self, title="Choose screenshots from one check-up",
                                            filetypes=[("Screenshots", "*.png *.jpg *.jpeg *.heic *.heif"),
                                                       ("All files", "*")])
        if files:
            self.images = tuple(Path(name) for name in files)
            count = len(self.images)
            self.image_label.set(self.images[0].name if count == 1 else f"{count} views · {self.images[0].name} first")
            self.preview.grid_remove()
            self.preview.configure(image="")
            self.thumbnail = None
            first = self.images[0]
            if first.suffix.lower() == ".png":
                try:
                    with first.open("rb") as stream:
                        header = stream.read(24)
                    if len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
                        return
                    width, height = struct.unpack(">II", header[16:])
                    if not (0 < width <= 8192 and 0 < height <= 8192 and width * height <= 16_000_000):
                        return
                    original = tk.PhotoImage(master=self, file=str(first), format="png")
                    scale = max(1, (width + 239) // 240, (height + 179) // 180)
                    self.thumbnail = original.subsample(scale)
                except (OSError, tk.TclError):
                    return
                self.preview.configure(image=self.thumbnail)
                self.preview.grid(row=9, column=0, columnspan=3, sticky="w", pady=(5, 0))

    def save(self):
        from .checkups import add_checkup

        if not self.archive or not self.images:
            messagebox.showerror("Check-up needs a destination and images",
                                 "Choose an archive and at least one screenshot.", parent=self)
            return
        try:
            values = {key: var.get().strip() for key, var in self.fields.items()}
            row_id = add_checkup(self.archive, **values, screenshots=self.images)
        except (OSError, ValueError, sqlite3.Error) as error:
            messagebox.showerror("Could not record check-up", str(error), parent=self)
            return
        self.destroy()
        self.viewer.show_saved_checkup(self.archive, row_id)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--report", type=Path, help="open a saved Hum Local CSV report")
    start.add_argument("--captures", type=Path, help="open a directory of local capture subfolders")
    start.add_argument("--archive", type=Path, help="open a Hum Local brushing archive database")
    start.add_argument("--checkups", type=Path, help="open a Colgate check-up screenshot archive")
    start.add_argument("--apple-health", type=Path, help="open an Apple Health export and display its brushings")
    start.add_argument("--android-room", type=Path, help="open a saved Android database or brushing export")
    start.add_argument("--watch-coredata", type=Path, help="open a saved Apple Watch database")
    start.add_argument("--iphone-coach", type=Path, help="open a history backup from Hum Coach for iPhone")
    parser.add_argument("--roster", type=Path, help="optional family roster for local history files")
    options = parser.parse_args(argv)
    root = tk.Tk()
    window = HistoryWindow(root, options.roster)
    if options.report:
        root.after_idle(window._load, options.report, "report")
    elif options.archive:
        root.after_idle(window._load, options.archive, HUM_ARCHIVE)
    elif options.checkups:
        root.after_idle(window._load, options.checkups, CHECKUP_ARCHIVE)
    elif options.apple_health:
        root.after_idle(window._load, options.apple_health, HEALTH_EXPORT)
    elif options.android_room:
        root.after_idle(window._load, options.android_room, ANDROID_ROOM)
    elif options.watch_coredata:
        root.after_idle(window._load, options.watch_coredata, WATCH_CORE)
    elif options.iphone_coach:
        root.after_idle(window._load, options.iphone_coach, IPHONE_COACH)
    elif options.captures and options.captures.is_dir():
        root.after_idle(window._load, options.captures, "capture folder")
    root.mainloop()


if __name__ == "__main__":
    main()
