"""Two synthetic Family Coach reviewers. No household files or network endpoints."""

import argparse
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4

try:
    import tkinter as tk
    from tkinter import ttk
    from . import assignment_review
    from .consolidated_viewer import ConsolidatedViewer
    from .dashboard_view import ACCENT, MUTED, PAPER
    from .sync_lab import Client, _check
    from .sync_permissions import ScopedRelay, populate
    from .sync_recovery import keygen
    from .sync_status import ClientStatus
except ModuleNotFoundError as exc:
    if __name__ == "__main__" and exc.name in ("tkinter", "_tkinter"):
        raise SystemExit("This demo requires Tk and a display.") from None
    if __name__ == "__main__" and exc.name in ("cryptography", "bleak"):
        raise SystemExit("Install the package with the recovery-drill extra.") from None
    raise


def _open_scored(viewer):
    """Select the unique 16-second fixture without relying on date or list order."""
    if not viewer.reviews or not viewer.datasets:
        return
    if viewer.show_dashboard:
        viewer.toggle.invoke()
    viewer._clear()
    viewer.select("Sessions")
    row, = [r for r in viewer.datasets["Sessions"].records if r.duration_ms == 16000]
    index, = [i for i, item in enumerate(viewer.shown) if item.record_id == row.key]
    viewer.table.selection_set(str(index))
    viewer.table.focus(str(index))
    viewer.details()
    viewer.review_button.invoke()


def exercise_review(client, person, review):
    """Drive the Tk controls on a disposable trial journal with a simulated confirmation."""
    from unittest.mock import patch

    before = client.snapshot()
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda *_: errors.append(True)
    try:
        viewer = ConsolidatedViewer(root, journal=client, allow_review=True,
                                    status_provider=ClientStatus())
        root.update()
        _open_scored(viewer)
        root.update()
        dialog, = [w for w in root.winfo_children() if isinstance(w, assignment_review.AssignmentDialog)]
        if before["sessions"][dialog.key]["attribution"] == "review":
            evidence = dialog.evidence.get("1.0", "end")
            _check("Current · Needs review" in evidence and len(dialog.session.active) == 2
                   and all(f"Decision · {key}" in evidence
                           and before["decisions"][key]["review"]["reason"] in evidence
                           for key in dialog.session.active), "Missing conflict evidence in the dialog")
        dialog.person.current(dialog.options.index(person))
        dialog.person.event_generate("<<ComboboxSelected>>")
        dialog.reviewer.set(review["by"])
        dialog.reason.set(review["reason"])
        dialog.permission.invoke()
        with (patch.object(assignment_review.messagebox, "askyesno", return_value=True) as yes,
              patch.object(assignment_review.messagebox, "showerror") as failure):
            dialog.save.invoke()
            root.update()
        _check(not errors and not failure.called and yes.call_count == 1
               and "Pending sync" in viewer.note["text"], "Review did not queue a correction")
        after = client.snapshot()
        operation, = after["decisions"].keys() - before["decisions"].keys()
        _check(operation in viewer.reviews[2][dialog.key].active
               and review["reason"] in viewer.detail.get("1.0", "end") and client.pending == 1,
               "Saved review is absent from the local view")
        viewer.toggle.invoke()
        root.update()
        _check("Pending 1" in viewer.dashboard.status["text"] and not errors,
               "Dashboard failed to show the pending review")
        return operation
    finally:
        root.destroy()


