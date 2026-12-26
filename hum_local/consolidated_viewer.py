"""Read a consolidated family database in its own window, separate from raw timelines."""

from pathlib import Path
from queue import Empty, SimpleQueue
import sqlite3
from threading import Thread
import tkinter as tk
from tkinter import filedialog, ttk

from .assignment_review import AssignmentDialog, review_data
from .consolidated_rows import HEADINGS, history_rows
from .consolidation import HistoryStore
from .dashboard import recovered, sessions
from .dashboard_view import ACCENT, INK, MUTED, PAPER, DashboardPane, mark_source


PAGE_SIZE = 200
NOTES = {
    "Sessions": "One per recognized recording. Check link flags possible duplicates on different brushes.",
    "Recovered": "Saved Colgate rows may overlap sessions. Dates and names come from the reports.",
    "Live observations": "Observed motor intervals may overlap sessions. Reports of the same interval stay together.",
    "Sources": "Original inputs and import warnings. Unsupported recordings stay outside the session count.",
}


def choose_database(parent, *, allow_review=False):
    path = filedialog.askopenfilename(
        parent=parent, title="Open consolidated family database",
        filetypes=[("Consolidated SQLite database", "*.sqlite *.sqlite3 *.db"), ("All files", "*")])
    if path:
        return ConsolidatedViewer(tk.Toplevel(parent), Path(path), allow_review=allow_review)


def _read(path, result, allow_review, *, journal=None):
    try:
        if journal is None:
            with HistoryStore(path, read_only=True) as store:
                snapshot = store.snapshot()
        else:
            snapshot = journal.snapshot()
        datasets = {"Sessions": sessions(snapshot), "Recovered": recovered(snapshot)}
        reviews = review_data(snapshot) if allow_review else None
        result.put(((history_rows(snapshot), datasets, reviews), None))
    except (OSError, ValueError, sqlite3.Error, RecursionError, OverflowError, TypeError, KeyError) as exc:
        result.put((None, str(exc)))


