"""Recover brushing records from a saved Colgate Apple Watch Core Data SQLite store."""

import argparse
import base64
from collections.abc import Iterator
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import plistlib
import shutil
import sqlite3
import tempfile
from uuid import UUID


WATCH_SOURCE = "Apple Watch Core Data"
BRUSHING_MODEL_VERSIONS = {
    bytes.fromhex("a60b28a51343f4a8b38036af9c4e641504822f02d2df2409ccefd8a06ae3bbf1"): 1,
    bytes.fromhex("c4e48221994b65b33210f115b67415197234a987692404e049c4c8ffb3963c32"): 2,
    bytes.fromhex("9f0ee7f511d6d0e55172d4830707ed527f883032f1a944bb754b86c81beec749"): 3,
}
REFERENCE_DATE = datetime(2001, 1, 1, tzinfo=timezone.utc)


def _check_table(connection, name, required):
    table = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    if table is None or not table[0].upper().startswith("CREATE TABLE"):
        raise ValueError(f"Expected an ordinary Core Data table {name}.")
    columns = {row[0] for row in connection.execute("SELECT name FROM pragma_table_info(?)", (name,))}
    missing = sorted(required - columns)
    if missing:
        raise ValueError(f"{name} is missing required columns: {', '.join(missing)}.")


def _model_version(connection):
    _check_table(connection, "Z_METADATA", {"Z_PLIST"})
    rows = connection.execute("SELECT Z_PLIST FROM Z_METADATA LIMIT 2").fetchall()
    if len(rows) != 1 or not isinstance(rows[0][0], bytes):
        raise ValueError("Expected one binary Core Data metadata record.")
    try:
        metadata = plistlib.loads(rows[0][0], fmt=plistlib.FMT_BINARY)
        digest = metadata["NSStoreModelVersionHashes"]["KLCDBrushing"]
    except (plistlib.InvalidFileException, ValueError, TypeError, KeyError) as error:
        raise ValueError("Could not read the KLCDBrushing version hash from Core Data metadata.") from error
    if not isinstance(digest, bytes) or digest not in BRUSHING_MODEL_VERSIONS:
        raise ValueError("Unrecognized KLCDBrushing model version hash.")
    return BRUSHING_MODEL_VERSIONS[digest]


def _date_time(value):
    if value is None:
        return None
    if type(value) not in (int, float):
        raise ValueError("Expected a numeric Core Data date.")
    return (REFERENCE_DATE + timedelta(seconds=value)).isoformat()


def _integer(value):
    if value is not None and type(value) is not int:
        raise ValueError("Expected an integer Core Data attribute.")
    return value


def _brushing(row, version):
    assigned = None
    if row["ZASSIGNEDDATE"] is not None:
        if row["assigned_pk"] is None:
            raise ValueError("Missing linked KLCDAssignableDate.")
        assigned = date(row["ZYEAR"], row["ZMONTH"], row["ZDAY"]).isoformat()
    data = row["ZJSONDATA"]
    if data is not None and not isinstance(data, bytes):
        raise ValueError("Expected ZJSONDATA to be a BLOB.")
    identifier = row["ZHEALTHKITUUID"]
    if identifier is not None and (not isinstance(identifier, bytes) or len(identifier) != 16):
        raise ValueError("Expected ZHEALTHKITUUID to be a 16-byte BLOB.")
    if type(row["Z_PK"]) is not int:
        raise ValueError("Missing integer primary key.")
    return {
        "source": WATCH_SOURCE,
        "model_version": version,
        "row_id": row["Z_PK"],
        "date": _date_time(row["ZDATE"]) if version < 3 else None,
        "created_by_user_at": _date_time(row["ZCREATEDBYUSERAT"]) if version == 3 else None,
        "end_date": _date_time(row["ZENDDATE"]) if version == 3 else None,
        "assigned_date": assigned,
        "profile_local_id": _integer(row["ZPROFILE"]),
        "profile_remote_id": _integer(row["ZPROFILEREMOTEOBJECTID"]),
        "account_remote_id": _integer(row["ZACCOUNTREMOTEOBJECTID"]),
        "healthkit_uuid": str(UUID(bytes=identifier)) if identifier is not None else None,
        "reported_duration": _integer(row["ZDURATION"]),
        "reported_goal_duration": _integer(row["ZGOALDURATION"]),
        "reported_timezone_offset": _integer(row["ZTIMEZONEOFFSET"]),
        "saved_payload_bytes": len(data) if data is not None else None,
        "json_data": {"encoding": "base64", "data": base64.b64encode(data).decode("ascii")}
                     if data is not None else None,
    }


