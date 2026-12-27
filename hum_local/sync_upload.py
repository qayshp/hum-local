"""Temporary SQLite staging for lab requests and synthetic original files."""

from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
import re
import secrets
import sqlite3
import time

from .consolidation import require_new_database
from .sync_lab import _MAX_MESSAGE, _check, _check_filename


MAX_CHUNK = 64 * 1024
_MAX_UPLOADS = 64
_MAX_BYTES = 8 * _MAX_MESSAGE
_LIFETIME = 3600
_SCHEMA = """CREATE TABLE uploads (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, created INTEGER NOT NULL,
    size INTEGER NOT NULL, digest TEXT NOT NULL, received INTEGER NOT NULL,
    token BLOB NOT NULL
)"""


def _hex(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


class Uploads:
    """The caller reauthorizes each operation and derives the collection/device owner.

    Only the service interprets the assembled token. Completing a transfer neither
    publishes history nor consumes the token, so a dropped reply can be retried.
    """

    def __init__(self, path, *, create=False, authorize=None):
        path = Path(path).absolute()
        _check_filename(path)
        _check(type(create) is bool, "Invalid creation flag")
        if create:
            require_new_database(path)
            path.touch(mode=0o600, exist_ok=False)
        elif path.is_symlink() or not path.is_file():
            raise FileNotFoundError("Missing upload store")
        self._uri = path.as_uri() + "?mode=rw"
        self._authorize = authorize
        with self._transaction(create=create) as db:
            _check(db.execute("SELECT sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'")
                   .fetchall() == [(_SCHEMA,)], "Unexpected upload schema")

    @contextmanager
    def _transaction(self, *, write=False, create=False):
        with closing(sqlite3.connect(self._uri, uri=True, isolation_level=None)) as db, db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE" if write or create else "BEGIN")
            if create:
                db.execute("PRAGMA application_id=0x48554D55")  # HUMU
                db.execute("PRAGMA user_version=1")
                db.execute(_SCHEMA)
            _check(db.execute("PRAGMA application_id").fetchone() == (0x48554D55,)
                   and db.execute("PRAGMA user_version").fetchone() == (1,),
                   "Expected a synthetic upload store v1")
            yield db
            if self._authorize is not None:
                self._authorize()  # A lock wait may have outlasted the grant.

    def begin(self, owner: str, size: int, digest: str, reuse=False) -> str:
        _check(_hex(owner) and type(size) is int and 0 < size <= _MAX_MESSAGE and _hex(digest),
               "Invalid upload declaration")
        with self._transaction(write=True) as db:
            now = int(time.time())
            db.execute("DELETE FROM uploads WHERE created <= ?", (now - _LIFETIME,))
            if reuse:
                row = db.execute(
                    "SELECT id FROM uploads WHERE owner=? AND size=? AND digest=? AND created<=? "
                    "ORDER BY created DESC LIMIT 1", (owner, size, digest, now)).fetchone()
                if row:
                    self._lookup(db, owner, row[0])
                    return row[0]
            count, total = db.execute("SELECT count(*), coalesce(sum(size), 0) FROM uploads").fetchone()
            _check(count < _MAX_UPLOADS and total + size <= _MAX_BYTES, "Upload quota reached")
            upload_id = secrets.token_hex(32)
            db.execute("INSERT INTO uploads VALUES (?, ?, ?, ?, ?, 0, zeroblob(?))",
                       (upload_id, owner, now, size, digest, size))
            return upload_id

    @staticmethod
    def _lookup(db, owner, upload_id):
        _check(_hex(owner) and _hex(upload_id), "Invalid upload identity")
        now = int(time.time())
        row = db.execute(
            "SELECT rowid, size, digest, received, length(token), typeof(token) FROM uploads "
            "WHERE id=? AND owner=? AND typeof(created)='integer' AND created>? AND created<=?",
            (upload_id, owner, now - _LIFETIME, now)).fetchone()
        if row is None:
            raise PermissionError("Upload unavailable")
        rowid, size, digest, received, length, kind = row
        _check(type(size) is int and 0 < size <= _MAX_MESSAGE and _hex(digest)
               and type(received) is int and 0 <= received <= size
               and kind == "blob" and length == size, "Damaged upload")
        return rowid, size, digest, received

    def offset(self, owner: str, upload_id: str) -> int:
        with self._transaction() as db:
            return self._lookup(db, owner, upload_id)[3]

    def put(self, owner: str, upload_id: str, offset: int, chunk: bytes) -> int:
        _check(type(offset) is int and offset >= 0
               and type(chunk) is bytes and 0 < len(chunk) <= MAX_CHUNK, "Invalid upload chunk")
        with self._transaction(write=True) as db:
            rowid, size, _, received = self._lookup(db, owner, upload_id)
            end = offset + len(chunk)
            _check(offset <= received and end <= size, "Unexpected upload range")
            with db.blobopen("uploads", "token", rowid) as token:
                token.seek(offset)
                if offset < received:
                    _check(end <= received and token.read(len(chunk)) == chunk,
                           "Conflicting upload retry")
                    return received
                token.write(chunk)
            db.execute("UPDATE uploads SET received=? WHERE rowid=?", (end, rowid))
            return end

    def complete(self, owner: str, upload_id: str) -> bytes:
        with self._transaction() as db:
            rowid, size, digest, received = self._lookup(db, owner, upload_id)
            _check(received == size, "Incomplete upload")
            with db.blobopen("uploads", "token", rowid, readonly=True) as token:
                data = token.read()
            _check(sha256(data).hexdigest() == digest, "Upload digest mismatch")
            return data
