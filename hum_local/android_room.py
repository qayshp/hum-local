"""Extract brushing sessions from an owner's saved Colgate Connect Android database."""

import argparse
from collections.abc import Generator
from contextlib import closing
from itertools import chain
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile


def _brushing_table(connection: sqlite3.Connection) -> str:
    tables = connection.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'table' "
        "AND name IN ('brushing', 'orphan_brushing')"
    ).fetchall()
    if len(tables) > 1:
        raise ValueError("Both brushing tables are present. Supply one original Room database at a time.")
    if not tables or not tables[0]["sql"].upper().startswith("CREATE TABLE"):
        raise ValueError("No ordinary brushing or orphan_brushing table in the supplied database.")
    name = tables[0]["name"]
    columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({name})")}
    required = {"id", "timestamp", "duration", "processed_data"}
    if name == "orphan_brushing":
        # The earlier Room schema lacks toothbrush_model. Both store the original
        # offset and a nullable assigned_profile_id even when the brush is known.
        required.update({"goal_duration", "timestampZoneOffset", "toothbrush_mac", "toothbrush_serial",
                         "kolibree_id", "is_deleted_locally", "is_synchronized", "assigned_profile_id"})
    elif not columns.intersection({"profile_id", "profileid"}):
        raise ValueError("The brushing table does not match a supported Android Room schema.")
    if not required <= columns or "room_table" in columns:
        raise ValueError(f"The {name} table does not match a supported Android Room schema.")
    return name


def read_brushings(database: Path, row_id: int | None = None) -> Generator[dict, None, None]:
    """Yield rows in local ID order. Mark rows from the separate orphan_brushing table."""
    with tempfile.TemporaryDirectory(prefix="hum-room-") as directory:
        snapshot = Path(directory) / "brush.db"
        shutil.copyfile(database, snapshot)
        # SQLite can rebuild the shared-memory index. Copy the durable sidecars
        # from the same saved snapshot so committed WAL transactions remain visible.
        for suffix in ("-wal", "-journal"):
            sidecar = database.with_name(database.name + suffix)
            if sidecar.is_file():
                shutil.copyfile(sidecar, snapshot.with_name(snapshot.name + suffix))

        with closing(sqlite3.connect(snapshot)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA trusted_schema = OFF")
            connection.execute("PRAGMA query_only = ON")
            table = _brushing_table(connection)
            with closing(connection.cursor()) as cursor:
                if row_id is None:
                    cursor.execute(f"SELECT * FROM {table} ORDER BY id")
                else:
                    cursor.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,))
                found = False
                for row in cursor:
                    found = True
                    record = dict(row)
                    if table == "orphan_brushing":
                        record["room_table"] = table
                    yield record
                if row_id is not None and not found:
                    raise ValueError(f"No brushing with local row ID {row_id} in {table}.")


def extract_brushings(database: Path, output: Path, row_id: int | None = None) -> int:
    """Write all rows as JSON Lines or one selected row as a JSON object."""
    with closing(read_brushings(database, row_id)) as rows:
        first = next(rows, None)
        records = () if first is None else chain((first,), rows)
        stream = output.open("x", encoding="utf-8", newline="\n")
        try:
            count = 0
            with stream:
                for count, row in enumerate(records, start=1):
                    json.dump(row, stream, ensure_ascii=False, allow_nan=False)
                    stream.write("\n")
            return count
        except BaseException:
            output.unlink(missing_ok=True)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="a saved copy of com.kolibree.sdkws.db or kolibree-room-db")
    parser.add_argument("output", type=Path, help="new UTF-8 JSON Lines file, or JSON with --row")
    parser.add_argument("--row", type=int, help="extract just this local brushing ID as one JSON object")
    args = parser.parse_args()
    try:
        count = extract_brushings(args.database, args.output, args.row)
    except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError) as error:
        parser.exit(1, f"Could not extract brushing rows: {error}\n")
    print(f"Saved {count} brushing row(s) to {args.output}.")


if __name__ == "__main__":
    main()
