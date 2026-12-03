"""Open a completed local iPhone backup and recover Colgate brushing records."""

import argparse
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import subprocess
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .ios_history_report import write_history_report
from .ios_recover import _is_encrypted, recover_backup


def backup_locations():
    paths = [Path.home() / "Apple" / "MobileSync" / "Backup"]
    if appdata := os.environ.get("APPDATA"):
        paths.append(Path(appdata) / "Apple Computer" / "MobileSync" / "Backup")
    return paths


def find_backups(locations):
    backups = {}
    for location in locations:
        try:
            children = list(location.iterdir())
        except OSError:
            continue
        for child in children:
            try:
                directory = child.resolve(strict=True)
                if (directory.parent == location.resolve()
                        and (directory / "Manifest.plist").is_file()
                        and (directory / "Manifest.db").is_file()):
                    backups[directory] = (directory / "Manifest.db").stat().st_mtime
            except (OSError, RuntimeError):
                continue
    return sorted(backups, key=backups.get, reverse=True)


def new_output(parent):
    name = "Colgate iPhone history"
    destination = parent / name
    number = 2
    while destination.exists() or destination.is_symlink():
        destination = parent / f"{name} ({number})"
        number += 1
    return destination


def candidate_options(result):
    unique = {}
    for entry in result["candidates"]:
        if entry.get("status") == "brushing" and entry.get("row_count", 0) > 0:
            unique.setdefault(entry["source_sha256"], entry)
    return list(unique.values())


