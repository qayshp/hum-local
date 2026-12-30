from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import which
import tarfile
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import research_backup as backup


def repack(entries):
    stream = BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for member, data in entries:
            archive.addfile(member, BytesIO(data) if data is not None else None)
    stream.seek(0)
    return stream


class ResearchBackupTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.target = self.root / "restored"
        self.files = {"first.bin": b"alpha", "nested/second.bin": b"\x00bravo\xff"}
        self.selection = []
        for index, (name, data) in enumerate(self.files.items()):
            source = self.root / f"source-{index}"
            source.write_bytes(data)
            self.selection.append((name, source, sha256(data).hexdigest(), len(data)))

    def archive(self):
        stream = BytesIO()
        backup.write_archive(stream, self.selection)
        stream.seek(0)
        return stream

    def test_round_trip_preserves_bytes_and_relative_names(self):
        self.assertEqual(backup.read_archive(self.archive(), self.target), (2, 12))
        for name, source, _, _ in self.selection:
            self.assertEqual((self.target / name).read_bytes(), self.files[name])
            self.assertEqual(source.read_bytes(), self.files[name])

    def test_write_checks_both_inventory_measurements(self):
        name, source, digest, size = self.selection[-1]
        for bad in ((name, source, "0" * 64, size), (name, source, digest, size + 1)):
            with self.subTest(measurements=bad[2:]), self.assertRaises((ValueError, OSError)):
                backup.write_archive(BytesIO(), [self.selection[0], bad])

    def test_only_portable_relative_names(self):
        self.assertIsNone(backup.validate_name("nested/second.bin"))
        for name in ("", ".", "..", "./file", "dir/../file", "dir//file", "dir/", "/file",
                     "C:/file", r"dir\file", "file:stream", "file\x00", "NUL.txt", "dir/COM1",
                     "file.", "file "):
            with self.subTest(name=name), self.assertRaises(ValueError):
                backup.validate_name(name)

    def test_existing_target_untouched(self):
        self.target.mkdir()
        with self.assertRaises((ValueError, OSError)):
            backup.read_archive(self.archive(), self.target)
        self.assertEqual(list(self.target.iterdir()), [])
        original = self.target / "first.bin"
        original.write_bytes(b"keep")
        with self.assertRaises((ValueError, OSError)):
            backup.read_archive(self.archive(), self.target)
        self.assertEqual(list(self.target.iterdir()), [original])
        self.assertEqual(original.read_bytes(), b"keep")

    def test_reject_modified_archive_and_discard_partial_restore(self):
        with tarfile.open(fileobj=self.archive(), mode="r:") as archive:
            entries = [(member, archive.extractfile(member).read() if member.isfile() else None)
                       for member in archive]
        control = self.root / "control"
        self.assertEqual(backup.read_archive(repack(entries), control), (2, 12))
        expected = set(self.root.iterdir())
        # Change a payload without assuming a manifest layout or archive prefix.
        index = max(i for i, (_, data) in enumerate(entries) if data in self.files.values())
        before, (member, data), after = entries[:index], entries[index], entries[index + 1:]
        symlink = tarfile.TarInfo(member.name)
        symlink.type, symlink.linkname = tarfile.SYMTYPE, "first.bin"
        hardlink = tarfile.TarInfo(member.name)
        hardlink.type, hardlink.linkname = tarfile.LNKTYPE, "first.bin"
        shortened = tarfile.TarInfo(member.name)
        shortened.size = len(data) - 1
        unsafe = tarfile.TarInfo("../outside")
        unsafe.size = len(data)
        for change, altered in {
            "missing": before + after,
            "extra": entries + [(tarfile.TarInfo("unlisted"), b"")],
            "duplicate": entries + [(member, data)],
            "digest": before + [(member, b"!" + data[1:])] + after,
            "size": before + [(shortened, data[:-1])] + after,
            "path": before + [(unsafe, data)] + after,
            "symlink": before + [(symlink, None)] + after,
            "hardlink": before + [(hardlink, None)] + after,
        }.items():
            with self.subTest(change=change):
                stream = repack(altered)
                with self.assertRaises((ValueError, OSError)):
                    backup.read_archive(stream, self.target)
                self.assertEqual(set(self.root.iterdir()), expected)


@skipUnless(which("age") and which("age-keygen"), "Requires age and age-keygen on PATH")
class AgeBackupTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.target = self.root / "restored"
        self.archive = self.root / "example.age"
        self.identity = backup.age_output(["age-keygen"])
        # The complete file and tar end markers fit in the first 64 KiB.
        # A second age chunk contains padding, so late errors must still abort.
        self.data = b"example file\x00\x01\x02" * 4096
        source = self.root / "source"
        source.write_bytes(self.data)
        self.selection = [("nested/item", source, sha256(self.data).hexdigest(), len(self.data))]
        backup.encrypt(self.selection, self.archive, self.identity)

    def test_encrypted_round_trip_and_no_overwrite(self):
        ciphertext = self.archive.read_bytes()
        self.assertNotIn(b"example file", ciphertext)
        self.assertEqual(backup.decrypt(self.archive, self.target, self.identity), (1, len(self.data)))
        restored = self.target / "nested/item"
        self.assertEqual(restored.read_bytes(), self.data)
        with self.assertRaises(FileExistsError):
            backup.encrypt(self.selection, self.archive, self.identity)
        self.assertEqual(self.archive.read_bytes(), ciphertext)
        restored.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            backup.decrypt(self.archive, self.target, self.identity)
        self.assertEqual(restored.read_bytes(), b"keep")

    def test_independent_selection_needs_no_originals_and_rejects_a_different_generation(self):
        name, source, digest, size = self.selection[0]
        source.unlink()
        for other in [[("other.bin", source, digest, size)], [(name, source, "0" * 64, size)]]:
            with self.assertRaises(ValueError):
                backup.decrypt(self.archive, self.target, self.identity, other)
            self.assertFalse(self.target.exists())
        result = backup.decrypt(self.archive, self.target, self.identity, self.selection)
        self.assertEqual(result, (1, size))

    def test_no_partial_restore_on_wrong_identity_or_damaged_final_chunk(self):
        ciphertext = self.archive.read_bytes()
        modified = ciphertext[:-1] + bytes([ciphertext[-1] ^ 1])
        candidate = self.root / "candidate.age"
        for change, data, identity in (
            ("wrong identity", ciphertext, backup.age_output(["age-keygen"])),
            ("modified", modified, self.identity),
            ("truncated", ciphertext[:-1], self.identity),
        ):
            with self.subTest(change=change):
                candidate.write_bytes(data)
                before = set(self.root.iterdir())
                with self.assertRaises((ValueError, OSError)):
                    backup.decrypt(candidate, self.target, identity)
                self.assertEqual(set(self.root.iterdir()), before)
