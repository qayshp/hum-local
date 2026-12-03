"""Locate Colgate database candidates and copy a selected Realm from a local iPhone backup."""

import argparse
from contextlib import closing, redirect_stdout
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import sqlite3
from tempfile import NamedTemporaryFile
import sys


DOMAIN = "AppDomain-com.colgate.hum"
GROUP_DOMAIN = "AppDomainGroup-group.com.colgate.hum"
DATABASE_SUFFIXES = {".realm", ".sqlite", ".sqlite3", ".db"}
FILE_ID = re.compile(r"[a-fA-F0-9]{40}")


def has_realm_header(header):
    return len(header) >= 24 and header[16:20] == b"T-DB"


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
        elif has_realm_header(header):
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
    file_counts = {DOMAIN: 0, GROUP_DOMAIN: 0}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
        connection.execute("PRAGMA trusted_schema = OFF")
        for domain, file_id, relative_path in connection.execute(
            "SELECT domain, fileID, relativePath FROM Files "
            "WHERE domain COLLATE BINARY IN (?, ?) AND flags = 1 ORDER BY domain, relativePath",
            (DOMAIN, GROUP_DOMAIN),
        ):
            file_counts[domain] += 1
            if PurePosixPath(relative_path).suffix.lower() not in DATABASE_SUFFIXES:
                continue
            databases.append(dict(domain=domain, app_path=relative_path, **payload_info(backup, file_id)))
    return {"domain": DOMAIN, "app_file_count": file_counts[DOMAIN],
            "app_group_domain": GROUP_DOMAIN, "app_group_file_count": file_counts[GROUP_DOMAIN],
            "database_candidates": databases}


def realm_destination(backup: Path, destination: Path):
    destination = destination.parent.resolve(strict=True) / destination.name
    if destination.is_relative_to(backup):
        raise ValueError("Choose an output path outside the backup folder.")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Choose a new output path. The destination already exists.")
    return destination


def publish_realm(temporary: Path, destination: Path):
    if os.name == "nt":
        temporary.rename(destination)  # Windows refuses to replace an existing destination.
    else:
        os.link(temporary, destination)


def copy_realm(backup: Path, domain: str, app_path: str, destination: Path):
    backup = backup.resolve(strict=True)
    destination = realm_destination(backup, destination)

    matches = [candidate for candidate in inspect_backup(backup)["database_candidates"]
               if (candidate["domain"], candidate["app_path"]) == (domain, app_path)]
    if len(matches) != 1:
        raise ValueError("The specified domain and app path must match exactly one database candidate.")
    return _copy_realm_candidate(backup, matches[0], destination)


def _copy_realm_candidate(backup: Path, candidate: dict, destination: Path):
    if candidate["header_signature"] != "Realm":
        raise ValueError("The selected database has no readable Realm header.")

    source = (backup / candidate["backup_payload"]).resolve(strict=True)
    if not source.is_relative_to(backup):
        raise ValueError("A manifest payload points outside the supplied backup.")
    with source.open("rb") as original:
        header = original.read(24)
        if not has_realm_header(header):
            raise ValueError("The selected database has no readable Realm header.")
        output = NamedTemporaryFile(dir=destination.parent, prefix=".hum-realm-", delete=False)
        temporary = Path(output.name)
        try:
            with output:
                output.write(header)
                shutil.copyfileobj(original, output)
                size = output.tell()
                if size != candidate["bytes"]:
                    raise ValueError("The selected database changed during copying. Use a completed backup.")
                output.flush()
                os.fsync(output.fileno())
            publish_realm(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    return {"domain": candidate["domain"], "app_path": candidate["app_path"],
            "output": str(destination), "bytes": size}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="folder containing Manifest.db and Manifest.plist")
    parser.add_argument("--copy-realm", nargs=2, metavar=("DOMAIN", "APP_PATH"),
                        help="copy exactly one Realm candidate from the inspection")
    parser.add_argument("--out", type=Path, help="new file outside the backup folder")
    parser.add_argument("--encrypted", action="store_true", help="read an encrypted backup with its existing password")
    args = parser.parse_args(argv)
    if (args.copy_realm is None) != (args.out is None):
        parser.error("--copy-realm and --out must be used together")
    try:
        if args.encrypted:
            from .ios_encrypted import (
                copy_encrypted_realm, encrypted_backend, encrypted_root, inspect_encrypted, prompt_password,
            )

            backup = encrypted_root(args.backup)
            encrypted_backend()
            password = prompt_password()
            # The backend may emit a size diagnostic while extracting a file. Keep stdout as JSON.
            with redirect_stdout(sys.stderr):
                if args.copy_realm:
                    result = copy_encrypted_realm(backup, *args.copy_realm, args.out, password)
                else:
                    result = inspect_encrypted(backup, password)
        elif args.copy_realm:
            result = copy_realm(args.backup, *args.copy_realm, args.out)
        else:
            result = inspect_backup(args.backup)
        print(json.dumps(result, indent=2))
    except (OSError, sqlite3.Error, ValueError, TypeError) as error:
        operation = "copy the Realm database" if args.copy_realm else "inspect the backup"
        parser.exit(1, f"Could not {operation}. {error}\n")


if __name__ == "__main__":
    main()
