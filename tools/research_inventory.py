"""Compare a restored folder with the published research inventories offline.

Count whole files wherever they occur. Never unpack archives or follow links.
Extra files and repeat copies do not affect coverage. Exit 0 for complete
coverage, 1 for missing files or 2 if the comparison could not finish.

With --selection, combine source directories in order and write a new private
JSON list for research_backup.py only on complete coverage. The list contains
absolute local paths. Keep it outside the checkout in a private directory.
"""

from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


ROOT = Path(__file__).resolve().parents[1]
USAGE = ("Usage: research_inventory.py FOLDER\n"
         "       research_inventory.py --selection NEW.json DIR [DIR ...]")


def _stat(path):
    info = path.lstat()
    # Includes Windows directory junctions on Python 3.11.
    attributes = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Unexpected link")
    return info


def _directory(path):
    for part in (*reversed(path.parents), path):
        if not stat.S_ISDIR(_stat(part).st_mode):
            raise ValueError("Expected a directory")


def expected(root=ROOT, *, names=None):
    """Return {sha256: (byte length, group)}, optionally filling portable names by digest."""
    evidence = Path(root) / "evidence"
    _directory(evidence)
    catalog = {}
    seen_names = set()

    def read(name):
        path = evidence / name
        if not stat.S_ISREG(_stat(path).st_mode):
            raise ValueError("Expected an inventory file")
        with path.open(encoding="utf-8", newline="") as stream:
            if name.endswith(".tsv"):
                return list(csv.DictReader(stream, delimiter="\t"))
            return json.load(stream)

    def add(group, count, rows, prefix, filename, digest_key="sha256", size_key="bytes"):
        if len(rows) != count:
            raise ValueError("Incomplete inventory")
        for row in rows:
            digest, size = row[digest_key], row[size_key]
            if isinstance(size, str) and re.fullmatch("[0-9]+", size):
                size = int(size)
            if type(size) is not int or size <= 0 or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Invalid inventory measurement")
            if digest in catalog:
                raise ValueError("Repeated inventory digest")
            catalog[digest] = size, group
            if names is not None:
                leaf = filename(row)
                if (not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,199}", leaf)
                        or leaf.endswith(".")
                        or re.fullmatch(r"(?i:con|prn|aux|nul|com\d|lpt\d)", leaf.split(".")[0])):
                    raise ValueError("Unsafe archive filename")
                name = f"{prefix}/{leaf}"
                if name.lower() in seen_names:
                    raise ValueError("Duplicate archive name")
                seen_names.add(name.lower())
                names[digest] = name

    add("Android hum", 38, read("android-archives.json")["archives"], "android", lambda r: r["file"])
    add("Earlier Android", 32, read("legacy-android-games.tsv"), "legacy",
        lambda r: f"{r['package']}-{r['code']}.{r['format']}")
    add("iPhone", 71, read("ios-release-history.tsv"), "ios",
        lambda r: f"{r['external_version_id']}.ipa", "ipa_sha256", "size_bytes")
    add("Firmware", 2, read("firmware-packages.json")["files"], "firmware", lambda r: r["file"])
    add("Firmware", 1, [read("firmware-kltb003.json")["package"]], "firmware", lambda r: r["file"])
    games = read("game-asset-evidence.json")
    for platform in ("ANDROID", "IOS"):
        add("Unity bundles", 6, games["downloads"]["platforms"][platform]["bundles"],
            f"unity/{platform}", lambda r: r["url"].rsplit("/", 1)[-1])
    # The historical Linux ZIP was reproduced in memory only.
    add("Preservation ZIPs", 3, [
        games["bundle_preservation_copy"],
        games["legacy_preservation_copy"],
        games["linux_bundle_verification"]["clean_copy"],
    ], "games", lambda r: r["name"])
    return catalog


def _scan(folders, catalog):
    pending = [Path(folder) for folder in reversed(folders)]
    for root in pending:
        _directory(root)
    sizes = {size for size, _ in catalog.values()}
    matched = Counter()
    sources = {}
    extra = duplicate = 0
    while pending:
        for path in pending.pop().iterdir():
            info = _stat(path)
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
                continue
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Unexpected file type")
            if info.st_size not in sizes:
                extra += 1
                continue
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest not in catalog or catalog[digest][0] != info.st_size:
                extra += 1
            elif digest in sources:
                duplicate += 1
            else:
                sources[digest] = path
                matched[catalog[digest][1]] += 1
    return matched, extra, duplicate, sources


def compare(folder, catalog):
    """Return unique matches by group and counts of extras and repeated matches."""
    return _scan([folder], catalog)[:3]


def _destination(path):
    _directory(path.parent)
    if any(parent.samefile(ROOT) for parent in path.parents) or os.path.lexists(path):
        raise ValueError("Choose a new destination outside the checkout")


def _select(path, folders):
    _destination(path)
    names = {}
    catalog = expected(names=names)
    matched, extra, duplicate, sources = _scan(folders, catalog)
    if len(sources) == len(catalog):
        rows = [dict(name=names[digest], source=str(sources[digest].absolute()),
                     sha256=digest, bytes=size) for digest, (size, _) in catalog.items()]
        data = json.dumps(rows, indent=2) + "\n"
        # Check again after hashing. Exclusive creation also protects a racing destination.
        _destination(path)
        with open(path, "x", encoding="utf-8",
                  opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            stream.write(data)
    return catalog, matched, extra, duplicate


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__, USAGE, sep="\n")
        return 0
    selecting = argv[:1] == ["--selection"]
    if (len(argv) < 3 if selecting else len(argv) != 1) or not all(argv):
        print(USAGE, file=sys.stderr)
        return 2
    if sys.version_info < (3, 11):
        print("Use Python 3.11 or later.", file=sys.stderr)
        return 2
    try:
        if selecting:
            catalog, matched, extra, duplicate = _select(Path(argv[1]).absolute(), argv[2:])
        else:
            catalog = expected()
            matched, extra, duplicate = compare(argv[0], catalog)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error, RecursionError):
        print("Cannot verify the inventory or folder. Use readable regular files and no links.",
              file=sys.stderr)
        if selecting:
            print("Selection requires a new file outside the checkout.", file=sys.stderr)
        return 2
    for group, count in Counter(group for _, group in catalog.values()).items():
        print(f"{group} {matched[group]}/{count}")
    missing = len(catalog) - matched.total()
    print(f"Missing {missing}  Extra {extra}  Duplicate {duplicate}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