class ConsolidatedViewer:
    def __init__(self, root, path=None, *, dashboard=False, allow_review=False,
                 journal=None, status_provider=None):
        if (path is None) == (journal is None) or (journal is None and status_provider is not None):
            raise ValueError("Choose a file or an explicit journal client")
        self.root = root
        self.path = path
        self.journal = journal
        self.status_provider = status_provider
        self.tables = {}
        self.shown = []
        self.section = "Sessions"
        self.pending = None
        self.show_dashboard = dashboard
        self.allow_review = allow_review
        self.dashboard = None
        self.selection = None
        self.page = 0
        self.search = tk.StringVar(root)
        self.status = tk.StringVar(root)
        label = path.name if journal is None else f"Synthetic client {journal.phone}"
        root.title(f"Hum Local · Family history · {label}")
        root.configure(bg=PAPER)
        root.geometry("1040x720")
        root.minsize(760, 520)
        root.bind("<Destroy>", self._on_destroy, add="+")
        header = tk.Frame(root, bg=PAPER)
        header.pack(fill="x", padx=20, pady=(14, 8))
        self.title = tk.Label(header, text="Family history", bg=PAPER, fg=INK,
                              font=("Segoe UI", 19, "bold"))
        self.title.pack(side="left")
        self.refresh_button = ttk.Button(header, text="Refresh", command=self.reload)
        self.refresh_button.pack(side="right")
        self.badge = tk.Label(header, bg="#dcefe5", fg=ACCENT, padx=9, pady=4)
        self.badge.pack(side="right", padx=10)
        self.toggle = ttk.Button(header, text="Dashboard", command=self._switch)
        self.toggle.pack(side="right")

        self.history = tk.Frame(root, bg=PAPER)
        if self.journal is not None:
            self.journal_note = tk.Label(self.history, bg=PAPER, fg=MUTED, anchor="w", justify="left")
            self.journal_note.pack(side="bottom", fill="x", padx=20, pady=(0, 10))
            self.journal_note.bind("<Configure>", lambda e: self.journal_note.configure(
                wraplength=max(1, e.width - 4)))
        tabs = tk.Frame(self.history, bg=PAPER)
        tabs.pack(fill="x", padx=20)
        self.buttons = {}
        for section in HEADINGS:
            button = tk.Button(tabs, text=section, relief="flat", bd=0, padx=10, pady=7,
                               command=lambda key=section: self.select(key))
            button.pack(side="left", padx=(0, 4))
            self.buttons[section] = button
        self.clear_selection = ttk.Button(self.history, text="Showing dashboard selection · Show all rows",
                                          command=self._clear)
        controls = self.controls = tk.Frame(self.history, bg=PAPER)
        controls.pack(fill="x", padx=20, pady=(9, 6))
        tk.Label(controls, text="Filter rows", bg=PAPER, fg=INK).pack(side="left")
        search = ttk.Entry(controls, textvariable=self.search, width=24)
        search.pack(side="left", padx=6)
        search.bind("<Escape>", lambda _: self.search.set(""))
        root.bind("<Control-f>", lambda _: search.focus_set() if search.winfo_ismapped() else None)
        self.search.trace_add("write", lambda *_: self.show_page(0))
        self.next_button = ttk.Button(controls, text="Next", width=8,
                                      command=lambda: self.show_page(self.page + 1))
        self.previous_button = ttk.Button(controls, text="Previous", width=9,
                                          command=lambda: self.show_page(self.page - 1))
        self.next_button.pack(side="right")
        self.previous_button.pack(side="right", padx=4)
        tk.Label(controls, textvariable=self.status, bg=PAPER, fg=MUTED).pack(side="right", padx=8)
        note_row = tk.Frame(self.history, bg=PAPER)
        note_row.pack(fill="x", padx=20, pady=(0, 6))
        self.review_button = None
        if allow_review:
            self.review_button = ttk.Button(note_row, text="Review assignment…", command=self._review)
            self.review_button.pack(side="right", padx=(8, 0))
        self.note = tk.Label(note_row, text="", bg=PAPER, fg=MUTED, anchor="w", justify="left")
        self.note.pack(fill="x", expand=True)
        self.note.bind("<Configure>", lambda event: self.note.configure(wraplength=max(1, event.width - 4)))

        split = tk.PanedWindow(self.history, orient="vertical", bg=PAPER, sashwidth=8, bd=0)
        split.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        frame = ttk.Frame(split)
        split.add(frame, minsize=90, stretch="always")
        style = ttk.Style(root)
        style.configure("Family.Treeview", background="white", fieldbackground="white", foreground=INK,
                        rowheight=max(30, self.note.winfo_reqheight() + 9))
        style.map("Family.Treeview", background=[("selected", "#cfe6da")], foreground=[("selected", INK)])
        self.table = ttk.Treeview(frame, columns=tuple(range(5)), show="headings", height=8,
                                  selectmode="browse", style="Family.Treeview")
        for index, width in enumerate((200, 210, 120, 155, 130)):
            self.table.column(index, width=width, minwidth=90, anchor="w")
        self.table.tag_configure("stripe", background="#f4f8f6")
        self.table.bind("<<TreeviewSelect>>", self.details)
        self._scroll(frame, self.table)
        lower = ttk.Frame(split)
        split.add(lower, minsize=70, stretch="always")
        self.detail = tk.Text(lower, wrap="word", height=8, padx=10, pady=8, fg=INK, bg="#e5f1eb",
                              font="TkDefaultFont", relief="flat", state="disabled", spacing1=2)
        self._scroll(lower, self.detail)
        self.reload()

    @staticmethod
    def _scroll(frame, widget):
        bar = ttk.Scrollbar(frame, command=widget.yview)
        widget.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        widget.pack(fill="both", expand=True)

    def _on_destroy(self, event):
        if event.widget is self.root and self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None

    def reload(self, saved_session=None):
        self.saved_session = saved_session
        self.refresh_button.configure(state="disabled")
        self.toggle.configure(state="disabled")
        if self.dashboard is not None:
            self.dashboard.destroy()
            self.dashboard = None
        self.datasets = {}
        self.reviews = None
        self.badge.configure(text="Read only")
        self.selection = None
        self.clear_selection.pack_forget()
        self.history.pack(fill="both", expand=True)
        self.title.configure(text="Family history")
        self.toggle.configure(text="Dashboard")
        self.tables = {}
        self.show_page(0)
        self._message("")
        for section, button in self.buttons.items():
            button.configure(text=section, state="disabled")
        self.status.set("Checking history…")
        self.note.configure(text="Validating sources and saved decisions…")
        result = SimpleQueue()
        if self.journal is not None:
            # This small synthetic client owns its SQLite connection on the UI
            # thread. Read the same journal that will receive the correction.
            self.journal_note.configure(text="")
            _read(None, result, self.allow_review, journal=self.journal)
            self._finish(result)
            return
        self.reader = Thread(target=_read, args=(self.path, result, self.allow_review), daemon=True)
        self.reader.start()
        self.pending = self.root.after(40, self._finish, result)

    def _finish(self, result):
        try:
            data, error = result.get_nowait()
        except Empty:
            self.pending = self.root.after(40, self._finish, result)
            return
        self.pending = None
        self.refresh_button.configure(state="normal")
        if error is not None:
            self.status.set("Could not open database" if self.journal is None else "Could not read client")
            self.note.configure(text="Choose a consolidated SQLite database, or refresh after fixing the file."
                                if self.journal is None else "Check the journal before trying again.")
            self._message(error)
            return
        self.tables, self.datasets, self.reviews = data
        if self.journal is not None:
            self.journal_note.configure(text=self._journal_status())
        if self.reviews:
            self.badge.configure(text="Review available")
        self.toggle.configure(state="normal")
        for section, rows in self.tables.items():
            self.buttons[section].configure(text=f"{section}  {len(rows)}", state="normal")
        active = self.section
        if not self.tables[active]:
            active = next((s for s, rows in self.tables.items() if rows), "Sessions")
        self.select(active)
        if self.saved_session:
            # A correction can move the session outside the previous filters.
            for index, row in enumerate(self.tables["Sessions"]):
                if row.record_id == self.saved_session:
                    page, offset = divmod(index, PAGE_SIZE)
                    self.show_page(page)
                    self.table.selection_set(str(offset))
                    self.table.focus(str(offset))
                    self.table.see(str(offset))
                    self.note.configure(text="Decision saved. Originals and earlier decisions are preserved."
                                        if self.journal is None else "Decision saved locally. Pending sync.")
                    break
        if self.show_dashboard:
            self._present()

    def _journal_status(self):
        if self.status_provider is not None:
            return self.status_provider.describe(self.journal)
        return f"Pending changes {self.journal.pending}   ·   Last sync unknown   ·   Last backup unknown"

    def _review(self):
        selected = self.table.selection()
        if self.reviews and self.section == "Sessions" and selected and not self.show_dashboard:
            AssignmentDialog(self.root, self.path, self.shown[int(selected[0])], self.reviews,
                             self._after_review, journal=self.journal)

    def _after_review(self, saved):
        self.search.set("")
        self.reload(saved)
        if self.journal is not None:
            self.root.event_generate("<<JournalReviewed>>" if saved else "<<JournalReviewFailed>>")

    def _switch(self):
        self.show_dashboard = not self.show_dashboard
        if self.selection is not None:
            self._clear()
        self._present()

    def _present(self):
        if self.show_dashboard:
            if self.dashboard is None:
                self.dashboard = DashboardPane(self.root, self.datasets, self._open_rows)
            if self.journal is not None:
                self.dashboard.set_status(self._journal_status())
            self.history.pack_forget()
            self.dashboard.pack(fill="both", expand=True, padx=20, pady=(0, 12))
            self.title.configure(text="Family dashboard")
            self.toggle.configure(text="History")
        else:
            self.dashboard.pack_forget()
            self.history.pack(fill="both", expand=True)
            self.title.configure(text="Family history")
            self.toggle.configure(text="Dashboard")

    def _open_rows(self, section, records):
        self._switch()
        self.select(section)
        self.selection = {r.key for r in records}
        self.clear_selection.pack(before=self.controls, anchor="w", padx=20, pady=(6, 0))
        self.search.set("")

    def _clear(self):
        self.selection = None
        self.clear_selection.pack_forget()
        self.search.set("")

    def select(self, section):
        if section != self.section:
            if self.selection is not None:
                self._clear()
            self.section = section
            if self.search.get():
                self.search.set("")
        for name, button in self.buttons.items():
            mark_source(button, f"{name}  {len(self.tables.get(name, []))}", section == name)
        self.note.configure(text=NOTES[section])
        self.show_page(0)

    def show_page(self, page):
        self.table.delete(*self.table.get_children())
        for index, label in enumerate(HEADINGS[self.section]):
            self.table.heading(index, text=label, anchor="w")
        query = self.search.get().casefold().strip()
        rows = self.tables.get(self.section, [])
        if self.selection is not None:
            rows = [row for row in rows if row.record_id in self.selection]
        if query:
            rows = [r for r in rows if any(query in str(v).casefold() for v in r.values)]
        self.page = page
        start = page * PAGE_SIZE
        self.shown = rows[start:start + PAGE_SIZE]
        for i, row in enumerate(self.shown):
            self.table.insert("", "end", iid=str(i), values=row.values, tags=("stripe",) if i % 2 else ())
        end = start + len(self.shown)
        self.previous_button.configure(state="normal" if page else "disabled")
        self.next_button.configure(state="normal" if end < len(rows) else "disabled")
        if self.tables:
            self.status.set(f"{start + 1}–{end} of {len(rows)}" if rows else "No matching rows")
        if self.shown:
            self.table.selection_set("0")
            self.table.focus("0")
            self.table.see("0")
        self.details()

    def details(self, event=None):
        selected = self.table.selection()
        if self.review_button is not None:
            available = self.reviews and self.section == "Sessions" and selected
            self.review_button.configure(state="normal" if available else "disabled")
        if selected:
            self._message(self.shown[int(selected[0])].detail)
        elif self.tables:
            self._message("No rows match this filter." if self.search.get() else "No entries in this section.")

    def _message(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")