def read_brushings(database: Path) -> Iterator[dict]:
    """Yield Watch brushings in local key order, reading only a disposable snapshot."""
    with tempfile.TemporaryDirectory(prefix="hum-watch-") as directory:
        snapshot = Path(directory) / "watch.db"
        shutil.copyfile(database, snapshot)
        for suffix in ("-wal", "-journal"):
            sidecar = database.with_name(database.name + suffix)
            if sidecar.is_file():
                shutil.copyfile(sidecar, snapshot.with_name(snapshot.name + suffix))
        with closing(sqlite3.connect(snapshot)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA trusted_schema = OFF")
            # SQLite may first have to roll back a hot journal on the working copy.
            version = _model_version(connection)
            connection.execute("PRAGMA query_only = ON")
            dates = ["ZDATE"] if version < 3 else ["ZCREATEDBYUSERAT", "ZENDDATE"]
            columns = ["Z_PK", "ZASSIGNEDDATE", "ZPROFILE", "ZPROFILEREMOTEOBJECTID",
                       "ZACCOUNTREMOTEOBJECTID", "ZHEALTHKITUUID", "ZDURATION", "ZGOALDURATION",
                       "ZTIMEZONEOFFSET", "ZJSONDATA", *dates]
            _check_table(connection, "ZKLCDBRUSHING", set(columns))
            _check_table(connection, "ZKLCDASSIGNABLEDATE", {"Z_PK", "ZYEAR", "ZMONTH", "ZDAY"})
            projection = ", ".join("b." + column for column in columns)
            rows = connection.execute(
                f"SELECT {projection}, d.Z_PK AS assigned_pk, d.ZYEAR, d.ZMONTH, d.ZDAY "
                "FROM ZKLCDBRUSHING AS b LEFT JOIN ZKLCDASSIGNABLEDATE AS d "
                "ON d.Z_PK = b.ZASSIGNEDDATE ORDER BY b.Z_PK"
            )
            for row in rows:
                try:
                    yield _brushing(row, version)
                except (ValueError, TypeError, OverflowError) as error:
                    raise ValueError(f"Invalid data in Watch brushing {row['Z_PK']}: {error}") from error


def extract_brushings(database: Path, output: Path) -> int:
    """Save original binary values in a new UTF-8 JSON Lines file."""
    if output.resolve() in {
        database.with_name(database.name + suffix).resolve() for suffix in ("", "-wal", "-shm", "-journal")
    }:
        raise ValueError("Choose an output separate from the database and its sidecars.")
    stream = output.open("x", encoding="utf-8", newline="\n")
    try:
        count = 0
        with stream, closing(read_brushings(database)) as rows:
            for row in rows:
                stream.write(json.dumps(row, allow_nan=False) + "\n")
                count += 1
        return count
    except BaseException:
        output.unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="a consistent copy of the Watch Core Data store")
    parser.add_argument("output", type=Path, help="new UTF-8 JSON Lines file")
    args = parser.parse_args()
    try:
        count = extract_brushings(args.database, args.output)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"Could not read Watch brushing history: {error}\n")
    print(f"Saved {count} Watch brushing row(s) to {args.output}.")


if __name__ == "__main__":
    main()
