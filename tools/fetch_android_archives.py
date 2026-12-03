"""Resolve and retrieve the recorded Android archives by exact digest."""

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import urlsplit

from verify_android import INVENTORY, sha256


CATALOG = "https://api.pureapk.com/m/v3/cms/app_version?hl=en-US&package_name=com.colgate.hum"
HEADERS = ("x-cv: 3172501", "x-sv: 29", "x-gp: 1",
           "x-abis: arm64-v8a,armeabi-v7a,armeabi,x86,x86_64")


def varint(data, pos):
    number = 0
    for shift in range(0, 70, 7):
        if pos >= len(data):
            break
        byte = data[pos]
        number |= (byte & 127) << shift
        pos += 1
        if byte < 128:
            return number, pos
    raise ValueError("Invalid catalog integer")


def fields(data):
    """Read only the ordinary protobuf wire types used by the archive catalog."""
    pos = 0
    by_tag = defaultdict(list)
    while pos < len(data):
        tag, pos = varint(data, pos)
        kind = tag & 7
        if kind == 0:
            value, pos = varint(data, pos)
        else:
            if kind == 2:
                size, pos = varint(data, pos)
            elif kind in (1, 5):
                size = 8 if kind == 1 else 4
            else:
                raise ValueError("Unrecognized catalog wire type")
            if pos + size > len(data):
                raise ValueError("Truncated catalog")
            value = data[pos:pos + size]
            pos += size
        by_tag[tag >> 3].append(value)
    return by_tag


def curl(url, *options):
    result = subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                             "--proto", "=https", "--proto-redir", "=https",
                             "--connect-timeout", "20", *options, "--url", url],
                            stdout=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(f"curl failed for {urlsplit(url).hostname} with code {result.returncode}")
    return result.stdout


def catalog_urls():
    headers = [arg for header in HEADERS for arg in ("-H", header)]
    envelope = fields(curl(CATALOG, "--max-time", "45", *headers))
    items = fields(fields(envelope[1][0])[7][0])[2]
    urls = {}
    for item in items:
        record = fields(fields(fields(item)[3][0])[2][0])
        if record[4][0] != b"com.colgate.hum":
            continue
        asset = fields(record[24][0])
        urls[asset[3][0].decode("ascii")] = asset[9][0].decode("utf8")
    return urls


def fetch(record, url, directory):
    dest = directory / record["file"]
    if dest.exists():
        if sha256(dest) != record["sha256"]:
            raise ValueError(f"Existing file has a different SHA-256: {dest}")
        print(f"Verified existing {dest.name}")
        return
    with tempfile.TemporaryDirectory(dir=directory) as scratch:
        temp = Path(scratch) / "archive"
        curl(url, "--retry", "2", "--max-time", "600", "--output", str(temp))
        if temp.stat().st_size != record["bytes"] or sha256(temp) != record["sha256"]:
            raise ValueError(f"Download does not match the recorded archive: {dest.name}")
        try:
            os.link(temp, dest)
        except FileExistsError:
            if sha256(dest) != record["sha256"]:
                raise
    print(f"Verified {dest.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true", help="check current catalog availability")
    action.add_argument("--directory", type=Path, help="directory for verified archives")
    parser.add_argument("--version", help="choose one release including its recorded variants")
    args = parser.parse_args()
    records = json.loads(INVENTORY.read_text(encoding="utf8"))["archives"]
    selected = [r for r in records if args.version is None or r["version"] == args.version]
    if not selected:
        parser.error("Version absent from the recorded inventory")
    if args.directory:
        args.directory.mkdir(parents=True, exist_ok=True)
    failures = []
    missing = []
    for record in selected:
        if args.directory and (args.directory / record["file"]).exists():
            try:
                fetch(record, None, args.directory)
            except (ValueError, OSError) as exc:
                failures.append(f"{record['file']}: {exc}")
        else:
            missing.append(record)
    urls = catalog_urls() if missing else {}
    for record in missing:
        url = urls.get(record["catalog_sha1"])
        try:
            if not url:
                raise ValueError("absent from the current catalog")
            if args.list:
                print(f"{record['file']}  {record['sha256']}")
            else:
                fetch(record, url, args.directory)
        except (ValueError, RuntimeError, OSError) as exc:
            failures.append(f"{record['file']}: {exc}")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    main()