class ReviewDemo:
    """Switch between two isolated journals. A single explicit sync exchanges both."""
    def __init__(self, root, relay, a, b, folder):
        self.root, self.relay, self.folder = root, relay, folder
        self.clients = (a, b)
        self.enrollments = dict(relay.keys)
        self.statuses = {c.phone: ClientStatus() for c in self.clients}
        self.key = folder / "backup-key"
        keygen(self.key)
        for client in self.clients:
            client.opt_in(False)

        tools = tk.Frame(root, bg=PAPER)
        tools.pack(fill="x", padx=20, pady=(12, 0))
        tk.Label(tools, text="Synthetic household", fg=ACCENT, bg=PAPER,
                 font=("TkDefaultFont", 13, "bold")).pack(side="left", padx=(0, 12))
        self.choice = tk.StringVar(root, value="A")
        for c in self.clients:
            ttk.Radiobutton(tools, text=f"Client {c.phone}", value=c.phone,
                            variable=self.choice, command=self.switch).pack(side="left", padx=4)
        self.sync = ttk.Button(tools, text="Sync both", command=self.sync_both)
        self.sync.pack(side="right")
        self.backup = ttk.Button(tools, text="Back up A", command=self.back_up)
        self.backup.pack(side="right", padx=6)
        self.review = ttk.Button(tools, text="Review 16 s session…", command=lambda: _open_scored(self.viewer))
        self.review.pack(side="right")
        self.message = tk.Label(root, fg=MUTED, bg=PAPER, anchor="w", justify="left",
                                text="Offline · Sync access lasts 10 minutes. Closing removes all demo data.")
        self.message.pack(fill="x", padx=20, pady=(8, 0))
        self.viewer = ConsolidatedViewer(root, dashboard=True, allow_review=True,
                                         journal=a, status_provider=self.statuses["A"])
        root.bind("<<JournalReviewed>>", lambda _: self.message.configure(
            text=f"Client {self.choice.get()} · Correction queued · Choose Sync both to share it"))
        root.bind("<<JournalReviewFailed>>", lambda _: self.message.configure(
            text="Correction not saved. Review the refreshed history."))
        root.minsize(880, 660)
        root.geometry("1080x800")
        self._title()

    def _title(self):
        self.root.title(f"Hum Local · Synthetic review · Client {self.choice.get()}")

    def switch(self):
        client, = [c for c in self.clients if c.phone == self.choice.get()]
        self.viewer.journal = client
        self.viewer.status_provider = self.statuses[client.phone]
        self.viewer.show_dashboard = True
        self.viewer.search.set("")
        self.viewer.reload()
        self.backup.configure(text=f"Back up {client.phone}")
        self.message.configure(text=f"Client {client.phone} · Offline · Only this client's history is shown.")
        self._title()

    def sync_both(self):
        a, b = self.clients
        try:
            for client in (a, b, a):
                client.opt_in(True)
                try:
                    self.statuses[client.phone].sync(client, self.relay, self.enrollments[client.phone])
                finally:
                    client.opt_in(False)
            _check(not a.pending and not b.pending and a.snapshot() == b.snapshot(), "Incomplete sync")
            count = sum(s["attribution"] == "review" for s in a.snapshot()["sessions"].values())
            message = f"Both clients match · Needs review {count} · Offline again"
        except PermissionError:
            message = "Sync incomplete · Access expired or withdrawn. Check both clients. Local edits are preserved."
        except (OSError, ValueError, sqlite3.Error):
            message = "Sync incomplete. Some changes may already be shared. Retry to confirm."
        self.message.configure(text=message)
        self.viewer.show_dashboard = True
        self.viewer.reload()

    def back_up(self):
        client = self.viewer.journal
        try:
            self.statuses[client.phone].backup(client, self.folder / str(uuid4()), self.key)
            message = f"Client {client.phone} · Verified temporary backup · Removed when this demo closes"
        except (OSError, ValueError, sqlite3.Error):
            message = "Backup failed. Keep the current journal."
        self.message.configure(text=message)
        self.viewer.reload()


def main():
    argparse.ArgumentParser(description=__doc__, allow_abbrev=False).parse_args()
    with TemporaryDirectory(prefix="hum-review-demo-") as temp:
        folder = Path(temp)
        with (ScopedRelay(folder / "relay", {}, folder / "policy", create=True) as relay,
              Client(folder / "a", "A") as a, Client(folder / "b", "B") as b):
            populate(relay, a, b)
            root = tk.Tk()
            ReviewDemo(root, relay, a, b, folder)
            root.mainloop()


if __name__ == "__main__":
    main()
