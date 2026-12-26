"""Session or restart-aware dashboard observations for one full synthetic client."""

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4
from weakref import ref

from . import sync_lab as lab, sync_recovery
from .encrypted_history import _read


def _journal(client):
    if client.db.in_transaction:
        raise ValueError("Finish the journal transaction first")
    events, cursor, _ = client._read()
    if type(cursor) is not int:
        raise ValueError("Invalid journal cursor")
    return events, cursor


def _files(archive, key_file):
    # Retain only fingerprints. Check both inputs even if sizes and dates match.
    archive.stat()
    key_file.stat()
    return (sha256(_read(archive, lab._MAX_MESSAGE)).digest(),
            sha256(_read(key_file, len(sync_recovery._KEY_HEADER) + 32)).digest())


@dataclass(frozen=True, repr=False)
class _VerifiedBackup:
    archive: Path
    key_file: Path
    fingerprints: tuple[bytes, bytes]
    cursor: int
    log_digest: str

    def describe(self, events, cursor, *, recheck_phone=None):
        try:
            if self.fingerprints != _files(self.archive, self.key_file):
                return "changed"
            if recheck_phone is not None:
                saved, position = sync_recovery._open(self.archive, self.key_file, recheck_phone)
                if (position != self.cursor or lab._prefix(saved) != self.log_digest
                        or self.fingerprints != _files(self.archive, self.key_file)):
                    return "check failed"
        except FileNotFoundError:
            return "missing"
        except (OSError, ValueError):
            return "check failed"
        if cursor != self.cursor or lab._prefix(events) != self.log_digest:
            return "stale"
        return "verified"


def _local(client, *, create=False):
    """Call under the journal lock. The portable event log never carries this column."""
    state = dict(version=1, household=lab.HOUSEHOLD, writer=client.phone,
                 sync=None, backup=None)
    columns = {row[1] for row in client.db.execute("PRAGMA main.table_info(lab)")}
    if "local_status" not in columns:
        if create:
            client.db.execute("ALTER TABLE main.lab ADD COLUMN local_status BLOB")
        return state
    (raw,), = client.db.execute("SELECT local_status FROM main.lab WHERE role=?", (client.phone,))
    if raw is None:
        return state
    lab._check(type(raw) is bytes and len(raw) <= 4096, "Invalid status")
    data = json.loads(raw)
    lab._fields(data, "version household writer sync backup")
    lab._check(type(data["version"]) is int and data["version"] == 1
               and data["household"] == lab.HOUSEHOLD and data["writer"] == client.phone,
               "Status belongs to another journal")
    for key in ("sync", "backup"):
        if data[key] is not None:
            lab._fields(data[key], "attempt success")
            lab._check(data[key]["attempt"] is None or lab._valid_id(data[key]["attempt"]),
                       "Invalid attempt")
    return data


def _record(client, operation, *, attempt=None, success=None):
    """Mark the attempt before I/O. A late completion must not replace a newer attempt."""
    if client.db.in_transaction:
        raise ValueError("Finish the journal transaction first")
    with client._write():
        state = _local(client, create=True)
        previous = state[operation]
        if attempt is None:
            attempt = str(uuid4())
            prior = previous["success"] if previous and operation == "sync" else None
            state[operation] = dict(attempt=attempt, success=prior)
        else:
            lab._check(previous and previous["attempt"] == attempt, "Status attempt superseded")
            if operation == "sync":
                events, cursor, _ = client._read()
                success = dict(at=success, cursor=cursor, prefix=lab._prefix(events[:cursor]))
            state[operation] = dict(attempt=None, success=success)
        client.db.execute("UPDATE main.lab SET local_status=? WHERE role=?",
                          (lab._encode(state), client.phone))
    return attempt


def _sync_result(entry, events, cursor):
    at = "unknown"
    if entry and entry["success"] is not None:
        accepted = entry["success"]
        lab._fields(accepted, "at cursor prefix")
        stamp = accepted["at"]
        fmt = "%Y-%m-%d %H:%M:%SZ"
        if (type(accepted["cursor"]) is int and accepted["cursor"] == cursor
                and accepted["prefix"] == lab._prefix(events[:cursor])
                and type(stamp) is str and datetime.strptime(stamp, fmt).strftime(fmt) == stamp):
            at = stamp
    return at, bool(entry and entry["attempt"])


def _backup_result(entry, files, events, cursor, phone):
    if not entry:
        return "unknown"
    if entry["attempt"]:
        return "failed or interrupted"
    if files is None:
        return "unknown"
    data = entry["success"]
    lab._fields(data, "archive key cursor digest")
    lab._check(type(data["cursor"]) is int and data["cursor"] >= 0, "Invalid backup cursor")
    hashes = bytes.fromhex(data["archive"]), bytes.fromhex(data["key"])
    backup = _VerifiedBackup(*files, hashes, data["cursor"], data["digest"])
    return backup.describe(events, cursor, recheck_phone=phone)


