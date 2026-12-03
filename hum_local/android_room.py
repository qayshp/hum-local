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


def read_brushings(database: Path, row_id: int | None = None) -> Generator[dict, None, None]:
    """Yield original brushing rows by local ID from a private copy of a saved snapshot."""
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
            table = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'brushing'"
            ).fetchone()
            if table is None or not table[0].upper().startswith("CREATE TABLE"):
                raise ValueError("No ordinary brushing table in the supplied database.")
            connection.execute("PRAGMA query_only = ON")
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(brushing)")}
            required = {"id", "timestamp", "duration", "processed_data"}
            if not required <= columns or not {"profile_id", "profileid"} & columns:
                raise ValueError("The brushing table does not match a supported Android Room schema.")

            if row_id is None:
                for row in connection.execute("SELECT * FROM brushing ORDER BY id"):
                    yield dict(row)
            else:
                row = connection.execute("SELECT * FROM brushing WHERE id = ?", (row_id,)).fetchone()
                if row is None:
                    raise ValueError(f"No brushing with local row ID {row_id}.")
                yield dict(row)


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
    parser.add_argument("database", type=Path, help="a consistent copy of com.kolibree.sdkws.db")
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
