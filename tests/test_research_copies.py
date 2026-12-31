"""Exercise ciphertext selection with invented bytes, without keys or decryption."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import research_copies


def record(name, data):
    return {"name": name, "bytes": len(data), "sha256": sha256(data).hexdigest()}


class ResearchCopiesTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.root / "source"
        self.source.mkdir()
        self.target = self.root / "copies"
        self.receipt = self.root / "receipt.json"
        self.files = {
            "first.tar.age": b"age-encryption.org/v1\nexample\x00",
            "second.tar.age": b"age-encryption.org/v1\nother example\xff",
        }
        self.rows = [record(name, data) for name, data in self.files.items()]
        for name, data in self.files.items():
            (self.source / name).write_bytes(data)
        self.write_receipt(self.rows)

    def write_receipt(self, rows):
        self.receipt.write_text(json.dumps(rows), encoding="utf-8")

    def assert_rejected(self):
        before = set(self.root.iterdir())
        with self.assertRaises((ValueError, OSError)):
            research_copies.check(self.receipt, self.source, self.target)
        self.assertFalse(self.target.exists())
        self.assertEqual(set(self.root.iterdir()), before)

    def test_verify_and_copy_only_receipted_files(self):
        extras = {"unlisted.tar.age": b"age-encryption.org/v1\nextra", "notes.txt": b"local"}
        for name, data in extras.items():
            (self.source / name).write_bytes(data)
        receipt = self.receipt.read_bytes()
        expected = (len(self.files), sum(map(len, self.files.values())))
        self.assertEqual(research_copies.check(self.receipt, self.source), expected)
        self.assertFalse(self.target.exists())
        self.assertEqual(research_copies.check(self.receipt, self.source, self.target), expected)
        self.assertEqual({p.name: p.read_bytes() for p in self.target.iterdir()}, self.files)
        self.assertEqual({p.name: p.read_bytes() for p in self.source.iterdir()}, self.files | extras)
        self.assertEqual(self.receipt.read_bytes(), receipt)
        self.assertEqual(research_copies.check(self.receipt, self.target), expected)

    def test_existing_destination_is_preserved(self):
        self.target.mkdir()
        with self.assertRaises((ValueError, OSError)):
            research_copies.check(self.receipt, self.source, self.target)
        self.assertEqual(list(self.target.iterdir()), [])
        existing = self.target / "first.tar.age"
        existing.write_bytes(b"keep")
        with self.assertRaises((ValueError, OSError)):
            research_copies.check(self.receipt, self.source, self.target)
        self.assertEqual(list(self.target.iterdir()), [existing])
        self.assertEqual(existing.read_bytes(), b"keep")

    def test_damaged_copy_fails_readback(self):
        def damaged_copy(src, out, *args, **kwargs):
            out.write(src.read()[:-1] + b"!")

        with patch.object(research_copies.shutil, "copyfileobj", damaged_copy):
            with self.assertRaises(ValueError):
                research_copies.check(self.receipt, self.source, self.target)
        self.assertEqual({p.name: p.read_bytes() for p in self.source.iterdir()}, self.files)

    def test_missing_changed_or_nonregular_second_file_leaves_no_copy(self):
        second = self.source / "second.tar.age"
        data = second.read_bytes()
        for changed in (data[:-1], data[:-1] + b"!", data + b"!"):
            with self.subTest(length=len(changed)):
                second.write_bytes(changed)
                self.assert_rejected()
                self.assertEqual(second.read_bytes(), changed)
        second.unlink()
        self.assert_rejected()
        second.mkdir()
        self.assert_rejected()

    def test_correct_receipt_does_not_allow_plaintext(self):
        plain = b"plaintext\nage-encryption.org/v1\n"
        (self.source / "second.tar.age").write_bytes(plain)
        self.write_receipt([self.rows[0], record("second.tar.age", plain)])
        self.assert_rejected()

    def test_only_safe_archive_basenames(self):
        data = self.files["first.tar.age"]
        # Valid bytes at each path distinguish name rejection from a missing file.
        for name in ("../outside.tar.age", "nested/file.tar.age", "file.age", "file.tar"):
            with self.subTest(name=name):
                path = self.source / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(data)
                self.write_receipt([record(name, data)])
                self.assert_rejected()
                self.assertEqual(path.read_bytes(), data)

    def test_invalid_receipts_and_case_collisions(self):
        row = self.rows[0]
        data = self.files[row["name"]]
        other = "FIRST.tar.age"
        (self.source / other).write_bytes(data)
        for invalid in ([], row, [row, row], [row, record(other, data)],
                        [dict(row, bytes=str(len(data)))], [dict(row, bytes=len(data) + 1)],
                        [dict(row, sha256=row["sha256"].upper())], [dict(row, sha256="0" * 64)]):
            with self.subTest(receipt=invalid):
                self.write_receipt(invalid)
                self.assert_rejected()

    def test_linked_file_and_source_ancestor(self):
        parent = self.root / "parent"
        parent.mkdir()
        self.source = self.source.rename(parent / "source")
        for entry in (self.source / "first.tar.age", parent):
            with self.subTest(entry=entry.name):
                saved = entry.rename(self.root / "saved")
                try:
                    entry.symlink_to(saved, target_is_directory=saved.is_dir())
                except OSError as error:
                    if getattr(error, "winerror", None) != 1314:
                        raise
                    self.skipTest("Creating symbolic links requires Windows permission")
                except NotImplementedError:
                    self.skipTest("Creating symbolic links requires local support")
                self.assert_rejected()
                entry.unlink()
                saved.rename(entry)