class ClientStatus:
    """Use one instance per open client. Operations propagate errors to the caller."""

    def __init__(self, *, persistent=False, backup_files=None):
        """For persistent clients supply trusted local (archive, key_file) paths after restart."""
        if type(persistent) is not bool or (backup_files is not None and not persistent):
            raise ValueError("Backup locations require persistent status")
        self._persistent = persistent
        self._files = None
        if backup_files is not None:
            archive, key = backup_files
            self._files = Path(archive).absolute(), Path(key).absolute()
        self._client = None
        self._last_sync = "unknown"
        self._sync_failed = False
        self._backup: str | _VerifiedBackup = "unknown"

    def _bind(self, client):
        if not isinstance(client, lab.Client):
            raise TypeError("Expected a synthetic journal client")
        if self._client is None:
            self._client = ref(client)
        elif self._client() is not client:
            raise ValueError("Use a separate status for each open client")

    def sync(self, client: lab.Client, relay, key: bytes) -> None:
        """Record the local UTC time only after the client accepts the reply."""
        self._bind(client)
        self._sync_failed = True
        if client.db.in_transaction:
            raise ValueError("Finish the journal transaction first")
        if self._persistent:
            attempt = _record(client, "sync")
        client.sync(relay, key)
        self._last_sync = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%SZ")
        if self._persistent:
            _record(client, "sync", attempt=attempt, success=self._last_sync)
        self._sync_failed = False

    def backup(self, client: lab.Client, destination: Path, key_file: Path) -> None:
        """Prove this generation can recover the ordered journal with sharing off."""
        self._bind(client)
        self._backup = "failed"
        archive, key_file = Path(destination).absolute(), Path(key_file).absolute()
        events, cursor = _journal(client)
        if self._persistent:
            attempt = _record(client, "backup")
        sync_recovery.backup(client, archive, key_file)
        fingerprints = _files(archive, key_file)
        with TemporaryDirectory(prefix="hum-sync-verify-") as folder:
            check = Path(folder) / "check.sqlite"
            sync_recovery.restore(archive, check, key_file, phone=client.phone)
            if not check.is_file():  # Client would create an empty journal at a missing path.
                raise ValueError("Missing restored journal")
            with lab.Client(check, client.phone) as restored:
                if lab._encode(restored._read()) != lab._encode((events, cursor, 0)):
                    raise ValueError("Restored journal differs or sharing is enabled")
        if _files(archive, key_file) != fingerprints:
            raise ValueError("Recovery files changed during verification")
        self._backup = _VerifiedBackup(archive, key_file, fingerprints, cursor, lab._prefix(events))
        if self._persistent:
            self._files = archive, key_file
            _record(client, "backup", attempt=attempt,
                    success=dict(archive=fingerprints[0].hex(), key=fingerprints[1].hex(),
                                 cursor=cursor, digest=self._backup.log_digest))

    def describe(self, client: lab.Client) -> str:
        """Refresh local evidence only. Never display paths, keys or exception text."""
        self._bind(client)
        if self._persistent:
            return self._local_description(client)
        try:
            events, cursor = _journal(client)
        except (sqlite3.Error, ValueError, TypeError, RecursionError):
            pending = backup = "unknown"
        else:
            pending = len(events) - cursor
            backup = self._backup
            if isinstance(backup, _VerifiedBackup):
                backup = backup.describe(events, cursor)
        failed = " (attempt failed)" if self._sync_failed else ""
        return (f"This session · Pending {pending} · Last sync {self._last_sync}{failed}"
                f" · Backup {backup}")

    def _local_description(self, client):
        pending = at = backup = "unknown"
        failed = False
        try:
            if client.db.in_transaction:
                raise ValueError("Uncommitted journal")
            with client.db:
                client.db.execute("BEGIN")
                events, cursor, _ = client._read()
                lab._check(type(cursor) is int, "Invalid cursor")
                pending = len(events) - cursor
                state = _local(client)
            at, failed = _sync_result(state["sync"], events, cursor)
            backup = _backup_result(state["backup"], self._files, events, cursor, client.phone)
        except (sqlite3.Error, ValueError, TypeError, RecursionError, KeyError, OverflowError):
            pass
        suffix = " (attempt failed or interrupted)" if failed else ""
        return f"Local journal · Pending {pending} · Last sync {at}{suffix} · Backup {backup}"
