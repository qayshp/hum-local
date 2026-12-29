"""Synthetic Windows ZIPs only. No runtime, checkout, network or installation required."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from tools import verify_windows_bundle as audit


COMMIT = "a" * 40
ROOT = "hum-local-windows-arm64"
LAUNCHER = b"@echo off\necho fixture\n"
BUILDER = (b"$runtimeVersion = '3.14.10'\n@'\n" + LAUNCHER
           + b"'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Coach.cmd')\n")


def pe(machine):
    return b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0" + machine.to_bytes(2, "little")


class WindowsBundleTests(TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "renamed build.zip"
        tree = {"hum_local/__init__.py": b"# test\n",
                "docs/windows-quickstart.md": b"Guide\n",
                "tools/windows-dependencies.txt": b"pins\n",
                "tools/apple_health_brushings.py": b"# extractor\n",
                "tools/build_windows_bundle.ps1": BUILDER}
        self.tree = tree
        self.source = self.enterContext(patch.object(audit, "source_tree", return_value=(COMMIT, tree)))
        self.files = {"runtime/python.exe": pe(0xAA64), "runtime/LICENSE.txt": b"notice",
                      audit.MODULES + "__init__.py": b"# test\r\n",
                      "Read me.md": b"Guide\r\n", "windows-dependencies.txt": b"pins\r\n",
                      "tools/apple_health_brushings.py": b"# extractor\n",
                      "Coach.cmd": LAUNCHER.replace(b"\n", b"\r\n"),
                      "build-info.json": self.metadata()}

    @staticmethod
    def metadata(recovery=False):
        return json.dumps(dict(source_commit=COMMIT, architecture="arm64", python_version="3.14.10",
                               iphone_recovery=recovery)).encode()

    def bundle(self, *, recovery=False):
        root = ROOT + ("-iphone-recovery" if recovery else "")
        with ZipFile(self.path, "w") as package:
            for name, content in self.files.items():
                package.writestr(root + "/" + name, content)
        digest = sha256(self.path.read_bytes()).hexdigest()
        self.path.with_suffix(".zip.sha256").write_text(f"{digest}  {self.path.name}\n", encoding="ascii")
        return digest

    def verify(self, **options):
        return audit.verify(self.path, "arm64", "selected-tag", **options)

    def test_selected_source_and_mixed_line_endings(self):
        digest = self.bundle()
        self.assertEqual(self.verify(), dict(source_commit=COMMIT, build_info_present=True, architecture="arm64",
                                             iphone_recovery=False, modules=1, sha256=digest))
        self.source.assert_called_once_with("selected-tag")

    def test_unversioned_requires_opt_in_and_mismatched_metadata_never_passes(self):
        del self.files["build-info.json"]
        self.bundle()
        with self.assertRaisesRegex(ValueError, "build-info"):
            self.verify()
        self.assertFalse(self.verify(allow_unversioned=True)["build_info_present"])
        self.files["build-info.json"] = self.metadata().replace(COMMIT.encode(), b"b" * 40)
        self.bundle()
        with self.assertRaisesRegex(ValueError, "metadata"):
            self.verify(allow_unversioned=True)

    def test_checksum_binds_name_and_archive(self):
        digest = self.bundle()
        for line in (f"{digest}  other.zip", f"{'0' * 64}  {self.path.name}"):
            self.path.with_suffix(".zip.sha256").write_text(line, encoding="ascii")
            with self.assertRaisesRegex(ValueError, "Checksum"):
                self.verify()

    def test_unexpected_member_or_changed_source_fails_even_with_matching_checksum(self):
        for name in ("../escape", "runtime/backup.sqlite", "runtime/snapshot.db-wal", "runtime/hidden.key",
                     "runtime/__pycache__/x", "runtime/records.csv", "runtime/telemetry.log",
                     "runtime/private/session", "coach.CMD", "Coach.cmd", "Read me.md",
                     audit.MODULES + "other.py", audit.MODULES + "__init__.py"):
            with self.subTest(name=name), patch.dict(self.files, {name: b"unexpected"}):
                self.bundle()
                with self.assertRaises(ValueError):
                    self.verify()

    def test_missing_module_and_wrong_python_target(self):
        with patch.dict(self.files):
            del self.files[audit.MODULES + "__init__.py"]
            self.bundle()
            with self.assertRaisesRegex(ValueError, "Missing"):
                self.verify()
        self.files["runtime/python.exe"] = pe(0x8664)
        self.bundle()
        with self.assertRaisesRegex(ValueError, "architecture"):
            self.verify()

    def test_arm_recovery_uses_x64_node_and_realm(self):
        self.files["build-info.json"] = self.metadata(recovery=True)
        self.tree["tools/add-windows-iphone-recovery.ps1"] = BUILDER.replace(b"Coach.cmd", b"iPhone Recovery.cmd")
        self.files["iPhone Recovery.cmd"] = LAUNCHER
        self.tree["tools/windows-iphone-recovery-dependencies.txt"] = b"pins"
        self.files["windows-iphone-recovery-dependencies.txt"] = b"pins"
        for name in ("read.mjs", "package.json", "package-lock.json"):
            self.tree[audit.READER + name] = self.files[audit.READER + name] = b"test"
        for name in ("NODE-LICENSE", "node_modules/realm/LICENSE", "node_modules/@realm/fetch/LICENSE"):
            self.files[audit.READER + name] = b"notice"
        for name in ("node.exe", "node_modules/realm/prebuilds/node/realm.node"):
            self.files[audit.READER + name] = pe(0x8664)
        self.bundle(recovery=True)
        self.assertTrue(self.verify(recovery=True)["iphone_recovery"])
        self.files[audit.READER + "node.exe"] = pe(0xAA64)
        self.bundle(recovery=True)
        with self.assertRaisesRegex(ValueError, "architecture"):
            self.verify(recovery=True)
