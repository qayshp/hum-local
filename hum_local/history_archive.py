"""Preserve Classic recordings, attach offline model scores, and inspect a disposable erase trial."""

import argparse
import asyncio
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from bleak.exc import BleakError

from . import transport
from .history import file_count, file_session, selected_classic_file
from .history_probe import save_frame
from .stored_file import StoredFileError, decode_stored_file
from .surfaces import default_checkup


APPLICATION_ID = int.from_bytes(b"HUML", "big")
RECEIPT_FIELDS = "id, saved_utc, sha256, length(frame) AS bytes, pending_before, pending_after, state"
ARCHIVE_SCORE_SOURCE = "Colgate Connect 2.27.0 HE1 offline replay"
MAX_SCORE_REPORT_BYTES = 1024 * 1024


def check_schema(connection):
    if (connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID
            or connection.execute("PRAGMA user_version").fetchone()[0] != 1):
        raise ValueError("The supplied file is not a version-1 Hum archive.")


@contextmanager
def open_for_capture(path, identifier):
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA synchronous = FULL")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            tables = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            if app_id == 0 and not tables:
                connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                connection.execute("PRAGMA user_version = 1")
                connection.execute("CREATE TABLE handle (id TEXT NOT NULL)")
                connection.execute("INSERT INTO handle VALUES (?)", (identifier.casefold(),))
                connection.execute(
                    "CREATE TABLE recording (id INTEGER PRIMARY KEY, saved_utc TEXT NOT NULL, "
                    "sha256 TEXT NOT NULL, frame BLOB NOT NULL, pending_before INTEGER NOT NULL, "
                    "pending_after INTEGER, state TEXT NOT NULL)"
                )
            check_schema(connection)
            bound = connection.execute("SELECT id FROM handle").fetchone()[0]
            if bound != identifier.casefold():
                raise ValueError("This archive belongs to another brush.")
        yield connection


def record_frame(connection, frame, count):
    digest = sha256(frame).hexdigest()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connection:
        inserted = connection.execute(
            "INSERT INTO recording (saved_utc, sha256, frame, pending_before, state) VALUES (?, ?, ?, ?, 'saved')",
            (stamp, digest, frame, count),
        )
    return inserted.lastrowid, digest


def ensure_erase_available(connection):
    row = connection.execute(
        "SELECT id FROM recording WHERE state IN ('erase_requested', 'ack_received') ORDER BY id LIMIT 1"
    ).fetchone()
    if row:
        raise ValueError(f"Receipt {row['id']} has an unresolved erase. Inspect it before another trial.")


def prepare_erase(connection, number, frame):
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        ensure_erase_available(connection)
        persisted = connection.execute("SELECT frame FROM recording WHERE id = ?", (number,)).fetchone()
        if persisted is None or persisted[0] != frame:
            raise OSError("Readback of the committed brushing differs from the received bytes.")
        connection.execute("UPDATE recording SET state = 'erase_requested' WHERE id = ?", (number,))


def receipt(connection, number):
    row = connection.execute(f"SELECT {RECEIPT_FIELDS} FROM recording WHERE id = ?", (number,)).fetchone()
    return dict(row)


