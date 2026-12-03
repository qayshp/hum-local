"""Recover Colgate brushing rows and profile evidence from one saved iPhone backup."""

import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from .ios_backup import _copy_realm_candidate, inspect_backup, publish_realm, realm_destination


REALM_READER = Path(__file__).resolve().parents[1] / "tools" / "ios-realm" / "read.mjs"
ROWS_FILE = "iphone-brushings.jsonl"
PROFILES_FILE = "iphone-profile-evidence.json"
SHA256 = re.compile(r"[0-9a-f]{64}")
PROBE_STATUSES = {"brushing", "no_brushing_table", "no_brushing_fields"}


def _is_encrypted(backup):
    for name in ("Manifest.plist", "Manifest.db"):
        path = backup / name
        if not path.resolve().is_relative_to(backup) or not path.is_file():
            raise ValueError("Supply the completed backup folder with its original manifest files.")
    with (backup / "Manifest.plist").open("rb") as stream:
        manifest = plistlib.load(stream)
    if not isinstance(manifest, dict) or type(manifest.get("IsEncrypted")) is not bool:
        raise ValueError("Manifest.plist does not declare the backup encryption setting.")
    return manifest["IsEncrypted"]


def _stage_plain_candidates(backup, staging, selection):
    candidates = inspect_backup(backup)["database_candidates"]
    if selection is not None:
        candidates = [entry for entry in candidates if (entry["domain"], entry["app_path"]) == selection]
        if len(candidates) != 1:
            raise ValueError("The specified domain and app path must match exactly one database candidate.")
    staged = []
    for number, entry in enumerate(candidates, start=1):
        candidate = {"domain": entry["domain"], "app_path": entry["app_path"]}
        if entry["header_signature"] is None:
            candidate["status"] = "missing_payload"
        elif entry["header_signature"] != "Realm":
            candidate["status"] = "not_realm"
        else:
            path = staging / f"candidate-{number}.realm"
            try:
                _copy_realm_candidate(backup, entry, path)
                candidate.update(status="staged", path=path)
            except (OSError, ValueError) as error:
                candidate.update(status="unreadable", detail=str(error))
        staged.append(candidate)
    return staged


