"""Check a restored Loader 3.0.3 bundle set against the checkout's inventory offline."""

import hashlib
import json
from pathlib import Path
import stat
import sys


INVENTORY = Path(__file__).resolve().parents[1] / "evidence" / "game-asset-evidence.json"
USAGE = "Usage: python tools/verify_game_bundles.py FOLDER {mac,linux}"


def expected_bundles(platforms, layout):
    if layout not in ("mac", "linux") or set(platforms) != {"ANDROID", "IOS"}:
        raise ValueError("Unexpected layout or inventory platforms")
    expected = {}
    for platform, group in platforms.items():
        folder = platform if layout == "mac" else platform.lower()
        bundles = group["bundles"]
        files = {}
        for item in bundles:
            name = (item["url"].rsplit("/", 1)[-1] if layout == "mac"
                    else f"{item['game']}_{item['role']}")
            files[name] = item
        if len(bundles) != 6 or len(files) != 6:
            raise ValueError("Expected six distinct inventory entries per platform")
        expected[folder] = files
    return expected


def local_stat(path):
    info = path.lstat()
    # Also reject Windows junctions, including on Python 3.11.
    attributes = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Unexpected link in the bundle set")
    return info


def verify_bundles(root, layout, platforms):
    expected = expected_bundles(platforms, layout)
    if not stat.S_ISDIR(local_stat(root).st_mode):
        raise ValueError("Expected a restored directory")
    # Compare actual names as strings even on case-insensitive filesystems.
    folders = {path.name: path for path in root.iterdir()}
    for folder, files in expected.items():
        if folder not in folders or not stat.S_ISDIR(local_stat(folders[folder]).st_mode):
            raise ValueError("Missing or invalid platform directory")
        actual = {path.name: path for path in folders[folder].iterdir()}
        if actual.keys() != files.keys():
            raise ValueError("Missing or unexpected bundle names")
        for name, path in actual.items():
            info = local_stat(path)
            size = files[name]["bytes"]
            if not stat.S_ISREG(info.st_mode) or type(size) is not int or size <= 0 or info.st_size != size:
                raise ValueError("Unexpected bundle type or size")
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != files[name]["sha256"]:
                    raise ValueError("Bundle digest mismatch")


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__, USAGE, sep="\n")
        return
    if len(argv) != 2 or not argv[0] or argv[1] not in ("mac", "linux"):
        sys.exit(USAGE)
    if sys.version_info < (3, 11):
        sys.exit("Use Python 3.11 or later.")
    try:
        data = json.loads(INVENTORY.read_text(encoding="utf-8"))
        verify_bundles(Path(argv[0]), argv[1], data["downloads"]["platforms"])
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        sys.exit("Cannot read the local bundles or checkout inventory.")
    except ValueError as error:
        sys.exit(str(error))
    print("Verified all 12 bundles")


if __name__ == "__main__":
    main(sys.argv[1:])
