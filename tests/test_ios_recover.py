from contextlib import closing, redirect_stdout
from hashlib import sha1, sha256
from io import StringIO
import json
from pathlib import Path
import plistlib
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from hum_local.ios_backup import DOMAIN, GROUP_DOMAIN
from hum_local.ios_recover import PROFILES_FILE, ROWS_FILE, main, recover_backup


HEADER = bytes(16) + b"T-DB" + bytes(4)


def make_backup(backup, candidates):
    backup.mkdir()
    (backup / "Manifest.plist").write_bytes(plistlib.dumps({"IsEncrypted": False}))
    with closing(sqlite3.connect(backup / "Manifest.db")) as db:
        db.execute("CREATE TABLE Files (fileID TEXT, domain TEXT COLLATE NOCASE, relativePath TEXT, flags INTEGER)")
        for domain, app_path, payload in candidates:
            file_id = sha1(f"{domain}-{app_path}".encode()).hexdigest()
            db.execute("INSERT INTO Files VALUES (?, ?, ?, 1)", (file_id, domain, app_path))
            if payload is not None:
                folder = backup / file_id[:2]
                folder.mkdir(exist_ok=True)
                (folder / file_id).write_bytes(payload)
        db.commit()


def snapshot(backup):
    return {p.relative_to(backup): p.read_bytes() for p in backup.rglob("*") if p.is_file()}


def fake_reader(_script, path, option, *args, node="node"):
    data = path.read_bytes()
    kind = data[len(HEADER):].decode()
    digest = sha256(data).hexdigest()
    if option == "--probe":
        if kind == "broken":
            raise RuntimeError("Cannot open this synthetic Realm.")
        if kind == "profiles":
            return {"probe_status": "no_brushing_table", "count": 0}
        return {"probe_status": "brushing", "count": int(kind != "empty"), "source_sha256": digest}
    output = Path(args[0])
    if option == "--out":
        output.write_text(json.dumps({"source": "iOS Realm", "table": "KLBrushing", "row": 1}) + "\n",
                          encoding="utf-8")
        return {"source_sha256": digest, "written": 1}
    if option == "--profile-report":
        output.write_text(json.dumps({"source_sha256": digest, "profiles": []}), encoding="utf-8")
        return {"source_sha256": digest}
    raise AssertionError(option)


