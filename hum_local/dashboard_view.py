"""Family Coach dashboard. Only a validated snapshot is available to these controls."""

from collections import Counter, defaultdict
from statistics import mean
import tkinter as tk
from tkinter import ttk

from . import activities
from .consolidated_rows import STATES
from .dashboard import average, weeks
from .iphone_coach_history import CHECKUP_ENGINE
from .legacy_history import ZONES
from .reported_duration import seconds_text
from .surfaces import SurfaceTime


PAPER = "#f3faf7"
INK = "#17392e"
ACCENT = "#17614f"
MUTED = "#48645b"
SURFACES = [SurfaceTime(z, None, None, None).surface for z in ZONES]
PERIODS = ("All dates", "Latest 7 days", "Latest 30 days", "Latest 90 days", "Undated")
SOURCES = {"Sessions": "Brush sessions", "Recovered": "Recovered reports"}
SAVED = "Saved milliseconds"
REPORTED = "Reported seconds"


def mark_source(button, label, selected):
    # Aqua draws a native button surface even when Tk requests a dark fill.
    # Keep system text legible and identify the current view without color.
    if button.tk.call("tk", "windowingsystem") == "aqua":
        button.configure(text=("✓ " if selected else "") + label,
                         fg="systemControlTextColor", bg="systemWindowBackgroundColor")
    else:
        button.configure(text=label, bg=ACCENT if selected else "#e0efe8",
                         fg="white" if selected else INK)


def _time(ms):
    if ms is None:
        return "—"
    if 0 < ms < 10:
        return f"{ms:.3g} ms"
    return f"{ms / 1000:.2f} s"


def _percent(value):
    return "—" if value is None else f"{value:.1f}%"


def _mean_us(value):
    return _time(None if value is None else value / 1000)


def _mean(records, field, formatter=_time):
    value, n = average(field(r) for r in records)
    return f"{formatter(value)}  ({n}/{len(records)})"


def _choices(combo, labels, first):
    # Match by index, even when two people or handles have similar names.
    keys = sorted(labels, key=lambda k: (k in STATES, labels[k].casefold()))
    options = [first, *(labels[k] for k in keys)]
    counts = Counter(options)
    combo.configure(values=[s if counts[s] == 1 else f"{s} ({i})" for i, s in enumerate(options)])
    combo.current(0)
    return [None, *keys]


