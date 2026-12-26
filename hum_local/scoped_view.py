"""Read-only dashboard for a single permitted snapshot from the synthetic relay."""

import tkinter as tk
from tkinter import ttk

from .dashboard import Dataset
from .dashboard_view import ACCENT, DashboardPane, INK, MUTED, PAPER, SURFACES, ZONES, _percent, _time
from .iphone_coach_history import CHECKUP_ENGINE


def _details(data, rows):
    """Use only the filtered projection. This window has no file or history browser."""
    for i, row in enumerate(rows, 1):
        yield f"{i}. {data.people[row.person]}   ·   {data.brushes[row.brush]}"
        yield f"{row.day or 'Undated'}   ·   Motor {_time(row.duration_ms)}"
        if row.candidate:
            yield "Check link · Possible duplicate"
        if row.ambiguous:
            yield "Conflicting estimates excluded"
        elif row.coverage is None and not row.times:
            yield "No estimate available"
        else:
            yield f"Model estimate · {CHECKUP_ENGINE}   ·   Coverage {_percent(row.coverage)}"
            yield "Estimated surface times   ·   A dash means unavailable."
            for zone, name in zip(ZONES, SURFACES):
                yield f"    {name}   {_time(row.times.get(zone))}"
        yield ""


class ScopedViewer:
    """Fetch a freshly authorized, decoded Dataset on open or explicit refresh."""

    def __init__(self, root, fetch):
        self.fetch = fetch
        self.pane = self.detail = None
        root.title("Hum Local · Permitted brush sessions")
        root.geometry("1040x720")
        root.minsize(760, 600)
        root.configure(bg=PAPER)
        header = tk.Frame(root, bg=PAPER)
        header.pack(fill="x", padx=20, pady=(14, 8))
        tk.Label(header, text="Permitted sessions", bg=PAPER, fg=INK,
                 font=("Segoe UI", 18, "bold")).pack(side="left")
        self.refresh_button = ttk.Button(header, text="Refresh", command=self.refresh)
        self.refresh_button.pack(side="right")
        self.back = ttk.Button(header, text="Dashboard", command=self._back)
        self.status = tk.StringVar(root)
        tk.Label(root, textvariable=self.status, bg=PAPER, fg=MUTED, anchor="w").pack(fill="x", padx=20)
        self.body = tk.Frame(root, bg=PAPER)
        self.body.pack(fill="both", expand=True, padx=20, pady=12)
        self.refresh()

    def _clear(self):
        self.back.pack_forget()
        self.pane = self.detail = None
        for child in self.body.winfo_children():
            child.destroy()

    def refresh(self):
        # Remove the previous scope before even attempting the next read.
        self._clear()
        self.status.set("Checking access…")
        self.body.update_idletasks()
        try:
            data = self.fetch()
            if (not isinstance(data, Dataset)
                    or set(data.people) != {r.person for r in data.records}
                    or set(data.brushes) != {r.brush for r in data.records}):
                raise ValueError("Expected only labels referenced by permitted sessions")
            self.pane = DashboardPane(self.body, {"Sessions": data}, self._open)
        except Exception:
            # Never show a relay error, a partial response or the previous snapshot.
            self._clear()
            self.status.set("Snapshot unavailable. Check access and refresh.")
            return False
        self.status.set("Read only   ·   Snapshot of permitted sessions   ·   Refresh to recheck access")
        self.pane.pack(fill="both", expand=True)
        return True

    def _open(self, section, rows):
        if (not self.pane or self.detail or section != "Sessions"
                or rows is not self.pane.records or not rows):
            return
        self.pane.pack_forget()
        self.back.pack(side="right", padx=8)
        frame = ttk.Frame(self.body)
        frame.pack(fill="both", expand=True)
        self.detail = tk.Text(frame, wrap="word", padx=16, pady=12, fg=INK, bg="white",
                              font="TkDefaultFont", selectbackground=ACCENT, exportselection=False)
        scroll = ttk.Scrollbar(frame, command=self.detail.yview)
        scroll.pack(side="right", fill="y")
        self.detail.configure(yscrollcommand=scroll.set)
        self.detail.pack(fill="both", expand=True)
        self.detail.insert("end", "\n".join(_details(self.pane.dataset, rows)))
        self.detail.configure(state="disabled")

    def _back(self):
        if not self.detail:
            return
        self.detail.master.destroy()
        self.detail = None
        self.back.pack_forget()
        self.pane.pack(fill="both", expand=True)
