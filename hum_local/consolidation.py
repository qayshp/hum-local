"""Local SQLite consolidation. Keep source bytes and decisions separate from views."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4

from .consolidation_bundle import MAX_OBJECT_BYTES, checked_manifest, publish_new, read_bundle, write_bundle
from .history_projection import project, source_key
from .shared_manifest import object_ref


_APP = 0x48554D43  # HUMC
_VERSION = 1
_SCHEMA = """
CREATE TABLE objects (digest TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE sources (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, installation TEXT NOT NULL,
    handle TEXT, digest TEXT NOT NULL REFERENCES objects(digest), size INTEGER NOT NULL
);
CREATE TABLE identities (scope TEXT PRIMARY KEY, id TEXT UNIQUE NOT NULL);
CREATE TABLE representatives (scope TEXT PRIMARY KEY, receipt TEXT UNIQUE NOT NULL);
CREATE TABLE decisions (sequence INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, decision TEXT NOT NULL);
CREATE TABLE history (
    category TEXT NOT NULL, id TEXT NOT NULL, details TEXT NOT NULL,
    PRIMARY KEY (category, id)
);
"""


def _json(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _rows(view):
    for category, entries in view.items():
        for key, details in entries.items():
            yield category, key, _json(details)


class HistoryStore:
    """A private store for small collections. Use as a context manager."""

    def __init__(self, path: Path, *, create=False, read_only=False):
        if create and read_only:
            raise ValueError("Cannot create a read-only history store")
        self._read_only = read_only
        path = Path(path).absolute()
        if create:
            require_new_database(path)
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        mode = "ro" if read_only else "rw"
        db = sqlite3.connect(path.as_uri() + f"?mode={mode}", uri=True, isolation_level=None)
        try:
            if read_only:
                db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            if create:
                db.executescript(f"BEGIN; PRAGMA application_id={_APP}; PRAGMA user_version={_VERSION};"
                                 + _SCHEMA + "COMMIT;")
            if (db.execute("PRAGMA application_id").fetchone() != (_APP,)
                    or db.execute("PRAGMA user_version").fetchone() != (_VERSION,)):
                raise ValueError("Expected a Hum Local consolidated history database v1")
        except BaseException:
            db.close()
            raise
        self._db = db

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._db.close()

    @contextmanager
    def _transaction(self, *, write=False):
        if write and self._read_only:
            raise PermissionError("This history store is read-only")
        with self._db:
            self._db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            objects = dict(self._db.execute("SELECT digest, data FROM objects"))
            sources = {}
            for key, kind, installation, handle, digest, size in self._db.execute(
                    "SELECT id, kind, installation, handle, digest, size FROM sources"):
                sources[key] = dict(kind=kind, installation=installation, handle=handle,
                                    object=dict(sha256=digest, size=size))
            registry = dict(self._db.execute("SELECT scope, id FROM identities"))
            decisions = []
            for key, encoded in self._db.execute("SELECT id, decision FROM decisions ORDER BY sequence"):
                row = json.loads(encoded)
                if type(row) is not dict or row.get("id") != key or _json(row) != encoded:
                    raise ValueError("Invalid decision log")
                decisions.append(row)
            representatives = dict(self._db.execute("SELECT scope, receipt FROM representatives"))
            state = dict(sources=sources, identities=registry, decisions=decisions,
                         representatives=representatives)
            view = project(state, objects)
            # Refuse to build on a damaged index. It is never trusted on restore.
            existing = self._db.execute("SELECT category, id, details FROM history ORDER BY category, id")
            if sorted(_rows(view)) != list(existing):
                raise ValueError("Stored history index disagrees with source evidence")
            yield state, objects, view

    def _save(self, state, objects, *, allocate=False):
        view = project(state, objects, extend=allocate)
        checked_manifest(state, objects)
        db = self._db
        # Keep all source evidence, identities and review decisions append-only.
        for digest, data in objects.items():
            db.execute("INSERT INTO objects VALUES (?, ?) ON CONFLICT(digest) DO NOTHING", (digest, data))
        for key, row in state["sources"].items():
            db.execute("INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING",
                       (key, row["kind"], row["installation"], row["handle"],
                        row["object"]["sha256"], row["object"]["size"]))
        db.executemany("INSERT INTO identities VALUES (?, ?) ON CONFLICT(scope) DO NOTHING",
                       state["identities"].items())
        db.executemany("INSERT INTO decisions(id, decision) VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
                       ((row["id"], _json(row)) for row in state["decisions"]))
        db.execute("DELETE FROM representatives")
        db.executemany("INSERT INTO representatives VALUES (?, ?)", state["representatives"].items())
        db.execute("DELETE FROM history")
        db.executemany("INSERT INTO history VALUES (?, ?, ?)", _rows(view))

    def import_bytes(self, raw: bytes, *, kind: str, installation: str, handle=None) -> str:
        """Use a stable installation alias. Paths and filenames are never import IDs."""
        ref = object_ref(raw)
        if ref["size"] > MAX_OBJECT_BYTES:
            raise ValueError("Oversized source")
        source = dict(kind=kind, installation=installation, handle=handle, object=ref)
        key = source_key(source)
        with self._transaction(write=True) as (state, objects, _):
            if key not in state["sources"]:
                objects[ref["sha256"]] = raw
                state["sources"][key] = source
                self._save(state, objects, allocate=True)
        return key

    def import_file(self, path: Path, **options) -> str:
        with Path(path).open("rb") as stream:
            return self.import_bytes(stream.read(MAX_OBJECT_BYTES + 1), **options)

    def snapshot(self) -> dict:
        """Read a consistent, validated projection with all source and reviewer IDs."""
        with self._transaction() as (_, _, view):
            return view

    def source_bytes(self, source_id: str) -> bytes:
        with self._transaction() as (state, objects, _):
            return objects[state["sources"][source_id]["object"]["sha256"]]

    def collection(self) -> tuple[dict, dict[str, bytes]]:
        """Obtain one validated, detached generation without a plaintext ZIP on disk."""
        with self._transaction() as (state, objects, _):
            return state, objects

    @staticmethod
    def revision(snapshot: dict) -> str:
        """Compare a full local view and its ordered review log across opens."""
        # Other mappings can be read from SQLite in a different order.
        digest = sha256()
        for part in json.JSONEncoder(sort_keys=True, allow_nan=False, separators=(",", ":")).iterencode(
                [snapshot, list(snapshot["decisions"])]):
            digest.update(part.encode("utf-8"))
        return digest.hexdigest()

    def _decide(self, *, expected_revision=None, **record):
        key = str(uuid4())
        with self._transaction(write=True) as (state, objects, view):
            # BEGIN IMMEDIATE covers the comparison and the append together.
            if expected_revision is not None and expected_revision != self.revision(view):
                raise ValueError("History changed. Refresh and review the session again.")
            state["decisions"].append(dict(id=key, **record))
            self._save(state, objects, allocate=True)
        return key

    def confirm_handle(self, alias: str, target: str, *, review: dict) -> str:
        """An explicit local decision. Neither alias is sent to a toothbrush."""
        return self._decide(kind="match", alias=alias, target=target, review=review)

    def assign(self, receipt: str, person: str | None, *, review: dict, replaces=(),
               expected_revision: str | None = None) -> str:
        """Attach an edit to the receipt so it survives a later brush match."""
        return self._decide(expected_revision=expected_revision, kind="assign", receipt=receipt, person=person,
                            review=review, replaces=list(replaces))

    def export(self, destination: Path) -> None:
        write_bundle(Path(destination), *self.collection())

    def restore(self, source: Path) -> None:
        """Replay into an empty store. No local paths or prebuilt index are used."""
        self.restore_collection(*read_bundle(Path(source)))

    def restore_collection(self, incoming: dict, files: dict[str, bytes]) -> None:
        """Check every source and review before committing to an empty database."""
        with self._transaction(write=True) as (state, _, _):
            if any(state.values()):
                raise ValueError("Restore requires an empty store")
            self._save(incoming, files)


def require_new_database(path: Path) -> None:
    """Never attach another generation's recovery files to a new database."""
    if any(os.path.lexists(str(path) + suffix) for suffix in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("Choose a fresh database path including sidecars")


def publish_collection(destination: Path, state: dict, objects: dict[str, bytes]) -> None:
    """Stage, reopen and verify a new database before making it visible."""
    destination = Path(destination)
    require_new_database(destination)
    with TemporaryDirectory(dir=destination.parent, prefix=".hum-restore-") as folder:
        staged = Path(folder) / "restored.sqlite"
        with HistoryStore(staged, create=True) as store:
            store.restore_collection(state, objects)
        with HistoryStore(staged, read_only=True) as check:
            if check.collection() != (state, objects):
                raise ValueError("Restored history differs from the original")
        require_new_database(destination)
        publish_new(staged, destination)


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "add", "summary", "export", "restore"):
        command = commands.add_parser(name)
        command.add_argument("database", type=Path)
        if name == "add":
            command.add_argument("kind", choices=("coach", "recovered", "frame"))
            command.add_argument("source", type=Path)
            command.add_argument("--installation", required=True, help="Stable private source alias")
            command.add_argument("--handle", help="Local alias required only for a standalone frame")
        elif name in ("export", "restore"):
            command.add_argument("bundle", type=Path, help="Private, unencrypted ZIP")
    args = parser.parse_args()
    try:
        with HistoryStore(args.database, create=args.action == "init") as store:
            if args.action == "add":
                store.import_file(args.source, kind=args.kind,
                                  installation=args.installation, handle=args.handle)
            elif args.action == "export":
                store.export(args.bundle)
            elif args.action == "restore":
                store.restore(args.bundle)
            view = store.snapshot()
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.error(str(error))
    # Keep raw warnings, profiles and identifiers in the private store.
    counts = {table: len(rows) for table, rows in view.items()}
    counts["warnings"] = sum(len(source["warnings"]) for source in view["sources"].values())
    counts["attribution_conflicts"] = sum(row["attribution"] == "review"
                                          for row in view["sessions"].values())
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
