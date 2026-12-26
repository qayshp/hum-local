import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from hum_local import consolidation_bundle as bundle
from hum_local.shared_manifest import decode_manifest, encode_manifest, object_ref


class BundleTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "export.zip"
        self.state = {"measurements": [0, None], "source": "Démo"}
        self.objects = {object_ref(data)["sha256"]: data for data in (b"first", b"second")}

    def test_portable_stable_bytes_and_exact_inventory(self):
        bundle.write_bundle(self.path, self.state, self.objects)
        other = self.root / "renamed.zip"
        bundle.write_bundle(other, dict(reversed(self.state.items())),
                            dict(reversed(self.objects.items())))
        self.assertEqual(self.path.read_bytes(), other.read_bytes())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode) & 0o077, 0)
        with ZipFile(self.path) as archive:
            keys = sorted(self.objects)
            self.assertEqual(archive.namelist(), ["manifest.json"] + [
                f"objects/sha256/{key[:2]}/{key}" for key in keys])
            self.assertEqual(decode_manifest(archive.read("manifest.json"), "consolidated"),
                             {"state": self.state, "objects": [object_ref(self.objects[key])
                                                               for key in keys]})
        self.assertEqual(bundle.read_bundle(other), (self.state, self.objects))

    def test_no_overwrite_or_partial_files(self):
        bundle.write_bundle(self.path, {}, {})
        original = self.path.read_bytes()
        with self.assertRaises(FileExistsError):
            bundle.write_bundle(self.path, self.state, self.objects)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(bundle.read_bundle(self.path), ({}, {}))
        with patch.object(ZipFile, "writestr", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                bundle.write_bundle(self.root / "failed.zip", self.state, self.objects)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_writer_rejects_invalid_state_and_object_keys(self):
        for state, objects in (([], {}), ({"x": float("nan")}, {}), ({}, {"../x": b"x"}),
                               ({}, {"a" * 64: b"x"}), ({}, {"a" * 64: bytearray()})):
            with self.subTest(state=state, objects=objects), self.assertRaises(ValueError):
                bundle.write_bundle(self.path, state, objects)
        self.assertFalse(self.path.exists())

    def test_limits_apply_to_both_directions_before_loading_contents(self):
        bundle.write_bundle(self.path, self.state, self.objects)
        for setting, limit in (("MAX_OBJECTS", 1), ("MAX_MANIFEST_BYTES", 10),
                               ("MAX_OBJECT_BYTES", 5), ("MAX_TOTAL_BYTES", 10)):
            with self.subTest(setting=setting), patch.object(bundle, setting, limit):
                with self.assertRaises(ValueError):
                    bundle.write_bundle(self.root / "failed.zip", self.state, self.objects)
                with patch.object(ZipFile, "read", side_effect=AssertionError("premature read")):
                    with self.assertRaises(ValueError):
                        bundle.read_bundle(self.path)

    def test_rejects_damaged_zip_and_bad_crc(self):
        bundle.write_bundle(self.path, self.state, self.objects)
        raw = self.path.read_bytes()
        for damage in (b"short", raw[:-1], raw + b"x", raw.replace(b"first", b"FIRST")):
            self.path.write_bytes(damage)
            with self.assertRaises(ValueError):
                bundle.read_bundle(self.path)

    def test_bounds_directory_before_zip_reader_allocates_it(self):
        info = ZipInfo("manifest.json")
        info.comment = b"x" * 512
        with ZipFile(self.path, "w") as archive:
            archive.writestr(info, encode_manifest("consolidated", {"state": {}, "objects": []}))
        with patch.object(bundle, "ZipFile", side_effect=AssertionError("premature parsing")):
            with self.assertRaises(ValueError):
                bundle.read_bundle(self.path)

    def test_rejects_invalid_manifest_schema_and_repeated_references(self):
        ref = object_ref(b"first")
        for doc in ({"state": {}}, {"state": [], "objects": []},
                    {"state": {}, "objects": {}}, {"state": {}, "objects": [], "extra": 0},
                    {"state": {}, "objects": [ref, ref]}, {"state": {}, "objects": [
                        dict(ref, sha256="../x"), object_ref(b"second")]}):
            with self.subTest(doc=doc):
                with ZipFile(self.path, "w") as archive:
                    archive.writestr("manifest.json", encode_manifest("consolidated", doc))
                    if doc.get("objects"):
                        for key, data in self.objects.items():
                            archive.writestr(f"objects/sha256/{key[:2]}/{key}", data)
                with self.assertRaises(ValueError):
                    bundle.read_bundle(self.path)

    def test_rejects_wrong_members_even_with_valid_zip_crcs(self):
        key = object_ref(b"first")["sha256"]
        name = f"objects/sha256/{key[:2]}/{key}"
        doc = {"state": {}, "objects": [object_ref(b"first")]}
        symlink = ZipInfo(name)
        symlink.external_attr = (stat.S_IFLNK | 0o600) << 16
        for entries in ([], [(name, b"FIRST")], [(name, b"shorter?")], [(symlink, b"first")],
                        [("../outside", b"first")], [(name, b"first"), ("extra", b"")]):
            with self.subTest(entries=entries):
                with ZipFile(self.path, "w") as archive:
                    archive.writestr("manifest.json", encode_manifest("consolidated", doc))
                    for member, data in entries:
                        archive.writestr(member, data)
                with self.assertRaises(ValueError):
                    bundle.read_bundle(self.path)

    def test_rejects_duplicate_zip_entries(self):
        bundle.write_bundle(self.path, self.state, self.objects)
        with ZipFile(self.path, "a") as archive, self.assertWarns(UserWarning):
            archive.writestr("manifest.json", archive.read("manifest.json"))
        with self.assertRaises(ValueError):
            bundle.read_bundle(self.path)
