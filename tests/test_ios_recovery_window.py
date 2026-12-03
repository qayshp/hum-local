import json
import os
from pathlib import Path
import plistlib
import tempfile
from time import monotonic, sleep
from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    import tkinter as tk

    from hum_local.ios_recovery_window import IPhoneRecoveryWindow, find_backups, new_output
except ModuleNotFoundError as error:
    if error.name not in {"tkinter", "_tkinter"}:
        raise
    raise unittest.SkipTest("Tk is not installed") from error


def backup_at(path, *, encrypted=False):
    path.mkdir(parents=True)
    (path / "Manifest.plist").write_bytes(plistlib.dumps({"IsEncrypted": encrypted}))
    (path / "Manifest.db").touch()
    return path


class WindowsBackupChoices(unittest.TestCase):
    def test_discovers_completed_immediate_backups_and_keeps_existing_exports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            location = root / "standard"
            older = backup_at(location / "older")
            newer = backup_at(location / "archive with date")
            for time, folder in enumerate((older, newer), 1000):
                os.utime(folder / "Manifest.db", (time, time))
            (location / "incomplete").mkdir()
            backup_at(location / "nested" / "ignored")
            self.assertEqual(find_backups([root / "missing", location, location]), [newer, older])
            first = new_output(root)
            first.mkdir()
            (first / "existing.txt").touch()
            self.assertEqual(new_output(root).name, "Colgate iPhone history (2)")
            self.assertEqual(list(first.iterdir()), [first / "existing.txt"])


class RecoveryWindow(unittest.TestCase):
    def setUp(self):
        self.parent = Path(self.enterContext(tempfile.TemporaryDirectory()))
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        with patch("hum_local.ios_recovery_window.backup_locations", return_value=[]):
            self.window = IPhoneRecoveryWindow(self.root, self.parent / "node.exe", self.parent / "read.mjs")
        self.window.parent.set(str(self.parent))

    def finish(self):
        until = monotonic() + 5
        while self.window.queue is not None and monotonic() < until:
            self.root.update()
            sleep(0.01)
        self.assertIsNone(self.window.queue, "Recovery did not finish")

    def test_encrypted_cancel_skips_worker_and_retry_keeps_exact_password(self):
        source = backup_at(self.parent / "backup", encrypted=True)
        self.window.backup.set(str(source))
        result = {"state": "recovered", "selected": {"row_count": 1}, "candidates": [],
                  "brushings": str(self.parent / "new" / "iphone-brushings.jsonl")}
        with (
            patch("hum_local.ios_recovery_window.simpledialog.askstring", side_effect=[None, "  test-only  "]) as prompt,
            patch("hum_local.ios_recovery_window.subprocess.run", return_value=SimpleNamespace(returncode=0)),
            patch("hum_local.ios_recovery_window.recover_backup", return_value=result) as recover,
        ):
            self.window.start()
            self.assertIsNone(self.window.queue)
            recover.assert_not_called()
            self.window.start()
            self.finish()
        self.assertEqual(prompt.call_count, 2)
        self.assertTrue(all(call.kwargs.get("show") for call in prompt.call_args_list))
        self.assertEqual(recover.call_args.kwargs["passphrase"], "  test-only  ")
        self.assertNotIn("test-only", self.window.status.get())
        self.assertEqual(self.window.brushings, Path(result["brushings"]))

    def test_ambiguous_recovery_requires_explicit_choice_and_preserves_domain(self):
        self.window.backup.set(str(backup_at(self.parent / "backup")))
        left = {"domain": "AppDomain-com.colgate.hum", "app_path": "Documents/test.realm",
                "source_sha256": "a", "status": "brushing", "row_count": 1}
        right = {**left, "domain": "AppDomainGroup-group.com.colgate.hum", "source_sha256": "b"}
        result = {"state": "ambiguous", "candidates": [left, {**left, "app_path": "another.realm"}, right]}
        final = {"state": "recovered", "selected": right, "candidates": [right],
                 "brushings": str(self.parent / "new" / "iphone-brushings.jsonl")}
        with (
            patch("hum_local.ios_recovery_window.simpledialog.askstring", side_effect=AssertionError),
            patch("hum_local.ios_recovery_window.subprocess.run", return_value=SimpleNamespace(returncode=0)),
            patch("hum_local.ios_recovery_window.recover_backup", side_effect=[result, final]) as recover,
        ):
            self.window.start()
            self.finish()
            self.assertEqual(self.window.choices, [left, right])
            self.window.start()
            self.assertEqual(recover.call_count, 1)
            self.window.candidates.current(1)
            self.window.start()
            self.finish()
        self.assertEqual(recover.call_args.kwargs["selection"], (right["domain"], right["app_path"]))

    def test_save_report_uses_recovered_rows_and_keeps_existing_files(self):
        backup = backup_at(self.parent / "backup")
        self.window.backup.set(str(backup))
        self.assertTrue(self.window.report.instate(["disabled"]))
        source = self.parent / "iphone-brushings.jsonl"
        recovered = json.dumps({"source": "iOS Realm", "table": "KLBrushing", "row": 1,
                                "fields": {"durationMs": 92000}}).encode("utf-8") + b"\n"
        source.write_bytes(recovered)
        result = {"state": "recovered", "selected": {"row_count": 1}, "candidates": [], "brushings": str(source)}
        with (
            patch("hum_local.ios_recovery_window.subprocess.run", return_value=SimpleNamespace(returncode=0)),
            patch("hum_local.ios_recovery_window.recover_backup", return_value=result),
        ):
            self.window.start()
            self.finish()
        self.assertFalse(self.window.report.instate(["disabled"]))

        destination = self.parent / "for-iphone.json"
        with patch("hum_local.ios_recovery_window.filedialog.asksaveasfilename",
                   side_effect=["", str(backup / "inside.json"), str(destination), str(destination)]):
            self.window.report.invoke()
            self.assertIsNone(self.window.queue)
            self.window.report.invoke()
            self.assertIn("outside the original backup", self.window.status.get())
            self.assertFalse((backup / "inside.json").exists())
            self.window.report.invoke()
            self.finish()
            self.assertIn("with 1 brushing record to", self.window.status.get())
            report = destination.read_bytes()
            self.assertEqual(json.loads(report)["records"][0]["duration_ms"], 92000)
            self.window.report.invoke()
            self.finish()
            self.assertIn("already exists", self.window.status.get())
        self.assertEqual(destination.read_bytes(), report)
        self.assertEqual(source.read_bytes(), recovered)