async def capture(path, identifier, *, erase_test_digest=None, connect=transport.connect):
    """Save the head. An opt-in test can erase exactly one previously saved disposable record."""
    if not identifier.strip():
        raise ValueError("Supply a brush identifier.")
    if erase_test_digest is not None and not re.fullmatch(r"[0-9a-fA-F]{64}", erase_test_digest):
        raise ValueError("Supply the full SHA-256 from a previous one-record capture.")
    with open_for_capture(path, identifier) as connection:
        if erase_test_digest is not None:
            erase_test_digest = erase_test_digest.lower()
            ensure_erase_available(connection)
            prior = connection.execute(
                "SELECT 1 FROM recording WHERE sha256 = ? AND pending_before = 1", (erase_test_digest,)
            ).fetchone()
            if prior is None:
                raise ValueError("First save a queue with one disposable brushing to this archive.")
        number = None
        outcome = None
        try:
            async with connect(identifier) as client, file_session(client) as command:
                count = await file_count(command)
                if erase_test_digest is not None and count != 1:
                    raise ValueError(f"An erase trial requires one pending brushing. The brush reports {count}.")
                if count == 0:
                    return {"state": "empty", "pending_before": 0}
                async with selected_classic_file(client, command) as frame:
                    number, digest = record_frame(connection, frame, count)
                    if erase_test_digest is not None:
                        if digest != erase_test_digest:
                            raise ValueError("The selected brushing differs from the saved trial bytes.")
                        decoded = decode_stored_file(frame)
                        if decoded.family != "Classic" or decoded.header_status:
                            raise ValueError("The disposable record must decode as a successful Classic brushing.")
                        prepare_erase(connection, number, frame)
                        await command(b"\x04")
                        with connection:
                            connection.execute("UPDATE recording SET state = 'ack_received' WHERE id = ?", (number,))
            if erase_test_digest is not None:
                async with connect(identifier) as client, file_session(client) as command:
                    after = await file_count(command)
                with connection:
                    connection.execute(
                        "UPDATE recording SET state = ?, pending_after = ? WHERE id = ?",
                        ("count_zero" if after == 0 else "ack_received", after, number),
                    )
                if after != 0:
                    outcome = "The brush acknowledged the erase but still reports pending brushings."
        except (BleakError, OSError, ValueError, sqlite3.Error) as error:
            if number is None:
                raise
            outcome = str(error) or type(error).__name__
        result = receipt(connection, number)
        if outcome:
            result["error"] = outcome
        return result


async def capture_queue(path, identifier, *, limit=None, connect=transport.connect):
    """Save successive Classic selections without sending the erase request."""
    if not identifier.strip():
        raise ValueError("Supply a brush identifier.")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("The read limit must be a positive integer.")
    result = {"state": "interrupted", "pending_before": None, "pending_after": None,
              "pending_after_reconnect": None, "receipts": [], "unique_files": 0}
    saved = result["receipts"]
    seen = set()
    with open_for_capture(path, identifier) as connection:
        try:
            async with connect(identifier) as client, file_session(client) as command:
                count = result["pending_before"] = await file_count(command)
                if count == 0:
                    result["state"] = "empty"
                    return result
                target = count if limit is None else min(count, limit)
                for _ in range(target):
                    async with selected_classic_file(client, command) as frame:
                        number, digest = record_frame(connection, frame, count)
                        row = receipt(connection, number)
                        saved.append(row)
                        repeated = digest in seen
                        seen.add(digest)
                        result["unique_files"] = len(seen)
                        record = decode_stored_file(frame)
                        if record.family != "Classic" or record.header_status:
                            raise ValueError(f"Saved receipt {number}, then stopped because it does not decode "
                                             "as a successful Classic brushing.")
                        row["timestamp_seconds"] = record.timestamp_seconds
                        if repeated:
                            result["repeated_receipt"] = number
                            break
                result["pending_after"] = await file_count(command)
            async with connect(identifier) as client, file_session(client) as command:
                result["pending_after_reconnect"] = await file_count(command)
        except (BleakError, OSError, ValueError, sqlite3.Error) as error:
            result["state"] = "interrupted"
            result["error"] = str(error) or type(error).__name__
            return result
    if count != result["pending_after"] or count != result["pending_after_reconnect"]:
        result["state"] = "count_changed"
    elif "repeated_receipt" in result:
        result["state"] = "repeated_file"
    elif target < count:
        result["state"] = "read_limit"
    else:
        result["state"] = "distinct_files_match_count"
    return result


@contextmanager
def open_archive(path: Path):
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        check_schema(connection)
        yield connection


def checked_frame(row):
    frame = row["frame"]
    if not isinstance(frame, bytes) or sha256(frame).hexdigest() != row["sha256"]:
        raise ValueError(f"Archive receipt {row['id']} failed the SHA-256 check.")
    return frame


def _archive_alias(connection):
    handles = connection.execute("SELECT id FROM handle LIMIT 2").fetchall()
    if len(handles) != 1 or not isinstance(handles[0][0], str) or not handles[0][0].strip():
        raise ValueError("Expected exactly one handle identity in the archive.")
    return transport.handle_alias(handles[0][0])


