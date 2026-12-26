"""Synthetic coordinator recovery with an independently retained current digest pair."""

from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from shutil import rmtree
import sqlite3
from tempfile import TemporaryDirectory

from . import sync_lab as lab
from .consolidation_bundle import publish_new
from .sync_permissions import ScopedRelay, _current


@contextmanager
def _snapshot(relay):
    lab._check(isinstance(relay, ScopedRelay) and not relay.db.in_transaction,
               "Expected a scoped relay outside any transaction")
    with relay.db:
        relay.db.execute("BEGIN")
        relay._require_current()
        lab._check(relay.db.execute("PRAGMA main.application_id").fetchone() == (0x48554D53,)
                   and relay.db.execute("PRAGMA main.user_version").fetchone() == (1,)
                   and relay.db.execute("SELECT role FROM main.lab").fetchall() == [(relay._role,)],
                   "Wrong scoped journal")
        yield


def _validate(role, revision, events):
    lab._check(type(role) is str and role.startswith("scoped-")
               and lab._valid_id(role.removeprefix("scoped-"))
               and type(events) is list and type(revision) is int and revision == len(events),
               "Invalid or incomplete scoped history")
    lab._replay(events)


def seal(relay: ScopedRelay, key: bytes) -> bytes:
    """Encrypt only the committed history, with its collection binding and revision."""
    lab._check(type(key) is bytes, "Missing generation key")
    with _snapshot(relay):
        events, revision, _ = relay._read()
        role = relay._role
    _validate(role, revision, events)
    return lab._encrypt(key, "generation", "relay", role=role, revision=revision, events=events)


def policy_snapshot(relay: ScopedRelay) -> bytes:
    """Take a separate SQLite backup, including the latest committed grant changes."""
    with TemporaryDirectory(prefix="hum-policy-") as scratch:
        path = Path(scratch) / "policy.sqlite"
        with _snapshot(relay), closing(sqlite3.connect(path)) as db:
            relay.db.backup(db, name="policy")
        return path.read_bytes()


def _check_policy(path, role, events):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        schema = db.execute("SELECT type, name FROM sqlite_schema WHERE type != 'index' ORDER BY name")
        lab._check(schema.fetchall() == [("table", "authority"), ("table", "grants")]
                   and db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "Invalid permission store")
        db.execute("SELECT phone, household, profiles, expires, revoked, key_id FROM grants LIMIT 0")
        collection, head = _current(db, "main")
        if role != "scoped-" + collection or head != lab._prefix(events):
            raise PermissionError("Restore requires the current collection and history")


def restore(sealed: bytes, key: bytes, policy: bytes, expected: dict, folder: Path,
            keys: dict) -> ScopedRelay:
    """Open a new scoped relay. Supply current digests independently of both backups."""
    lab._fields(expected, "archive_sha256 policy_sha256")
    lab._check(type(sealed) is bytes and 0 < len(sealed) <= lab._MAX_MESSAGE
               and type(policy) is bytes and 0 < len(policy) <= lab._MAX_MESSAGE
               and expected["archive_sha256"] == sha256(sealed).hexdigest()
               and expected["policy_sha256"] == sha256(policy).hexdigest(),
               "Missing or outdated coordinator generation")
    lab._check(type(key) is bytes and type(keys) is dict, "Missing recovery inputs")
    record = lab._decrypt(key, "generation", "relay", sealed)
    lab._fields(record, "role revision events")
    role, revision, events = record["role"], record["revision"], record["events"]
    _validate(role, revision, events)

    folder = Path(folder).absolute()
    lab._check_filename(folder)
    with TemporaryDirectory(dir=folder.parent, prefix=".hum-generation-") as scratch:
        history = Path(scratch) / "history.sqlite"
        current = Path(scratch) / "policy.sqlite"
        current.touch(mode=0o600, exist_ok=False)
        current.write_bytes(policy)
        try:
            _check_policy(current, role, events)
        except sqlite3.DatabaseError as error:
            raise ValueError("Invalid permission store") from error
        # ScopedRelay._commit would advance the independent head, hiding a stale restore.
        with lab._Journal(history, role) as journal, journal._write():
            journal._commit(events, revision)
        with ScopedRelay(history, keys, current) as staged:
            lab._check(lab._encode(staged._read()) == lab._encode((events, revision, 0)),
                       "Restored coordinator journal differs")
        folder.mkdir(mode=0o700)
        try:
            publish_new(history, folder / history.name)
            publish_new(current, folder / current.name)
            return ScopedRelay(folder / history.name, keys, folder / current.name)
        except BaseException:
            rmtree(folder)
            raise