def run_recovery(queue, backup, output, password, selection, upgrade, node, reader):
    try:
        # Resolve the bundled Realm dependency before inspecting candidate databases.
        check = subprocess.run(
            [str(node), "--input-type=module", "--eval", "await import('realm'); process.exit(0);"],
            cwd=reader.parent, capture_output=True, timeout=45, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if check.returncode:
            raise RuntimeError("The bundled Realm reader could not start. Extract the entire ZIP and try again.")
        result = recover_backup(backup, output, passphrase=password, selection=selection,
                                upgrade_copy=upgrade, node=node, reader=reader)
    except Exception as error:
        # Keep app output free of passwords even if a dependency includes one in an error.
        text = str(error)
        if type(error).__name__ == "IncorrectPassphraseError":
            text = "That password could not open this backup. Try the existing backup password again."
        elif password:
            text = text.replace(password, "••••")
        queue.put((None, text))
    else:
        queue.put((result, None))


def run_history_report(queue, source, output):
    try:
        count = write_history_report(source, output)
    except (OSError, ValueError, OverflowError, RecursionError) as error:
        queue.put(f"Could not save the iPhone report. {error}")
    else:
        records = "brushing record" if count == 1 else "brushing records"
        queue.put(f"Saved the iPhone report with {count:,} {records} to {output}.")


class IPhoneRecoveryWindow:
    def __init__(self, root, node, reader):
        self.root, self.node, self.reader = root, node, reader
        self.locations = backup_locations()
        self.backup = tk.StringVar(root)
        self.parent = tk.StringVar(root)
        self.status = tk.StringVar(root, "Choose a completed backup and where to save the recovered files.")
        self.upgrade = tk.BooleanVar(root)
        self.queue = None
        self.choices = []
        self.brushings = None
        root.title("Hum Local · Recover iPhone history")
        root.minsize(650, 348)
        root.protocol("WM_DELETE_WINDOW", self.close)

        frame = ttk.Frame(root, padding=22)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text="Recover iPhone history", font=("Segoe UI", 19, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 14))
        ttk.Label(frame, text="Completed Apple Devices or iTunes backup").grid(row=1, column=0, sticky="w")
        self.backups = ttk.Combobox(frame, textvariable=self.backup, values=[str(path) for path in find_backups(
            self.locations)], state="readonly", width=68)
        self.backups.grid(row=2, column=0, sticky="ew", pady=(4, 12))
        self.backups.bind("<<ComboboxSelected>>", self.backup_changed)
        self.browse_backup = ttk.Button(frame, text="Choose folder…", command=self.choose_backup)
        self.browse_backup.grid(row=2, column=1, padx=(8, 0), sticky="n", pady=4)

        ttk.Label(frame, text="Save inside this folder").grid(row=3, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.parent, state="readonly").grid(
            row=4, column=0, sticky="ew", pady=(4, 8))
        self.browse_output = ttk.Button(frame, text="Choose folder…", command=self.choose_output)
        self.browse_output.grid(row=4, column=1, padx=(8, 0), sticky="n", pady=4)

        self.older = ttk.Checkbutton(frame, text="Allow upgrading a temporary copy of an older database",
                                     variable=self.upgrade)
        self.older.grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 8))
        self.candidates = ttk.Combobox(frame, state="readonly", width=68)
        self.candidates.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.candidates.bind("<<ComboboxSelected>>", self.refresh)
        self.candidates.grid_remove()
        ttk.Label(frame, textvariable=self.status, wraplength=590).grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(4, 8))
        self.progress = ttk.Progressbar(frame, mode="indeterminate")
        self.progress.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.progress.grid_remove()
        buttons = ttk.Frame(frame)
        buttons.grid(row=9, column=0, columnspan=2, sticky="ew")
        self.recover = ttk.Button(buttons, text="Recover brushing records", command=self.start)
        self.recover.pack(side="left")
        self.view = ttk.Button(buttons, text="View recovered brushings", command=self.open_history, state="disabled")
        self.view.pack(side="left", padx=(8, 0))
        self.report = ttk.Button(buttons, text="Save report for iPhone…", command=self.save_report, state="disabled")
        self.report.pack(side="left", padx=(8, 0))
        self.refresh()

    def refresh(self, _event=None):
        ready = self.backup.get() and self.parent.get() and (not self.choices or self.candidates.current() >= 0)
        self.recover.configure(state="normal" if ready and self.queue is None else "disabled")
        self.report.configure(state="normal" if self.brushings and self.queue is None else "disabled")

    def backup_changed(self, _event=None):
        self.choices = []
        self.candidates.set("")
        self.candidates.grid_remove()
        self.brushings = None
        self.view.configure(state="disabled")
        self.status.set("Ready to recover." if self.parent.get() else "Choose where to save the recovered files.")
        self.refresh()

    def choose_backup(self):
        initial = next((path for path in self.locations if path.is_dir()), Path.home())
        selected = filedialog.askdirectory(parent=self.root, initialdir=initial,
                                           title="Choose the folder that contains Manifest.db", mustexist=True)
        if selected:
            self.backup.set(selected)
            self.backup_changed()

    def choose_output(self):
        initial = self.parent.get() or str(Path.home())
        selected = filedialog.askdirectory(parent=self.root, initialdir=initial,
                                           title="Choose where to create the recovered history folder", mustexist=True)
        if selected:
            self.parent.set(selected)
            if self.backup.get() and not self.choices:
                self.status.set("Ready to recover.")
            self.refresh()

    def start(self):
        if self.queue is not None or not self.backup.get() or not self.parent.get():
            return
        backup = Path(self.backup.get())
        output = new_output(Path(self.parent.get()))
        try:
            backup = backup.resolve(strict=True)
            if output.resolve().is_relative_to(backup):
                raise ValueError("Choose a save location outside the backup folder.")
            encrypted = _is_encrypted(backup)
        except (OSError, ValueError) as error:
            self.status.set(str(error))
            return
        selection = None
        if self.choices:
            index = self.candidates.current()
            if index < 0:
                return
            entry = self.choices[index]
            selection = entry["domain"], entry["app_path"]
        password = None
        if encrypted:
            password = simpledialog.askstring("Encrypted iPhone backup", "Enter your existing backup password.",
                                               parent=self.root, show="•")
            if password is None:
                return
            if not password:
                self.status.set("Enter the existing password for this backup.")
                return

        self.queue = SimpleQueue()
        self.brushings = None
        self.view.configure(state="disabled")
        for widget in (self.browse_backup, self.browse_output, self.older, self.backups, self.candidates):
            widget.configure(state="disabled")
        self.refresh()
        self.status.set("Reading the saved backup. Large databases can take a few minutes.")
        self.progress.grid()
        self.progress.start()
        Thread(target=run_recovery, args=(self.queue, backup, output, password, selection, self.upgrade.get(),
                                          self.node, self.reader)).start()
        self.root.after(75, self.finish)

    def finish(self):
        try:
            result, error = self.queue.get_nowait()
        except Empty:
            self.root.after(75, self.finish)
            return
        self.queue = None
        self.progress.stop()
        self.progress.grid_remove()
        for widget in (self.browse_backup, self.browse_output, self.older):
            widget.configure(state="normal")
        self.backups.configure(state="readonly")
        self.candidates.configure(state="readonly")
        if error is not None:
            self.status.set(error)
            self.refresh()
            return

        unreadable = any(row["status"] in {"missing_payload", "unreadable"} for row in result["candidates"])
        if result["state"] == "ambiguous":
            self.choices = candidate_options(result)
            self.candidates.configure(values=[f'{row["app_path"]} · {row["domain"]} · {row["row_count"]} records'
                                             for row in self.choices])
            self.candidates.set("")
            self.candidates.grid()
            self.status.set("More than one database contains brushings. Choose one and recover it.")
        elif result["state"] == "recovered":
            self.brushings = Path(result["brushings"])
            count = result["selected"]["row_count"]
            note = " Some other candidates were unavailable or unreadable." if unreadable else ""
            self.status.set(f"Recovered {count} brushing records to {self.brushings.parent}.{note}")
            self.view.configure(state="normal")
        elif unreadable:
            message = "Recovery found an unavailable or unreadable Colgate database."
            if not self.upgrade.get():
                message += " For an older backup, try allowing a temporary database upgrade."
            self.status.set(message)
        elif result["candidates"]:
            self.status.set("The available Colgate database candidates contain no recoverable brushing records.")
        else:
            self.status.set("This backup has no Colgate database candidates in the supported app folders.")
        self.refresh()

    def open_history(self):
        if self.brushings:
            from .history_viewer import HistoryWindow, IPHONE_EXPORT

            window = HistoryWindow(tk.Toplevel(self.root))
            window._load(self.brushings, IPHONE_EXPORT)

    def save_report(self):
        if self.brushings is None or self.queue is not None:
            return
        filename = filedialog.asksaveasfilename(parent=self.root, title="Save recovered history for Hum Coach",
                                                initialdir=str(self.brushings.parent),
                                                initialfile="colgate-history-for-iphone.json", defaultextension=".json",
                                                filetypes=[("Hum Coach report", "*.json")], confirmoverwrite=False)
        if not filename:
            return
        output = Path(filename)
        try:
            if output.resolve().is_relative_to(Path(self.backup.get()).resolve()):
                raise ValueError("Choose a save location outside the original backup folder.")
        except (OSError, ValueError) as error:
            self.status.set(str(error))
            return
        self.queue = SimpleQueue()
        self.refresh()
        self.status.set("Preparing the recovered brushing report for Hum Coach.")
        self.progress.grid()
        self.progress.start()
        Thread(target=run_history_report, args=(self.queue, self.brushings, output)).start()
        self.root.after(75, self.finish_report)

    def finish_report(self):
        try:
            message = self.queue.get_nowait()
        except Empty:
            self.root.after(75, self.finish_report)
            return
        self.queue = None
        self.progress.stop()
        self.progress.grid_remove()
        self.status.set(message)
        self.refresh()

    def close(self):
        if self.queue is None:
            self.root.destroy()
        else:
            self.status.set("The current task is still running. You can close this window when it finishes.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", type=Path, required=True, help="bundled x64 Node.js executable")
    parser.add_argument("--reader", type=Path, required=True, help="bundled Realm read.mjs file")
    args = parser.parse_args(argv)
    if not args.node.is_file() or not args.reader.is_file():
        parser.error("Extract the entire recovery ZIP so the bundled Node.js and Realm reader are available.")
    root = tk.Tk()
    IPhoneRecoveryWindow(root, args.node.resolve(), args.reader.resolve())
    root.mainloop()


if __name__ == "__main__":
    main()
