"""Session-only dashboard observations for one full synthetic journal client."""

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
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

    def describe(self, events, cursor):
        try:
            if self.fingerprints != _files(self.archive, self.key_file):
                return "changed"
        except FileNotFoundError:
            return "missing"
        except (OSError, ValueError):
            return "check failed"
        if cursor != self.cursor or lab._prefix(events) != self.log_digest:
            return "stale"
        return "verified"


class ClientStatus:
    """Use one instance per open client. Operations propagate errors to the caller."""

    def __init__(self):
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
        client.sync(relay, key)
        self._last_sync = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%SZ")
        self._sync_failed = False

    def backup(self, client: lab.Client, destination: Path, key_file: Path) -> None:
        """Prove this generation can recover the ordered journal with sharing off."""
        self._bind(client)
        self._backup = "failed"
        archive, key_file = Path(destination).absolute(), Path(key_file).absolute()
        events, cursor = _journal(client)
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

    def describe(self, client: lab.Client) -> str:
        """Refresh local evidence only. Never display paths, keys or exception text."""
        self._bind(client)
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