def _archive_rows(path, *, scores=False):
    try:
        with open_archive(path) as connection:
            alias = _archive_alias(connection)
            has_scores = scores and connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'model_score'"
            ).fetchone()
            query = "SELECT id, sha256, frame, NULL AS report FROM recording ORDER BY id"
            if has_scores:
                query = (
                    "SELECT recording.id, recording.sha256, recording.frame, model_score.report "
                    "FROM recording LEFT JOIN model_score USING (sha256) ORDER BY recording.id"
                )
            for row in connection.execute(query):
                frame = checked_frame(row)
                report = None
                if row["report"] is not None:
                    try:
                        report = json.loads(row["report"])
                        validate_model_score(report, frame, row["sha256"])
                    except (TypeError, ValueError) as error:
                        raise ValueError(f"Archive receipt {row['id']} has an invalid model score. {error}") from error
                yield alias, row["id"], bytes.fromhex(row["sha256"]), frame, report
    except (sqlite3.Error, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error


def archived_frames(path: Path):
    """Yield alias, receipt ID, verified digest, and original file bytes."""
    for alias, number, digest, frame, _ in _archive_rows(path):
        yield alias, number, digest, frame


def archived_scored_frames(path: Path):
    """Yield each original recording with its verified model report when available."""
    yield from _archive_rows(path, scores=True)


def _receipt_frame(connection, number):
    row = connection.execute("SELECT id, sha256, frame FROM recording WHERE id = ?", (number,)).fetchone()
    if row is None:
        raise ValueError(f"No archive receipt with ID {number}.")
    return checked_frame(row)


def read_recorded_frame(path: Path, number: int) -> bytes:
    """Read one original receipt after checking its stored SHA-256."""
    with open_archive(path) as connection:
        return _receipt_frame(connection, number)


def validate_model_score(report, frame, digest):
    """Check an HE1 replay report against a previously verified Classic frame and its digest."""
    if not isinstance(report, dict) or report.get("brush_model") != "HE1":
        raise ValueError("Expected an offline HE1 replay report.")
    if report.get("frame_sha256") != digest:
        raise ValueError("The replay SHA-256 differs from the selected archive receipt.")
    decoded = decode_stored_file(frame)
    if decoded.family != "Classic" or decoded.header_status or not decoded.samples:
        raise ValueError("Scoring requires a successful Classic v2 recording with motion samples.")
    for field, expected in (("timestamp_seconds", decoded.timestamp_seconds), ("motor_on_ms", decoded.active_time_ms)):
        if type(report.get(field)) is not int or report[field] != expected:
            raise ValueError(f"The replay {field} differs from the original recording.")
    duration = report.get("duration_ms")
    if type(duration) is not int or duration < 0:
        raise ValueError("The replay duration_ms must be a nonnegative integer.")
    coverage = report.get("coverage_percent")
    if type(coverage) is not int or not 0 <= coverage <= 100:
        raise ValueError("The replay coverage_percent must be an integer from 0 to 100.")
    if not isinstance(report.get("processed_data"), dict):
        raise ValueError("The replay must contain a processed_data object for all 16 surfaces.")
    if coverage != default_checkup({"processed_data": report["processed_data"]})["coverage_percent"]:
        raise ValueError("The replay coverage_percent disagrees with the saved surface passes.")
    return coverage


def save_model_score(path: Path, number: int, report: dict) -> dict:
    """Attach a verified replay report to exact frame bytes in an existing archive."""
    uri = path.resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA synchronous = FULL")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            check_schema(connection)
            _archive_alias(connection)
            frame = _receipt_frame(connection, number)
            digest = sha256(frame).hexdigest()
            coverage = validate_model_score(report, frame, digest)
            try:
                document = json.dumps(report, allow_nan=False, sort_keys=True, separators=(",", ":"))
            except (TypeError, ValueError) as error:
                raise ValueError("The model score is not a valid JSON report.") from error
            if len(document) > MAX_SCORE_REPORT_BYTES:
                raise ValueError("The model score exceeds the 1 MiB report limit.")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS model_score (sha256 TEXT PRIMARY KEY NOT NULL, report TEXT NOT NULL)"
            )
            prior = connection.execute("SELECT report FROM model_score WHERE sha256 = ?", (digest,)).fetchone()
            if prior is None:
                connection.execute("INSERT INTO model_score VALUES (?, ?)", (digest, document))
                state = "saved"
            elif prior[0] == document:
                state = "already_saved"
            else:
                raise ValueError("This recording already has a different model score. The saved report was retained.")
    return {"receipt_id": number, "coverage_percent": coverage, "state": state}


