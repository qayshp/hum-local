from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import verify_game_bundles as verifier


def make_example(root, layout):
    platforms = {}
    for platform in ("ANDROID", "IOS"):
        folder = root / (platform if layout == "mac" else platform.lower())
        folder.mkdir(parents=True)
        bundles = []
        for game in ("one", "two", "three"):
            for role in ("projectassets", "scenes"):
                name = f"{role}_{game}_0-1"
                path = folder / (name if layout == "mac" else f"{game}_{role}")
                payload = f"dummy {platform} {name}".encode()
                path.write_bytes(payload)
                bundles.append({"game": game, "role": role, "url": "https://example.invalid/" + name,
                                "bytes": len(payload), "sha256": sha256(payload).hexdigest()})
        platforms[platform] = {"bundles": bundles}
    return platforms, path


class BundleChecks(TestCase):
    def test_recorded_inventory(self):
        downloads = json.loads(verifier.INVENTORY.read_text(encoding="utf-8"))["downloads"]
        for layout in ("mac", "linux"):
            expected = verifier.expected_bundles(downloads["platforms"], layout)
            records = [item for files in expected.values() for item in files.values()]
            self.assertEqual(len(records), 12)
            self.assertEqual(sum(record["bytes"] for record in records), 149_727_442)
            self.assertEqual(len({record["sha256"] for record in records}), 12)
            for record in records:
                self.assertRegex(record["sha256"], r"^[0-9a-f]{64}$")
            if layout == "mac":
                self.assertIn("scenes_gopirate_2-5", expected["ANDROID"])
            else:
                self.assertIn("gopirate_projectassets", expected["ios"])

    def test_both_layouts_read_only_with_metadata_outside_platforms(self):
        for layout in ("mac", "linux"):
            with self.subTest(layout=layout), TemporaryDirectory() as tmp:
                root = Path(tmp)
                platforms, _ = make_example(root, layout)
                inventory = root / "inventory.json"
                inventory.write_text(json.dumps({"downloads": {"platforms": platforms}}), encoding="utf-8")
                before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
                with patch.object(verifier, "INVENTORY", inventory), redirect_stdout(StringIO()) as output:
                    verifier.main([str(root), layout])
                self.assertEqual(output.getvalue(), "Verified all 12 bundles\n")
                self.assertEqual({p: p.read_bytes() for p in root.rglob("*") if p.is_file()}, before)

    def test_membership_size_and_digest(self):
        for layout, other in (("mac", "linux"), ("linux", "mac")):
            with self.subTest(layout=layout), TemporaryDirectory() as tmp:
                root = Path(tmp)
                platforms, path = make_example(root, layout)
                with self.assertRaises(ValueError):
                    verifier.verify_bundles(root, other, platforms)
                extra = path.parent / "extra"
                extra.touch()
                with self.assertRaisesRegex(ValueError, "names"):
                    verifier.verify_bundles(root, layout, platforms)
                extra.unlink()
                original = path.read_bytes()
                path.write_bytes(original[:-1])
                with self.assertRaisesRegex(ValueError, "size"):
                    verifier.verify_bundles(root, layout, platforms)
                path.write_bytes(original[:-1] + b"!")
                with self.assertRaisesRegex(ValueError, "digest"):
                    verifier.verify_bundles(root, layout, platforms)
                path.unlink()
                with self.assertRaisesRegex(ValueError, "names"):
                    verifier.verify_bundles(root, layout, platforms)
                path.mkdir()
                with self.assertRaisesRegex(ValueError, "type"):
                    verifier.verify_bundles(root, layout, platforms)

    def test_reject_links_at_each_level(self):
        for layout in ("mac", "linux"):
            for level in ("root", "platform", "file"):
                with self.subTest(layout=layout, level=level), TemporaryDirectory() as tmp:
                    root = Path(tmp) / "restored"
                    platforms, path = make_example(root, layout)
                    link = {"root": root, "platform": path.parent, "file": path}[level]
                    target = link.rename(Path(tmp) / "original")
                    try:
                        link.symlink_to(target, target_is_directory=level != "file")
                    except OSError as error:
                        if getattr(error, "winerror", None) != 1314:
                            raise
                        self.skipTest("This Windows account lacks permission to create symbolic links")
                    except NotImplementedError:
                        self.skipTest("Creating symbolic links requires local support and permission")
                    with self.assertRaisesRegex(ValueError, "link"):
                        verifier.verify_bundles(root, layout, platforms)

    def test_reject_duplicate_measurements(self):
        with TemporaryDirectory() as tmp:
            platforms, _ = make_example(Path(tmp), "mac")
            bundles = platforms["ANDROID"]["bundles"]
            bundles.append(bundles[0])
            for layout in ("mac", "linux"):
                with self.assertRaisesRegex(ValueError, "distinct"):
                    verifier.expected_bundles(platforms, layout)

    def test_cli_errors_do_not_report_local_paths(self):
        with TemporaryDirectory() as tmp:
            missing = str(Path(tmp) / "private-folder")
            for args in ([missing, "mac"], [missing, "other"], [missing], ["mac", missing]):
                with self.assertRaises(SystemExit) as failure:
                    verifier.main(args)
                self.assertNotIn(missing, str(failure.exception))