def _table(parent, widths):
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    table = ttk.Treeview(frame, columns=tuple(range(len(widths))), show="headings", height=4,
                         selectmode="browse", style="Family.Treeview")
    for i, width in enumerate(widths):
        table.column(i, width=width, minwidth=width, anchor="center" if i else "w")
    table.tag_configure("stripe", background="#f4f8f6")
    for orient in ("vertical", "horizontal"):
        vertical = orient == "vertical"
        bar = ttk.Scrollbar(frame, orient=orient, command=table.yview if vertical else table.xview)
        table.configure(**{"yscrollcommand" if vertical else "xscrollcommand": bar.set})
        bar.grid(row=0 if vertical else 1, column=1 if vertical else 0, sticky="nsew")
    table.grid(row=0, column=0, sticky="nsew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    return table


def _fill(table, headings, rows):
    table.delete(*table.get_children())
    for i, label in enumerate(headings):
        table.heading(i, text=label, anchor="center" if i else "w")
    for i, values in enumerate(rows):
        table.insert("", "end", values=values, tags=("stripe",) if i % 2 else ())
    table.yview_moveto(0)


class DashboardPane(tk.Frame):
    def __init__(self, root, datasets, open_rows):
        super().__init__(root, bg=PAPER)
        self.datasets = datasets
        self.open_rows = open_rows
        self.buttons = {}
        sources = tk.Frame(self, bg=PAPER)
        sources.pack(fill="x")
        for section, title in SOURCES.items():
            if section not in datasets:
                continue
            button = tk.Button(sources, text=title, relief="flat", bd=0, padx=10, pady=6,
                               command=lambda key=section: self.select(key))
            button.pack(side="left", padx=(0, 4))
            self.buttons[section] = button
        self.provenance = tk.Label(sources, fg=MUTED, bg=PAPER, justify="left", anchor="w")
        self.provenance.pack(side="left", fill="x", expand=True, padx=(8, 0))

        filters = tk.Frame(self, bg=PAPER)
        filters.pack(fill="x", pady=(10, 12))
        self.person_title = tk.Label(filters, text="Person", fg=MUTED, bg=PAPER)
        self.brush_title = tk.Label(filters, text="Brush", fg=MUTED, bg=PAPER)
        for i, (widget, weight) in enumerate((
                (self.person_title, 3), (self.brush_title, 3),
                (tk.Label(filters, text="Period", fg=MUTED, bg=PAPER), 2))):
            widget.grid(row=0, column=i, sticky="w")
            filters.columnconfigure(i, weight=weight)
        self.person, self.brush, self.period = [
            ttk.Combobox(filters, state="readonly", width=10) for _ in range(3)]
        for i, combo in enumerate((self.person, self.brush, self.period)):
            combo.grid(row=1, column=i, sticky="ew", padx=(0, 8))
            combo.bind("<<ComboboxSelected>>", self.update_results)
        self.duration_source = ttk.Combobox(filters, state="readonly", width=10)
        self.duration_source.bind("<<ComboboxSelected>>", self.update_results)
        self.activity_title = tk.Label(filters, text="Activity", fg=MUTED, bg=PAPER)
        self.activity = ttk.Combobox(filters, state="readonly", width=11)
        self.activity.bind("<<ComboboxSelected>>", self.update_results)
        self.filters = filters
        self.reset = ttk.Button(filters, text="Reset", width=7, command=lambda: self.select(self.section))
        self.reset.grid(row=1, column=4, padx=(0, 8))
        self.open = ttk.Button(filters, text="View records", command=lambda: open_rows(self.section, self.records))
        self.open.grid(row=1, column=5)

        summary = tk.Frame(self, bg=PAPER)
        summary.pack(fill="x")
        self.metrics = []
        for i in range(4):
            card = tk.Frame(summary, bg="white", padx=9, pady=7)
            card.grid(row=0, column=i, sticky="nsew", padx=(6 if i else 0, 0))
            summary.columnconfigure(i, weight=1, uniform="metric")
            value = tk.Label(card, bg="white", fg=ACCENT, anchor="w", font=("Segoe UI", 15, "bold"))
            value.pack(fill="x")
            caption = tk.Label(card, bg="white", fg=MUTED, anchor="w", justify="left")
            caption.pack(fill="x")
            self.metrics.append((value, caption))
        self.range = tk.Label(self, bg=PAPER, fg=INK, anchor="w", justify="left")
        self.range.pack(fill="x", pady=(8, 0))
        self.flags = tk.Label(self, bg=PAPER, fg=MUTED, anchor="w", justify="left")
        self.flags.pack(fill="x", pady=(0, 8))
        self.bind("<Configure>", self._resize)

        self.status = tk.Label(self, bg=PAPER, fg=MUTED, anchor="w", justify="left",
                               text="Sync unavailable   ·   Last sync unknown   ·   Pending work unknown   ·   Last backup unknown")
        self.status.pack(side="bottom", fill="x", pady=(8, 0))
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        people = ttk.Frame(self.tabs, padding=8)
        weekly = ttk.Frame(self.tabs, padding=8)
        surfaces = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(people, text="  People  ")
        self.tabs.add(weekly, text="  Weekly trends  ")
        self.tabs.add(surfaces, text="  Surface times  ")
        self.people_note = ttk.Label(people)
        self.people_note.pack(anchor="w", pady=(0, 6))
        self.by_person = _table(people, (200, 76, 103, 103, 170, 130))
        self.by_person.bind("<Double-1>", self._choose_person)
        self.by_person.bind("<Return>", self._choose_person)
        top = ttk.Frame(weekly)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text="Surface").pack(side="left")
        self.zone = ttk.Combobox(top, values=SURFACES, state="readonly", width=29)
        self.zone.current(0)
        self.zone.pack(side="left", padx=8)
        self.zone.bind("<<ComboboxSelected>>", self._trend)
        self.hint = ttk.Label(top)
        self.hint.pack(side="left")
        self.weekly = _table(weekly, (112, 72, 96, 170, 140, 140))
        self.legend = ttk.Label(surfaces)
        self.legend.pack(anchor="w", pady=(0, 6))
        self.surfaces = _table(surfaces, (205, 110, 192, 120, 90))
        self.surfaces.column(2, anchor="w")
        if "Recovered" in datasets:
            self.activity_tab = ttk.Frame(self.tabs, padding=8)
            ttk.Label(self.activity_tab, text="Double-click an activity to filter. All 16 reached means positive time on every surface.").pack(
                anchor="w", pady=(0, 6))
            self.by_activity = _table(self.activity_tab, (186, 65, 106, 158, 160, 132))
            self.by_activity.bind("<Double-1>", self._choose_activity)
            self.by_activity.bind("<Return>", self._choose_activity)
            self.comparison_tab = ttk.Frame(self.tabs, padding=8)
            controls = ttk.Frame(self.comparison_tab)
            controls.pack(fill="x", pady=(0, 5))
            self.tighten = ttk.Checkbutton(controls, text="Tighter matches (5 s, 14 days)",
                                           command=self._compare)
            self.tighten.pack(side="left")
            self.show_all = ttk.Button(controls, text="All activities", command=lambda: self._filter_activity(None))
            self.show_all.pack(side="right")
            self.method = ttk.Label(self.comparison_tab, justify="left")
            self.method.pack(fill="x", pady=(0, 6))
            self.matched = _table(self.comparison_tab, (178, 112, 82, 82, 96, 153, 120))
            self.check_tab = ttk.Frame(self.tabs, padding=8)
            bar = ttk.Frame(self.check_tab)
            bar.pack(fill="x", pady=(0, 6))
            self.inspect = ttk.Button(bar, text="View group", command=self._inspect, state="disabled")
            self.inspect.pack(side="right")
            ttk.Label(bar, text="Interval = end minus creation. Compare with reported seconds.").pack(side="left")
            self.checks = _table(self.check_tab, (180, 70, 153, 146, 157, 124))
            self.checks.bind("<<TreeviewSelect>>", self._check_selection)
            self.checks.bind("<Return>", self._inspect)
            self.checks.bind("<Double-1>", self._inspect)
        self.select(next((key for key in self.buttons if datasets[key].records), next(iter(self.buttons))))

    def set_status(self, text):
        """Show status supplied by a connected controller, never inferred from history."""
        self.status.configure(text=text)

    def _resize(self, event):
        # Set wrapping from the available outer width, never the label's own
        # requested dimensions (which change every time a line wraps).
        occupied = sum(button.winfo_reqwidth() + 4 for button in self.buttons.values())
        self.provenance.configure(wraplength=max(140, event.width - occupied - 20))
        self.flags.configure(wraplength=max(140, event.width - 8))
        self.status.configure(wraplength=max(140, event.width - 8))
        if hasattr(self, "method"):
            self.method.configure(wraplength=max(180, event.width - 46))
        for _, caption in self.metrics:
            caption.configure(wraplength=max(120, event.width // 4 - 30))

    def select(self, section):
        self.section = section
        self.model = section == "Sessions"
        self.dataset = self.datasets[section]
        for key, button in self.buttons.items():
            mark_source(button, SOURCES[key], key == section)
        self.provenance.configure(text=(
            f"Model estimates · {CHECKUP_ENGINE} · Brush clock in UTC" if self.model else
            "Saved dates · Coverage estimated from 16 surfaces, 5 s each · May overlap brush sessions"))
        self.person_title.configure(text="Person" if self.model else "Saved name")
        self.brush_title.configure(text="Brush" if self.model else "Duration source")
        if self.model:
            self.duration_source.grid_remove()
            self.activity_title.grid_remove()
            self.activity.grid_remove()
            self.filters.columnconfigure(3, weight=0)
            self.brush.grid()
            if "Recovered" in self.datasets and str(self.check_tab) in self.tabs.tabs():
                for tab in (self.activity_tab, self.comparison_tab, self.check_tab):
                    self.tabs.forget(tab)
        else:
            self.tabs.add(self.activity_tab, text="  Activities  ")
            self.tabs.add(self.comparison_tab, text="  Guided vs offline  ")
            self.tabs.add(self.check_tab, text="  Duration check  ")
            self.tighten.setvar(self.tighten.cget("variable"), 0)
            self.brush.grid_remove()
            self.filters.columnconfigure(3, weight=3)
            self.activity_title.grid(row=0, column=3, sticky="w")
            self.activity.grid(row=1, column=3, sticky="ew", padx=(0, 8))
            codes = {r.activity for r in self.dataset.records}
            self.codes = _choices(self.activity, {c: activities.label(c) for c in codes}, "All activities")
            self.duration_source.grid(row=1, column=1, sticky="ew", padx=(0, 8))
            sources = []
            if any(r.duration_ms is not None for r in self.dataset.records):
                sources.append(SAVED)
            if any(r.duration_check.reported_us is not None for r in self.dataset.records):
                sources.append(REPORTED)
            self.duration_source.configure(values=sources or ["Unavailable"])
            self.duration_source.current(0)
        self.tabs.tab(0, text="  People  " if self.model else "  Saved names  ")
        self.people_note.configure(text="Double-click a row to filter. " + (
            "Assignments reflect the recorded history." if self.model else
            "Names are report labels within an installation."))
        self.people = _choices(self.person, self.dataset.people, "All people" if self.model else "All names")
        self.brushes = _choices(self.brush, self.dataset.brushes, "All brushes" if self.model else "Unavailable")
        self.brush.configure(state="readonly" if self.model else "disabled")
        days = [r.day for r in self.dataset.records if r.day]
        self.latest = max(days, default=None)
        months = sorted({d.isoformat()[:7] for d in days}, reverse=True)
        self.period.configure(values=[*PERIODS, *months])
        self.period.current(0)
        self.update_results()

    def update_results(self, event=None):
        period = self.period.get()
        rows = self.dataset.select(person=self.people[self.person.current()],
                                   activity=None if self.model else self.codes[self.activity.current()],
                                   brush=self.brushes[self.brush.current()], undated=period == "Undated")
        if period.startswith("Latest"):
            span = int(period.split()[1])
            rows = [r for r in rows if r.day and (self.latest - r.day).days < span]
        elif period not in PERIODS:
            rows = [r for r in rows if r.day and r.day.isoformat()[:7] == period]
        self.records = rows
        self.open.configure(state="normal" if rows else "disabled")
        n = len(rows)
        days = [r.day for r in rows if r.day]
        dated = f"{min(days)} to {max(days)}" if days else "No dated records"
        if not rows:
            dated = "No matching records"
        anchor = f"     ·     Period ends {self.latest}" if self.latest and period.startswith("Latest") else ""
        self.range.configure(text=f"{dated}     ·     Undated {n - len(days)}{anchor}")
        counts = Counter(r.person for r in rows)
        flags = [f"{self.dataset.people[k]} {counts[k]}" for k in ("review", "unknown", "unassigned")
                 if k in self.dataset.people]
        if self.model:
            flags.append(f"Check link {sum(r.candidate for r in rows)}")
        if ambiguous := sum(r.ambiguous for r in rows):
            flags.append(f"Conflicting surface results excluded {ambiguous}")
        if not self.model:
            flags.extend(f"{activities.label(code)} {count}" for code in (activities.MISSING, activities.CONFLICT)
                         if (count := sum(r.activity == code for r in rows)))
        self.flags.configure(text="     ·     ".join(flags))
        self.show_reported = not self.model and self.duration_source.get() == REPORTED
        self.mean_label = "Mean motor" if self.model else ("Mean reported" if self.show_reported else "Mean saved")
        duration, timed = average(self._duration_ms(r) for r in rows)
        coverage, scored = average(self._coverage(r) for r in rows)
        measured = sum(bool(r.times) for r in rows)
        labels = [
            (str(n), "Brush sessions" if self.model else "Recovered rows"),
            (f"{measured} / {n}", "With estimates" if self.model else "With surface times"),
            (_time(duration), f"{self.mean_label} ({timed}/{n})"),
            (_percent(coverage), f"{self._headings()[2]} ({scored}/{n})"),
        ]
        for (value, caption), (text, label) in zip(self.metrics, labels):
            value.configure(text=text)
            caption.configure(text=label)
        self._people()
        self.groups = weeks(rows)
        self._trend()
        self._surfaces()
        if not self.model:
            self._activities()
            self._compare()
            self._check_durations()

    def _duration_ms(self, row):
        if self.show_reported:
            us = row.duration_check.reported_us
            return None if us is None else us / 1000
        return row.duration_ms

    def _coverage(self, row):
        return row.coverage if self.model else row.surface_coverage

    def _activities(self):
        groups = defaultdict(list)
        for row in self.records:
            groups[row.activity].append(row)
        self.activity_keys = sorted(groups, key=lambda k: (-len(groups[k]), activities.label(k)))
        rows = []
        for code in self.activity_keys:
            records = groups[code]
            complete = [r for r in records if r.surface_coverage is not None]
            reached = sum(min(r.times.values()) > 0 for r in complete)
            rows.append((activities.label(code), len(records), *self._metrics(records),
                         f"{reached}/{len(complete)}" if complete else "—"))
        _fill(self.by_activity, ("Activity", "Rows", *self._headings(), "All 16 reached"), rows)

    def _filter_activity(self, code):
        self.activity.current(self.codes.index(code))
        self.update_results()

    def _choose_activity(self, event=None):
        table = self.by_activity
        item = table.identify_row(event.y) if event and event.type == tk.EventType.ButtonPress else table.focus()
        if item:
            self._filter_activity(self.activity_keys[table.index(item)])

    def _compare(self):
        days, seconds = (14, 5) if self.tighten.instate(["selected"]) else (30, 10)
        filtered = self.codes[self.activity.current()] is not None
        self.show_all.configure(state="normal" if filtered else "disabled")
        rows = []
        for result in activities.comparisons([] if filtered else self.records, days=days, seconds=seconds):
            pairs = result.pairs
            name = self.dataset.people[result.person]
            count = f"{len(pairs)}/{result.guided_count}"
            if not pairs:
                rows.append((name, count, *(["—"] * 5)))
                continue
            guided, offline = result.means(self._coverage)
            g, o = result.means(lambda r: r.duration_check.reported_us / 1_000_000)
            day_gap = mean(abs((a.day - b.day).days) for a, b in pairs)
            rows.append((name, count, f"{guided:.2f}%", f"{offline:.2f}%", f"{guided - offline:+.2f} pp",
                         f"{g:.1f} / {o:.1f} s", f"{day_gap:.1f} days"))
        _fill(self.matched, ("Saved name", "Pairs / guided", "Guided", "Offline", "Difference",
                             "Mean time (G / O)", "Mean date gap"), rows)
        note = (f"One offline match per guided brushing, same profile, within {seconds} reported seconds and {days} days. "
                "No reuse. Difference is guided minus offline estimated coverage in percentage points.")
        if filtered:
            note = "Choose All activities to include both groups. Your name and period filters will stay in place."
        elif not rows:
            note = "No named guided brushings in this selection."
        elif not any(r[2] != "—" for r in rows):
            note = ("No pairs. Both records need the same profile, all 16 times, a date and reported seconds "
                    f"within {seconds} s and {days} days.")
        self.method.configure(text=note)

    def _check_durations(self):
        self.check_groups = defaultdict(list)
        for row in self.records:
            self.check_groups[row.duration_check.group].append(row)
        groups = sorted(self.check_groups.items(), key=lambda item: -len(item[1]))
        results = []
        for name, records in groups:
            checks = [r.duration_check for r in records]
            deltas = [c.difference_us for c in checks if c.difference_us is not None]
            difference = "—"
            if deltas:
                difference = seconds_text(min(deltas))
                if min(deltas) != max(deltas):
                    difference += " to " + seconds_text(max(deltas))
            results.append((name, len(records),
                            _mean(checks, lambda c: c.reported_us, _mean_us),
                            _mean(checks, lambda c: c.elapsed_us if c.elapsed_us is not None and c.elapsed_us >= 0
                                  else None, _mean_us),
                            difference, max((r.day for r in records if r.day), default="—")))
        _fill(self.checks, ("Timestamp comparison", "Rows", "Mean reported", "Mean interval",
                            "Interval − reported", "Last dated"), results)
        self._check_selection()

    def _check_selection(self, event=None):
        self.inspect.configure(state="normal" if self.checks.selection() else "disabled")

    def _inspect(self, event=None):
        selection = self.checks.selection()
        if selection and not self.model:
            name = self.checks.item(selection[0], "values")[0]
            self.open_rows("Recovered", self.check_groups[name])

    def _people(self):
        groups = defaultdict(list)
        for row in self.records:
            groups[row.person].append(row)
        self.group_keys = [key for key in self.people if key in groups]
        rows = []
        for key in self.group_keys:
            records = groups[key]
            latest = max((r.day for r in records if r.day), default="—")
            rows.append((self.dataset.people[key], len(records), latest, *self._metrics(records)))
        _fill(self.by_person, ("Person" if self.model else "Saved name",
                               "Sessions" if self.model else "Rows", "Last dated", *self._headings()), rows)

    def _choose_person(self, event):
        item = (self.by_person.identify_row(event.y) if event.type == tk.EventType.ButtonPress
                else self.by_person.focus())
        if item:
            key = self.group_keys[self.by_person.index(item)]
            self.person.current(self.people.index(key))
            self.update_results()

    def _headings(self):
        return ("With times", self.mean_label, "Mean coverage" if self.model else "Est. coverage")

    def _metrics(self, records):
        n = len(records)
        timed = sum(bool(r.times) for r in records)
        return (f"{timed}/{n}", _mean(records, self._duration_ms), _mean(records, self._coverage, _percent))

    def _trend(self, event=None):
        zone = ZONES[self.zone.current()]
        self.hint.configure(text="Means show contributors / total" if self.groups else "No dated records to chart")
        headings = ["Monday", "Sessions" if self.model else "Rows", *self._headings(), "Mean surface"]
        rows = []
        for monday, records in self.groups:
            rows.append((monday, len(records), *self._metrics(records),
                         _mean(records, lambda r: r.times.get(zone))))
        _fill(self.weekly, headings, rows)

    def _surfaces(self):
        source = "Model estimates" if self.model else "Saved measurements"
        self.legend.configure(text=f"{source}   ·   Bars scale to the longest mean here. A dash means unavailable.")
        stats = [average(r.times.get(z) for r in self.records) for z in ZONES]
        longest = max((value or 0 for value, _ in stats), default=0)
        n = len(self.records)
        rows = []
        for name, (value, count) in zip(SURFACES, stats):
            bar = "█" * max(1, round(value / longest * 12)) if value else ""
            rows.append((name, _time(value), bar, f"{count}/{n}", n - count))
        _fill(self.surfaces, ("Surface", "Mean time", "Relative time", "Contributors", "Unavailable"), rows)
