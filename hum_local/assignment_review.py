"""One confirmed correction to a recognized session in a full local view."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk

from .consolidated_rows import MISSING, STATES
from .consolidation import HistoryStore
from .dashboard_view import ACCENT, INK, PAPER


@dataclass(frozen=True)
class SessionReview:
    receipt: str
    active: tuple[str, ...]
    current: str | None
    evidence: str


def review_data(view):
    """Keep only assignment details and a revision, without retaining scores or reports."""
    if not view["sessions"]:
        return None
    # Full IDs distinguish even profiles whose names and short IDs coincide.
    labels = {}
    for key, person in view["people"].items():
        names = " / ".join(sorted(set(person["names"].values())))
        labels[key] = f"{names} · {person['installation']} · {key}"
    labels[None] = STATES["unassigned"]
    edits = defaultdict(list)
    replaced = set()
    for event in view["decisions"].values():
        if event["kind"] == "assign":
            edits[event["receipt"]].append(event)
            replaced.update(event["replaces"])
    sessions = {}
    for key, row in view["sessions"].items():
        # A later import may have changed the order of the receipts, while the
        # original representative is still the source of the stable session ID.
        representative, = (r for r in row["receipts"] if view["receipts"][r]["session"] == key)
        current = row["attribution"] if row["attribution"] in ("review", "unknown") else row["person"]
        lines, active = [], []
        if row["sha256"] in view["candidates"]:
            lines.append("Possible duplicate on another brush. Only this session will change.")
        for rid in row["receipts"]:
            receipt = view["receipts"][rid]
            brush = view["brushes"][receipt["brush"]]
            lines.append(f"Receipt · {rid}")
            for source, item in receipt["evidence"].items():
                name = brush["names"].get(source) or brush["local_id"]
                person = labels[item["person"]] if item["person"] else "No person supplied"
                lines.append(f"Original · {brush['installation']} / {name} · {person}")
            for event in edits[rid]:
                review = event["review"]
                status = "Superseded" if event["id"] in replaced else "Active"
                if event["id"] not in replaced:
                    active.append(event["id"])
                lines.extend((f"{status} · {labels[event['person']]}",
                              f"{review['by']} · {review['at']} · {review['reason']}",
                              f"Decision · {event['id']}"))
                if event["replaces"]:
                    lines.append("Supersedes · " + ", ".join(event["replaces"]))
            lines.append("")
        sessions[key] = SessionReview(representative, tuple(active), current, "\n".join(lines))
    return HistoryStore.revision(view), labels, sessions


class AssignmentDialog(tk.Toplevel):
    """Require a fresh opt-in and confirmation for this session alone."""

    def __init__(self, parent, path, row, data, refresh, *, journal=None):
        if (path is None) == (journal is None):
            raise ValueError("Choose one assignment destination")
        super().__init__(parent, bg=PAPER)
        self.path, self.refresh = path, refresh
        self.journal = journal
        self.key = row.record_id
        self.revision, labels, sessions = data
        self.session = sessions[self.key]
        self.current = labels.get(self.session.current) or STATES[self.session.current]
        self.options = sorted((k for k in labels if k != self.session.current),
                              key=lambda k: (k is None, labels[k].casefold()))
        self.title("Review assignment")
        self.transient(parent)
        self.minsize(550, 410)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(2, weight=1)
        stamp = f"{row.values[0]} (UTC)" if row.values[0] != MISSING else "Brush time unknown"
        target = path.name if journal is None else f"Synthetic client {journal.phone}"
        self.summary = f"{stamp}   ·   Motor time {row.values[2]}   ·   {target}"
        tk.Label(self, text="Review assignment", bg=PAPER, fg=INK, font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(12, 0))
        tk.Label(self, text="One session only. Originals and prior decisions stay in the database.",
                 bg=PAPER, fg=ACCENT).grid(row=1, column=0, columnspan=2, sticky="w", padx=16)
        panel = ttk.Frame(self)
        panel.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=16, pady=10)
        self.evidence = tk.Text(panel, wrap="word", font="TkDefaultFont", width=78, height=13,
                                fg=INK, relief="flat", padx=10, pady=7, spacing1=2)
        bar = ttk.Scrollbar(panel, command=self.evidence.yview)
        self.evidence.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.evidence.pack(fill="both", expand=True)
        self.evidence.insert("1.0", f"{self.summary}\nCurrent · {self.current}\n"
                             f"Session · {self.key}\n\n{self.session.evidence}")
        self.evidence.configure(state="disabled")

        self.reviewer = tk.StringVar(self)
        self.reason = tk.StringVar(self)
        self.authorized = tk.BooleanVar(self)
        self.person = ttk.Combobox(self, state="readonly", values=[labels[k] for k in self.options])
        if not self.options:
            self.person.set("No other profiles available")
            self.person.configure(state="disabled")
        self.person.bind("<<ComboboxSelected>>", self._validate)
        for i, (title, field) in enumerate((
                ("New assignment", self.person),
                ("Reviewer", ttk.Entry(self, textvariable=self.reviewer)),
                ("Reason", ttk.Entry(self, textvariable=self.reason))), start=3):
            tk.Label(self, text=title, bg=PAPER, fg=INK).grid(row=i, column=0, sticky="w", padx=16)
            field.grid(row=i, column=1, sticky="ew", padx=(0, 16), pady=4)
        permission = ("I have permission to change this full family database" if journal is None else
                      "Queue this correction for sharing with the synthetic household on the next sync")
        self.permission = ttk.Checkbutton(self, variable=self.authorized, text=permission)
        self.permission.grid(row=6, column=0, columnspan=2, sticky="w", padx=16, pady=8)
        actions = tk.Frame(self, bg=PAPER)
        actions.grid(row=7, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 14))
        self.save = ttk.Button(actions, text="Save decision…", state="disabled", command=self._save)
        self.save.pack(side="right")
        self.cancel = ttk.Button(actions, text="Cancel", command=self.destroy)
        self.cancel.pack(side="right", padx=8)
        self.traces = [(v, v.trace_add("write", self._validate)) for v in (
            self.reviewer, self.reason, self.authorized)]
        self.bind("<Escape>", lambda _: self.destroy())
        self.grab_set()
        self.person.focus_set()

    def destroy(self):
        for variable, name in self.traces:
            variable.trace_remove("write", name)
        # Release Tk variables on the UI thread, before the refresh worker
        # can collect cycles between this dialog and its child widgets.
        self.traces.clear()
        self.reviewer = self.reason = self.authorized = None
        super().destroy()

    def _validate(self, *_):
        valid = (self.authorized.get() and self.person.current() >= 0
                 and self.reviewer.get().strip() and self.reason.get().strip())
        self.save.configure(state="normal" if valid else "disabled")
        return bool(valid)

    def _save(self):
        if not self._validate():
            return
        who = self.options[self.person.current()]
        reviewer, reason = self.reviewer.get().strip(), self.reason.get().strip()
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        destination = (f"Append one decision to this local database?\n{self.path.absolute()}"
                       if self.journal is None else
                       f"Save to client {self.journal.phone} now and share on the next sync?")
        if not messagebox.askyesno(
                "Save this assignment?",
                f"{self.summary}\nSession · {self.key}\n\n"
                f"From · {self.current}\nTo · {self.person.get()}\n"
                f"Active decisions to supersede · {len(self.session.active)}\n\n"
                f"Reviewer · {reviewer}\nReview time · {at}\nReason · {reason}\n\n"
                f"{destination}",
                default=messagebox.NO, parent=self):
            return
        review = dict(by=reviewer, reason=reason, at=at)
        try:
            fields = dict(review=review, replaces=self.session.active, expected_revision=self.revision)
            if self.journal is None:
                with HistoryStore(self.path) as store:
                    store.assign(self.session.receipt, who, **fields)
            else:
                self.journal.review_assignment(self.session.receipt, who, **fields)
        except (OSError, ValueError, sqlite3.Error, RecursionError, OverflowError, TypeError, KeyError) as exc:
            messagebox.showerror("Assignment not saved", f"{exc}\n\nReloading history.", parent=self)
            saved = None
        else:
            saved = self.key
        self.destroy()
        self.refresh(saved)