class RecoverBackup(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.backup = self.root / "backup"
        self.output = self.root / "new private output"
        self.reader = self.root / "test reader.mjs"
        self.reader.touch()

    def test_recovers_unique_bytes_and_preserves_candidate_failures(self):
        make_backup(self.backup, [
            (DOMAIN, "Documents/empty.realm", HEADER + b"empty"),
            (DOMAIN, "Documents/sessions.realm", HEADER + b"brushing"),
            (DOMAIN, "Documents/missing.realm", None),
            (GROUP_DOMAIN, "Library/backup copy.realm", HEADER + b"brushing"),
            (GROUP_DOMAIN, "Library/cache.realm", HEADER + b"broken"),
            (GROUP_DOMAIN, "Library/profiles.realm", HEADER + b"profiles"),
            (GROUP_DOMAIN, "Library/other.db", b"SQLite format 3\x00"),
            ("AppDomain-example.other", "Documents/private.realm", HEADER + b"foreign"),
            (DOMAIN.swapcase(), "Documents/lookalike.realm", HEADER + b"lookalike"),
        ])
        before = snapshot(self.backup)
        with patch("hum_local.ios_recover._call_reader", side_effect=fake_reader) as reader:
            result = recover_backup(self.backup, self.output, reader=self.reader, upgrade_copy=True)
        self.assertEqual(result["state"], "recovered")
        self.assertEqual(result["selected"]["app_path"], "Documents/sessions.realm")
        self.assertEqual(result["selected"]["row_count"], 1)
        self.assertEqual(set(p.name for p in self.output.iterdir()), {ROWS_FILE, PROFILES_FILE})
        self.assertEqual(snapshot(self.backup), before)
        self.assertEqual({p.name for p in self.root.iterdir()}, {self.backup.name, self.output.name, self.reader.name})
        by_path = {entry["app_path"]: entry for entry in result["candidates"]}
        self.assertEqual(by_path["Documents/empty.realm"]["row_count"], 0)
        self.assertEqual(by_path["Documents/missing.realm"]["status"], "missing_payload")
        self.assertEqual(by_path["Library/cache.realm"]["status"], "unreadable")
        self.assertEqual(by_path["Library/profiles.realm"]["status"], "no_brushing_table")
        self.assertEqual(by_path["Library/other.db"]["status"], "not_realm")
        self.assertNotIn("Documents/private.realm", by_path)
        self.assertNotIn("Documents/lookalike.realm", by_path)
        self.assertTrue(all(call.args[-1] == "--upgrade-copy" for call in reader.call_args_list))
        self.assertTrue(all("path" not in candidate for candidate in result["candidates"]))

    def test_multiple_different_realms_require_an_exact_selection(self):
        left = (DOMAIN, "Documents/a.realm")
        right = (GROUP_DOMAIN, "Documents/a.realm")
        make_backup(self.backup, [(*left, HEADER + b"first"), (*right, HEADER + b"second")])
        with patch("hum_local.ios_recover._call_reader", side_effect=fake_reader):
            result = recover_backup(self.backup, self.output, reader=self.reader)
            self.assertEqual(result["state"], "ambiguous")
            self.assertFalse(self.output.exists())
            with self.assertRaisesRegex(ValueError, "match exactly one"):
                recover_backup(self.backup, self.output, reader=self.reader, selection=(right[0], "wrong.realm"))
            result = recover_backup(self.backup, self.output, reader=self.reader, selection=right)
        self.assertEqual((result["selected"]["domain"], result["selected"]["app_path"]), right)
        self.assertEqual(len(result["candidates"]), 1)

    def test_abandons_both_exports_on_source_mismatch_and_refuses_to_overwrite(self):
        make_backup(self.backup, [(DOMAIN, "Documents/a.realm", HEADER + b"brushing")])

        def mismatched_reader(script, path, option, *args, node="node"):
            summary = fake_reader(script, path, option, *args, node=node)
            if option == "--profile-report":
                summary["source_sha256"] = "0" * 64
            return summary

        with patch("hum_local.ios_recover._call_reader", side_effect=mismatched_reader) as call:
            with self.assertRaisesRegex(RuntimeError, "changed after inspection"):
                recover_backup(self.backup, self.output, reader=self.reader)
            self.assertFalse(self.output.exists())
            call.reset_mock()
            with self.assertRaisesRegex(ValueError, "outside the backup"):
                recover_backup(self.backup, self.backup / "new", reader=self.reader)
            self.output.mkdir()
            with self.assertRaises(FileExistsError):
                recover_backup(self.backup, self.output, reader=self.reader)
            call.assert_not_called()

    def test_encrypted_cli_prompts_once_and_prints_only_result_json(self):
        make_backup(self.backup, [])
        (self.backup / "Manifest.plist").write_bytes(plistlib.dumps({"IsEncrypted": True}))
        password = "fictional fixture password"

        def stage(backup, passphrase, directory, selection):
            self.assertEqual((backup, passphrase, selection), (self.backup, password, None))
            path = directory / "staged.realm"
            path.write_bytes(HEADER + b"brushing")
            return [{"domain": DOMAIN, "app_path": "a.realm", "status": "staged", "path": path}]

        output = StringIO()
        with (
            redirect_stdout(output),
            patch("hum_local.ios_encrypted.encrypted_backend"),
            patch("hum_local.ios_encrypted.prompt_password", return_value=password) as prompt,
            patch("hum_local.ios_encrypted.stage_encrypted_candidates", side_effect=stage),
            patch("hum_local.ios_recover._call_reader", side_effect=fake_reader) as reader,
        ):
            result = main([str(self.backup), str(self.output), "--reader", str(self.reader)])
        prompt.assert_called_once_with()
        self.assertEqual(result, 0)
        self.assertTrue(json.loads(output.getvalue())["encrypted"])
        self.assertNotIn(password, output.getvalue())
        self.assertNotIn(password, repr(reader.call_args_list))

    def test_cli_passes_selected_runtime_to_probe_and_both_exports(self):
        make_backup(self.backup, [(DOMAIN, "Documents/a.realm", HEADER + b"brushing")])
        node = self.root / "Alternate Node" / "node.exe"
        node.parent.mkdir()
        node.touch()
        with (redirect_stdout(StringIO()),
              patch("hum_local.ios_recover._call_reader", side_effect=fake_reader) as reader):
            status = main([str(self.backup), str(self.output), "--reader", str(self.reader), "--node", str(node)])
        self.assertEqual(status, 0)
        self.assertEqual([call.args[2] for call in reader.call_args_list], ["--probe", "--out", "--profile-report"])
        self.assertEqual([call.kwargs["node"] for call in reader.call_args_list], [node.resolve()] * 3)