def export_record(path: Path, number: int, output: Path) -> dict:
    """Recover the exact bytes of one receipt after checking its stored SHA-256."""
    return save_frame(output, read_recorded_frame(path, number), retryable=True)


def read_archive(path: Path, output=None):
    with open_archive(path) as connection:
        rows = [dict(row) for row in
                connection.execute(f"SELECT {RECEIPT_FIELDS} FROM recording ORDER BY id")]
        if output is not None:
            output.mkdir(mode=0o700, exist_ok=False)
            for row in rows:
                frame = _receipt_frame(connection, row["id"])
                suffix = ".brush"
                try:
                    decode_stored_file(frame)
                except StoredFileError as error:
                    suffix = ".bin"
                    row["decode_error"] = str(error)
                filename = f"record-{row['id']:06d}{suffix}"
                row["exported"] = save_frame(output / filename, frame)["path"]
    return rows


def _load_score_report(path: Path) -> dict:
    with path.open("rb") as source:
        content = source.read(MAX_SCORE_REPORT_BYTES + 1)
    if len(content) > MAX_SCORE_REPORT_BYTES:
        raise ValueError("The model score exceeds the 1 MiB report limit.")
    return json.loads(content)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    grab = sub.add_parser("capture", help="save and verify the first queued Classic file")
    grab.add_argument("identifier")
    grab.add_argument("archive", type=Path)
    grab.add_argument("--erase-test", metavar="SAVED_SHA256",
                      help="erase one previously saved disposable brushing after saving a second copy")
    queue = sub.add_parser("capture-queue", help="save successive Classic selections without requesting erasure")
    queue.add_argument("identifier")
    queue.add_argument("archive", type=Path)
    queue.add_argument("--limit", type=int, help="stop after saving this many receipts")
    report = sub.add_parser("inspect", help="show archived receipts, with an optional export")
    report.add_argument("archive", type=Path)
    report.add_argument("--export-to", type=Path, help="create a folder of decoded .brush and unrecognized or malformed .bin records")
    single = sub.add_parser("export", help="save one receipt's original bytes after checking its SHA-256")
    single.add_argument("archive", type=Path)
    single.add_argument("number", type=int, help="receipt ID shown by inspect")
    single.add_argument("output", type=Path, help="new destination file")
    score = sub.add_parser("attach-score", help="save an offline 2.27.0 replay report for a known Hum Electric HE1")
    score.add_argument("archive", type=Path)
    score.add_argument("number", type=int, help="receipt ID whose bytes were scored")
    score.add_argument("report", type=Path, help="JSON report from the offline Android scorer")
    args = parser.parse_args(argv)
    try:
        if args.operation == "capture":
            result = asyncio.run(capture(args.archive, args.identifier, erase_test_digest=args.erase_test))
        elif args.operation == "capture-queue":
            result = asyncio.run(capture_queue(args.archive, args.identifier, limit=args.limit))
        elif args.operation == "export":
            result = export_record(args.archive, args.number, args.output)
        elif args.operation == "attach-score":
            result = save_model_score(args.archive, args.number, _load_score_report(args.report))
        else:
            result = read_archive(args.archive, args.export_to)
    except (BleakError, OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Could not operate on the brushing archive. {error or type(error).__name__}\n")
    print(json.dumps(result, indent=2))
    if args.operation == "capture-queue":
        return int(result["state"] not in ("empty", "read_limit", "distinct_files_match_count"))
    return int(isinstance(result, dict) and "error" in result)


if __name__ == "__main__":
    raise SystemExit(main())
