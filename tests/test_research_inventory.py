from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from tools import research_inventory as inventory


def example():
    return {sha256(data).hexdigest(): (len(data), group)
            for data, group in [(b"alpha", "One"), (b"bravo", "One"), (b"charlie", "Two")]}


def example_selection(*, names):
    catalog = example()
    names.update({digest: f"android/{i}.apk" for i, digest in enumerate(catalog)})
    return catalog


def run(*args):
    with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors:
        status = inventory.main([str(arg) for arg in args])
    return status, output.getvalue(), errors.getvalue()


class ResearchInventoryTests(TestCase):
    def test_published_whole_files(self):
        names = {}
        catalog = inventory.expected(names=names)
        self.assertEqual(catalog, inventory.expected())
        self.assertEqual(names.keys(), catalog.keys())
        self.assertEqual(Counter(name.rsplit("/", 1)[0] for name in names.values()), {
            "android": 38, "legacy": 32, "ios": 71, "firmware": 3,
            "unity/ANDROID": 6, "unity/IOS": 6, "games": 3,
        })
        self.assertIn("legacy/com.colgate.colgateconnect-1848.apk", names.values())
        self.assertIn("unity/IOS/scenes_gopirate_2-5", names.values())
        self.assertEqual(len({name.lower() for name in names.values()}), 159)
        self.assertEqual(len(catalog), 159)
        self.assertEqual(sum(size for size, _ in catalog.values()), 20_885_340_329)
        self.assertEqual(Counter(group for _, group in catalog.values()), {
            "Android hum": 38, "Earlier Android": 32, "iPhone": 71,
            "Firmware": 3, "Unity bundles": 12, "Preservation ZIPs": 3,
        })
        measures = inventory.ROOT / "evidence" / "game-asset-evidence.json"
        linux = json.loads(measures.read_text(encoding="utf-8"))["linux_bundle_verification"]
        self.assertIn(linux["clean_copy"]["sha256"], catalog)
        self.assertNotIn(linux["historical_zip"]["sha256"], catalog)

    def test_selection_uses_verified_sources_in_directory_order(self):
        with TemporaryDirectory() as tmp, patch.object(inventory, "expected", example_selection):
            root = Path(tmp).resolve()
            first, second = root / "private-one", root / "private-two"
            first.mkdir()
            second.mkdir()
            files = {first / "weird.ipa": b"alpha", first / "no-extension": b"bravo",
                     second / "personal name": b"charlie"}
            for path, data in files.items():
                path.write_bytes(data)
            (second / "duplicate").write_bytes(b"alpha")
            (first / "corrupt").write_bytes(b"bravX")
            (second / "extra").write_bytes(b"")
            target = root / "private-list.json"
            self.assertEqual(run("--selection", target, first, second),
                             (0, "One 2/2\nTwo 1/1\nMissing 0  Extra 2  Duplicate 1\n", ""))
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), [
                dict(name=f"android/{i}.apk", source=str(path), bytes=len(data), sha256=sha256(data).hexdigest())
                for i, (path, data) in enumerate(files.items())
            ])
            if os.name != "nt":
                self.assertEqual(target.stat().st_mode & 0o077, 0)
            saved = target.read_bytes()
            self.assertEqual(run("--selection", target, first, second)[0], 2)
            self.assertEqual(target.read_bytes(), saved)

    def test_selection_needs_all_files_and_a_private_destination(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / "private-input"
            folder.mkdir()
            target = root / "private-list.json"
            self.assertEqual(run("--selection", target, folder)[0], 1)
            self.assertFalse(target.exists())
            with patch.object(inventory, "expected", side_effect=FileNotFoundError(str(folder))):
                status, output, error = run("--selection", target, folder)
                self.assertEqual((status, output), (2, ""))
                self.assertNotIn(str(folder), error)
                self.assertFalse(target.exists())
            with patch.object(inventory, "ROOT", root):
                target = folder / "private-list.json"
                self.assertEqual(run("--selection", target, folder)[0], 2)
                self.assertFalse(target.exists())
            for args in [[], [target], [target, ""]]:
                self.assertEqual(run("--selection", *args)[0], 2)

    def test_catalog_rejects_unsafe_and_case_colliding_archive_names(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "evidence").mkdir()
            manifest = root / "evidence" / "android-archives.json"
            rows = [{"bytes": 10, "sha256": f"{i:064x}", "file": f"{i}.apk"} for i in range(38)]
            for invalid in ("../file", "sub/file", "a\\file", "CON.apk", "end.", "1.APK"):
                rows[-1]["file"] = invalid
                manifest.write_text(json.dumps({"archives": rows}), encoding="utf-8")
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    inventory.expected(root, names={})

    def test_renames_duplicates_and_extras_are_read_only(self):
        with TemporaryDirectory() as tmp, patch.object(inventory, "expected", return_value=example()):
            root = Path(tmp).resolve()
            sub = root / "private"
            sub.mkdir()
            files = {
                sub / "renamed.zip": b"alpha", root / "another": b"alpha",
                root / "renamed.zip": b"bravo", sub / "without-extension": b"charlie",
                root / "unrelated": b"", sub / "same-size": b"delta",
            }
            for path, data in files.items():
                path.write_bytes(data)
            self.assertEqual(run(root), (0, "One 2/2\nTwo 1/1\nMissing 0  Extra 2  Duplicate 1\n", ""))
            self.assertEqual({p: p.read_bytes() for p in root.rglob("*") if p.is_file()}, files)

    def test_mismatch_and_archived_payload_do_not_count(self):
        with TemporaryDirectory() as tmp, patch.object(inventory, "expected", return_value=example()):
            root = Path(tmp).resolve()
            (root / "alpha").write_bytes(b"alpha")
            (root / "bravo").write_bytes(b"bravX")
            with ZipFile(root / "outer", "w") as archive:
                archive.writestr("charlie", b"charlie")
            self.assertEqual(run(root), (1, "One 1/2\nTwo 0/1\nMissing 2  Extra 2  Duplicate 0\n", ""))

    def test_digest_must_match_its_own_size(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "first").write_bytes(b"alpha")
            catalog = example()
            catalog[sha256(b"alpha").hexdigest()] = 7, "Two"
            self.assertEqual(inventory.compare(root, catalog), ({}, 1, 0))

    def test_reject_truncated_duplicate_or_invalid_inventory(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "evidence").mkdir()
            manifest = root / "evidence" / "android-archives.json"
            rows = [{"bytes": 10, "sha256": f"{i:064x}"} for i in range(38)]
            for bad in (rows[:-1], rows[:-1] + rows[:1], rows[:-1] + [dict(rows[-1], bytes=True)],
                        rows[:-1] + [dict(rows[-1], sha256="private")]):
                manifest.write_text(json.dumps({"archives": bad}), encoding="utf-8")
                with self.assertRaises(ValueError):
                    inventory.expected(root)

    def test_links_at_any_level_do_not_produce_partial_counts(self):
        for level in ("ancestor", "folder", "child", "file"):
            with self.subTest(level=level), TemporaryDirectory() as tmp:
                base = Path(tmp).resolve()
                root = base / "private" / "folder"
                child = root / "child"
                child.mkdir(parents=True)
                file = child / "file"
                file.write_bytes(b"alpha")
                link = {"ancestor": root.parent, "folder": root, "child": child, "file": file}[level]
                target = link.rename(base / "target")
                try:
                    link.symlink_to(target, target_is_directory=level != "file")
                except OSError as error:
                    if getattr(error, "winerror", None) != 1314:
                        raise
                    self.skipTest("Creating symbolic links requires Windows permission")
                except NotImplementedError:
                    self.skipTest("Creating symbolic links requires local support")
                status, output, error = run(root)
                self.assertEqual((status, output), (2, ""))
                self.assertNotIn("private", error)
                target_list = base / "selection.json"
                self.assertEqual(run("--selection", target_list, root)[0], 2)
                self.assertFalse(target_list.exists())
                if level != "file":
                    self.assertEqual(run("--selection", link / "list.json", target)[0], 2)
                    self.assertFalse((target / "list.json").exists())

    def test_errors_do_not_expose_names_or_hashes(self):
        with TemporaryDirectory() as tmp:
            missing = Path(tmp).resolve() / "private" / next(iter(example()))
            for args in ([missing], [missing, missing], []):
                status, output, error = run(*args)
                self.assertEqual((status, output), (2, ""))
                self.assertNotIn("private", error)
                self.assertNotIn(missing.name, error)
