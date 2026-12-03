"""Locate database candidates in an owner's unencrypted iPhone backup."""

import argparse
from contextlib import closing
import json
from pathlib import Path, PurePosixPath
import plistlib
import re
import sqlite3


DOMAIN = "AppDomain-com.colgate.hum"
DATABASE_SUFFIXES = {".realm", ".sqlite", ".sqlite3", ".db"}
FILE_ID = re.compile(r"[a-fA-F0-9]{40}")


def payload_info(backup, file_id):
    if not FILE_ID.fullmatch(file_id):
        raise ValueError("Invalid Colgate file identifier in Manifest.db.")
    candidates = (backup / file_id[:2] / file_id, backup / file_id)
    for candidate in candidates:
        if not candidate.resolve().is_relative_to(backup):
            raise ValueError("A manifest payload points outside the supplied backup.")
        if not candidate.is_file():
            continue
        with candidate.open("rb") as stream:
            header = stream.read(24)
        if header.startswith(b"SQLite format 3\x00"):
            signature = "SQLite"
        elif len(header) == 24 and header[16:20] == b"T-DB":
            signature = "Realm"
        else:
            signature = "unidentified"
        return dict(backup_payload=candidate.relative_to(backup).as_posix(),
                    bytes=candidate.stat().st_size, header_signature=signature)
    return dict(backup_payload=None, bytes=None, header_signature=None)


def inspect_backup(backup: Path):
    backup = backup.resolve(strict=True)
    with (backup / "Manifest.plist").open("rb") as stream:
        manifest = plistlib.load(stream)
    if not isinstance(manifest, dict) or manifest.get("IsEncrypted") is not False:
        raise ValueError("Supply an unencrypted backup with its original Manifest.plist.")
    wal = backup / "Manifest.db-wal"
    if wal.is_file() and wal.stat().st_size:
        raise ValueError("The manifest has a nonempty WAL. Use an archived, completed backup.")

    path = backup / "Manifest.db"
    with path.open("rb") as stream:
        if stream.read(16) != b"SQLite format 3\x00":
            raise ValueError("Manifest.db has no readable SQLite header.")
    databases = []
    file_count = 0
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
        connection.execute("PRAGMA trusted_schema = OFF")
        for file_id, relative_path in connection.execute(
            "SELECT fileID, relativePath FROM Files WHERE domain = ? AND flags = 1 ORDER BY relativePath",
            (DOMAIN,),
        ):
            file_count += 1
            if PurePosixPath(relative_path).suffix.lower() not in DATABASE_SUFFIXES:
                continue
            databases.append(dict(app_path=relative_path, **payload_info(backup, file_id)))
    return {"domain": DOMAIN, "app_file_count": file_count, "database_candidates": databases}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="folder containing Manifest.db and Manifest.plist")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(inspect_backup(args.backup), indent=2))
    except (OSError, sqlite3.Error, ValueError, TypeError) as error:
        parser.exit(1, f"Could not inspect the backup. {error}\n")


if __name__ == "__main__":
    main()
