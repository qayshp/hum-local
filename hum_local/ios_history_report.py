"""Prepare a recovered Colgate Realm export for viewing in Hum Coach."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from sys import float_info
from tempfile import NamedTemporaryFile
from unicodedata import category

from .ios_backup import publish_realm
from .timeline import FIELDS, IOS_FIELDS, _ios_rows, _roster


REPORT_FORMAT = "hum-local-colgate-recovered-history"
MAX_REPORT_BYTES = 32 * 1024 * 1024
MAX_RECORDS = 25_000
MAX_REALM_ROW = (1 << 63) - 1
REPORT_FOOTER = b"]}\n"
SCALAR_FIELDS = ("created_by_user_at", "assigned_date", "end_date", "reported_timestamp",
                 "reported_duration", "reported_checkup_average")


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def _hashed_lines(stream, digest):
    for index, line in enumerate(stream, 1):
        digest.update(line)
        try:
            yield line.decode("utf-8-sig" if index == 1 else "utf-8")
        except UnicodeDecodeError as error:
            raise ValueError(f"Source line {index} is not valid UTF-8.") from error


def _record(row, times):
    recovered = dict(zip(("person", "source_line", *IOS_FIELDS), row[len(FIELDS):], strict=True))
    record = {
        "realm_row": recovered["ios_realm_row"],
        "source_line": recovered["source_line"],
        "coverage_status": recovered["ios_coverage_status"],
        "surfaces": [
            {"zone": measurement.zone, "effective_ms": measurement.effective_ms,
             "expected_ms": measurement.expected_ms, "pass_count": measurement.passes}
            for measurement in times or () if measurement.effective_ms is not None
        ],
    }
    if recovered["person"] is not None:
        record["person"] = recovered["person"]
    profile = recovered["ios_profile_object_id"]
    if profile is not None:
        kind = recovered["ios_profile_object_id_type"] or ("integer" if type(profile) is int else "string")
        record["profile"] = {"type": kind, "value": str(profile)}
    if recovered["ios_duration_ms"] is not None:
        record["duration_ms"] = recovered["ios_duration_ms"]
    if recovered["ios_activity_code"] is not None:
        record["activity_code"] = recovered["ios_activity_code"]
    for name in SCALAR_FIELDS:
        value = recovered[f"ios_{name}"]
        if value is not None:
            record[name] = str(value)
    return record


def _write_report(output, source, people):
    prefix = _json({"format": REPORT_FORMAT, "version": 1, "source_file": source.name})[:-1]
    prefix += b',"source_sha256":"'
    output.write(prefix + b"0" * 64 + b'","records":[')
    digest = hashlib.sha256()
    seen = set()
    with source.open("rb") as binary:
        for row, times in _ios_rows(source, people, True, stream=_hashed_lines(binary, digest)):
            record = _record(row, times)
            ordinal = record["realm_row"]
            if ordinal > MAX_REALM_ROW:
                raise ValueError(f"Realm row number on source line {record['source_line']} exceeds the report range.")
            if ordinal in seen:
                raise ValueError(f"Duplicate Realm row {ordinal} on source line {record['source_line']}.")
            if len(seen) == MAX_RECORDS:
                raise ValueError(f"A report can contain at most {MAX_RECORDS:,} recovered records.")
            if (record.get("duration_ms", 0) > float_info.max or
                    any(surface["effective_ms"] > float_info.max or surface["expected_ms"] > float_info.max
                        for surface in record["surfaces"])):
                raise ValueError(f"Millisecond values in Realm row {ordinal} exceed the report range.")
            serialized = (b"," if seen else b"") + _json(record)
            if output.tell() + len(serialized) + len(REPORT_FOOTER) > MAX_REPORT_BYTES:
                raise ValueError("The recovered history report would exceed 32 MiB.")
            output.write(serialized)
            seen.add(ordinal)
    if not seen:
        raise ValueError("The source contains no recovered brushing rows.")
    output.write(REPORT_FOOTER)
    output.seek(len(prefix))
    output.write(digest.hexdigest().encode("ascii"))
    return len(seen)


def write_history_report(source: Path, destination: Path, *, roster: Path | None = None) -> int:
    """Write a new report without replacing files and return its recovered session count."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Choose a new output path. The destination already exists.")
    name = source.name
    if (not name.strip() or name in {".", ".."} or any(char in "/\\" or category(char) in {"Cc", "Cf"} for char in name)):
        raise ValueError("The report needs a source filename without control characters or path separators.")
    people = _roster(roster)[2] if roster is not None else {}
    temporary = NamedTemporaryFile(dir=destination.parent, prefix=".hum-colgate-history-", delete=False)
    staged = Path(temporary.name)
    try:
        with temporary as output:
            count = _write_report(output, source, people)
            output.flush()
            os.fsync(output.fileno())
        publish_realm(staged, destination)
    finally:
        staged.unlink(missing_ok=True)
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="recovered Colgate KLBrushing JSON Lines file")
    parser.add_argument("output", type=Path, help="new private report for Hum Coach")
    parser.add_argument("--roster", type=Path, help="apply only the reviewed mappings for this source export")
    args = parser.parse_args(argv)
    try:
        count = write_history_report(args.source, args.output, roster=args.roster)
    except (OSError, ValueError, OverflowError, RecursionError) as error:
        parser.exit(1, f"Could not prepare recovered Colgate history. {error}\n")
    print(f"Saved {count:,} recovered brushing record(s) to {args.output}.")


if __name__ == "__main__":
    main()