def _call_reader(reader, source, *options, node="node"):
    try:
        process = subprocess.run([str(node), str(reader), str(source), *options],
                                 capture_output=True, encoding="utf-8", check=False,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError as error:
        raise ValueError("Install Node.js and the pinned Realm dependency, or select Node.js with --node.") from error
    if process.returncode:
        message = process.stderr.strip() or f"Realm reader exited with status {process.returncode}."
        raise RuntimeError(message.replace(str(source), "the staged copy"))
    try:
        result = json.loads(process.stdout)
    except ValueError as error:
        raise RuntimeError("The Realm reader returned no valid JSON diagnostic.") from error
    if not isinstance(result, dict):
        raise RuntimeError("The Realm reader returned an invalid diagnostic.")
    return result


def _probe_candidates(staged, reader, options, node):
    candidates = []
    readable = {}
    for entry in staged:
        report = {key: value for key, value in entry.items() if key != "path"}
        candidates.append(report)
        if entry["status"] != "staged":
            continue
        realm_path = entry["path"]
        try:
            result = _call_reader(reader, realm_path, "--probe", *options, node=node)
            status = result.get("probe_status")
            if status not in PROBE_STATUSES:
                raise RuntimeError("The Realm reader did not report a recognized probe status.")
            report["status"] = status
            if status != "brushing":
                continue
            digest, count = result.get("source_sha256"), result.get("count")
            if not isinstance(digest, str) or not SHA256.fullmatch(digest) or type(count) is not int or count < 0:
                raise RuntimeError("The Realm reader did not provide a valid row count and source hash.")
            report.update(row_count=count, source_sha256=digest)
            if count:
                readable.setdefault(digest, (realm_path, report))
        except RuntimeError as error:
            report.update(status="unreadable", detail=str(error))
    return candidates, readable


def _publish_exports(staged, destination):
    destination.mkdir(mode=0o700)
    published = []
    try:
        for source in staged:
            target = destination / source.name
            publish_realm(source, target)
            published.append(target)
    except BaseException:
        for target in published:
            target.unlink(missing_ok=True)
        destination.rmdir()
        raise
    return published


def recover_backup(backup: Path, output: Path, *, passphrase=None, selection=None,
                   upgrade_copy=False, reader: Path = REALM_READER, node: str | Path = "node"):
    """Publish two private exports when exactly one distinct populated Realm is readable."""
    backup = backup.resolve(strict=True)
    destination = realm_destination(backup, output)
    encrypted = _is_encrypted(backup)
    reader = reader.resolve(strict=True)
    if not reader.is_file():
        raise ValueError("Supply the pinned Realm reader from tools/ios-realm/read.mjs.")
    if encrypted and passphrase is None:
        raise ValueError("An existing encrypted backup password is required.")

    options = ("--upgrade-copy",) if upgrade_copy else ()
    with TemporaryDirectory(dir=destination.parent, prefix=".hum-ios-recovery-") as directory:
        staging = Path(directory)
        if encrypted:
            from .ios_encrypted import stage_encrypted_candidates

            with redirect_stdout(sys.stderr):
                staged = stage_encrypted_candidates(backup, passphrase, staging, selection)
        else:
            staged = _stage_plain_candidates(backup, staging, selection)
        candidates, readable = _probe_candidates(staged, reader, options, node)
        summary = {"encrypted": encrypted, "candidates": candidates}
        if len(readable) != 1:
            summary["state"] = "ambiguous" if readable else "no_recoverable_brushings"
            return summary

        digest, (source, selected) = next(iter(readable.items()))
        rows, profiles = staging / ROWS_FILE, staging / PROFILES_FILE
        brushing_report = _call_reader(reader, source, "--out", str(rows), *options, node=node)
        profile_report = _call_reader(reader, source, "--profile-report", str(profiles), *options, node=node)
        if (brushing_report.get("source_sha256") != digest or profile_report.get("source_sha256") != digest
                or brushing_report.get("written") != selected["row_count"]):
            raise RuntimeError("The export source or row count changed after inspection.")
        if not rows.is_file() or not profiles.is_file():
            raise RuntimeError("The Realm reader did not create both recovery files.")
        published_rows, published_profiles = _publish_exports((rows, profiles), destination)
        summary.update(state="recovered", selected=selected,
                       brushings=str(published_rows), profile_evidence=str(published_profiles))
        return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="one completed local iPhone backup folder")
    parser.add_argument("output", type=Path, help="new private output folder outside the backup")
    parser.add_argument("--realm", nargs=2, metavar=("DOMAIN", "APP_PATH"),
                        help="select one candidate exactly when more than one contains brushings")
    parser.add_argument("--upgrade-copy", action="store_true", help="allow Realm to upgrade disposable copies")
    parser.add_argument("--reader", type=Path, default=REALM_READER, help="path to the local pinned Realm reader")
    parser.add_argument("--node", type=Path, help="use a specific Node.js executable (use x64 Node.js on Windows)")
    args = parser.parse_args(argv)
    try:
        backup = args.backup.resolve(strict=True)
        destination = realm_destination(backup, args.output)
        node = args.node.resolve(strict=True) if args.node is not None else "node"
        if isinstance(node, Path) and not node.is_file():
            raise ValueError("Select the Node.js executable file.")
        password = None
        if _is_encrypted(backup):
            from .ios_encrypted import encrypted_backend, prompt_password

            encrypted_backend()
            password = prompt_password()
        selection = tuple(args.realm) if args.realm else None
        result = recover_backup(backup, destination, passphrase=password, selection=selection,
                                upgrade_copy=args.upgrade_copy, reader=args.reader, node=node)
    except (OSError, RuntimeError, sqlite3.Error, TypeError, ValueError) as error:
        parser.exit(1, f"Could not recover iPhone history. {error}\n")
    print(json.dumps(result, indent=2))
    return int(result["state"] != "recovered")


if __name__ == "__main__":
    raise SystemExit(main())
