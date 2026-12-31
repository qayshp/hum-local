"""Check a private ciphertext receipt and optionally copy only the listed archives."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys

if __package__:
    from .research_backup import plain_file, private_path, validate_records
    from .research_inventory import _directory
else:
    from research_backup import plain_file, private_path, validate_records
    from research_inventory import _directory


def _check_files(root, rows):
    _directory(root)
    for row in rows:
        path = plain_file(root / row["name"])
        with path.open("rb") as stream:
            if (os.fstat(stream.fileno()).st_size != row["bytes"]
                    or stream.readline(64) != b"age-encryption.org/v1\n"):
                raise ValueError("unexpected archive size or format")
            stream.seek(0)
            if hashlib.file_digest(stream, "sha256").hexdigest() != row["sha256"]:
                raise ValueError("archive does not match receipt")


def check(receipt, source, destination=None):
    """Check whole encrypted files. This does not establish decryption or remote availability."""
    receipt, source = private_path(receipt), private_path(source)
    rows = json.loads(plain_file(receipt).read_text(encoding="utf-8"))
    validate_records(rows)
    for row in rows:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,150}\.tar\.age", row["name"]):
            raise ValueError("expected a research archive basename")
    if destination is not None:
        destination = private_path(destination)
        _directory(destination.parent)
        if os.path.lexists(destination):
            raise FileExistsError("new destination required")
    _check_files(source, rows)
    if destination is not None:
        destination.mkdir(mode=0o700)
        # Only publish to a newly created directory. Never sync back or remove an
        # older generation. An interrupted destination must be checked separately.
        for row in rows:
            path = destination / row["name"]
            with plain_file(source / row["name"]).open("rb") as src, path.open("xb") as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
                out.flush()
                os.fsync(out.fileno())
        _check_files(destination, rows)
    return len(rows), sum(row["bytes"] for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True, help="trusted private JSON list")
    parser.add_argument("--source", type=Path, required=True, help="directory of encrypted archives")
    parser.add_argument("--copy", type=Path, help="optional new directory under an existing private parent")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error("use Python 3.11 or later")
    os.umask(0o077)
    try:
        count, size = check(args.receipt, args.source, args.copy)
    except (OSError, ValueError, TypeError, RecursionError, RuntimeError):
        sys.exit("Check failed. Treat any new copy as incomplete. Review the private receipt and paths locally.")
    print(f"Matched {count} ciphertext files and {size} bytes to the receipt.")
    if args.copy:
        print("Copy read back locally. Check remote completion and restore separately.")


if __name__ == "__main__":
    main()
