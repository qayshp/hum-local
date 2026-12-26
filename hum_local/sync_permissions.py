"""Synthetic profile access and relay recovery. No listener or household accounts."""

from base64 import b64decode
from contextlib import closing
from hmac import compare_digest
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from .consolidation import require_new_database
from .consolidation_bundle import publish_new
try:
    from .sync_lab import (
        Client, HOUSEHOLD, PERSON, PROFILES, Relay, SECOND_PERSON, _GRANTS, _Journal,
        _check, _check_filename, _decrypt, _encrypt, _fields, _merge_pending, _prefix, _replay, _valid_id,
    )
except ModuleNotFoundError as exc:
    if __name__ == "__main__" and exc.name == "cryptography":
        raise SystemExit("Install the package with the recovery-drill extra.") from None
    raise
from .sync_projection import select


def _current(db, schema):
    row, = db.execute(f"SELECT collection, head FROM {schema}.authority")
    _check(_valid_id(row[0]), "Invalid collection binding")
    return row


def _authority(path, create):
    """Open the independent policy store without creating a missing restore input."""
    if create:
        require_new_database(path)
        path.touch(mode=0o600, exist_ok=False)
    uri = path.as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if create:
            with db:
                db.execute("BEGIN")
                db.execute(_GRANTS)
                db.execute("CREATE TABLE authority (collection TEXT PRIMARY KEY, head TEXT NOT NULL)")
                db.execute("INSERT INTO authority VALUES (?,?)", (str(uuid4()), _prefix([])))
        collection, _ = _current(db, "main")
    return uri, "scoped-" + collection


class ScopedRelay(Relay):
    """Attach current permissions separately from the recoverable history file."""

    _grants = "policy.grants"

    def __init__(self, path, keyring, policy, *, create=False):
        path, policy = Path(path).absolute(), Path(policy).absolute()
        _check_filename(policy)
        _check_filename(path)
        if create:
            require_new_database(path)
            _check(path.resolve() != policy.resolve(), "Use separate files")
        elif not path.is_file():
            raise FileNotFoundError("Missing relay history")
        uri, role = _authority(policy, create)
        identity = policy.stat()
        # A scoped journal has no embedded grants. The original Relay rejects
        # its role even if the caller still has every original key.
        _Journal.__init__(self, path, role)
        try:
            self.keys = keyring
            self._role = role
            self._files = ((policy, identity), (path, path.stat()))
            self.db.execute("ATTACH DATABASE ? AS policy", (uri,))
            with self._write():
                self._require_current()
        except BaseException:
            self.db.close()
            raise

    def _require_current(self):
        # An open SQLite connection may still read an unlinked file. Require
        # a fresh open if the operator replaces either live pathname.
        for path, expected in self._files:
            try:
                if os.path.samestat(expected, path.stat()):
                    continue
            except OSError:
                pass
            raise PermissionError("Missing or replaced relay input")
        collection, head = _current(self.db, "policy")
        role, digest = self.db.execute("SELECT role, digest FROM main.lab").fetchone()
        # An older attribution could disclose a reassigned session. Current
        # grants alone are insufficient if the relay's evidence is stale.
        if role != self._role or role != "scoped-" + collection or digest != head:
            raise PermissionError("Restore requires the current collection and history")

    def _commit(self, events, revision):
        super()._commit(events, revision)
        self.db.execute("UPDATE policy.authority SET head=?", (_prefix(events),))

    def restrict(self, phone, profiles):
        """Operator-only narrowing. Never reissue or replace the device key."""
        with self._write():
            _, prior = self._access(phone)
            _check(type(profiles) in (set, frozenset) and profiles and profiles < prior,
                   "Narrow an existing grant or explicitly revoke it")
            self.db.execute("UPDATE policy.grants SET profiles=? WHERE phone=?",
                            (json.dumps(sorted(profiles)), phone))

    def provision(self, phone, device_key, archive, destination, recovery_key):
        """Custodian releases a full journal only against a current full grant."""
        from .sync_recovery import restore

        with self._write():
            current, profiles = self._access(phone)
            if profiles != PROFILES or not compare_digest(device_key, current):
                raise PermissionError("Full current access required")
            _check_filename(destination)
            require_new_database(destination)
            events, revision, _ = self._read()
            with TemporaryDirectory(dir=destination.parent, prefix=".hum-provision-") as folder:
                staged = Path(folder) / "replacement.sqlite"
                restore(archive, staged, recovery_key, phone=phone)
                with Client(staged, phone) as replacement:
                    recovered, cursor, enabled = replacement._read()
                # A never-connected client's portable archive has no common
                # event to establish lineage. Leave it isolated for review.
                _check(not enabled and 0 < cursor <= revision
                       and _prefix(recovered[:cursor]) == _prefix(events[:cursor]),
                       "No matching confirmed client history")
                _merge_pending(events, phone, cursor, recovered[cursor:])
                _replay(events)  # Reject a fork before releasing a client that cannot resume.
                self._access(phone)  # Recheck expiry after the restore.
                require_new_database(destination)
                publish_new(staged, destination)

    def query(self, phone, token):
        """Authorize and project on the relay before sending any history."""
        with self._write():
            key, profiles = self._access(phone)
            request = _decrypt(key, "query", phone, token)
            _fields(request, "nonce selection")
            selection = request["selection"]
            _check(_valid_id(request["nonce"]) and type(selection) is dict
                   and "resource" in selection
                   and selection.keys() <= {"resource", "profile", "session", "revision"},
                   "Invalid selection")
            events, revision, _ = self._read()
            _check(revision == len(events), "Incomplete relay")
            result = select(events, profiles, **selection)
            return _encrypt(key, "result", phone, nonce=request["nonce"], result=result)


def read(client, relay, key, resource, **fields):
    """Exercise the scoped read route without touching a client's previous full copy."""
    if not client._read()[2]:
        raise PermissionError("Sharing disabled")
    return query(relay.query, client.phone, key, resource, **fields)


def query(exchange, phone, key, resource, **fields):
    """A read-only peer needs an active grant and a channel, never a journal."""
    nonce = str(uuid4())
    token = _encrypt(key, "query", phone, nonce=nonce, selection=dict(resource=resource, **fields))
    reply = _decrypt(key, "result", phone, exchange(phone, token))
    _fields(reply, "nonce result")
    _check(reply["nonce"] == nonce, "Unrelated response")
    return reply["result"]


def populate(relay, a, b):
    """Give each of two identically named people one assigned recording."""
    review = dict(by="synthetic reviewer", at="2026-12-26T11:00:00Z", reason="Fixture match")
    for client in (a, b):
        client.capture()
        client.opt_in(True)
        key = relay.enroll(client.phone, household=HOUSEHOLD, profiles=PROFILES,
                           expires=int(time.time()) + 600)
        client.sync(relay, key)
    ka, kb = relay.keys["A"], relay.keys["B"]
    a.sync(relay, ka)
    view = a.snapshot()
    handles = {h["installation"]: k for k, h in view["brushes"].items()}
    a.match(handles["B"], handles["A"], review)
    other, = (k for k, row in view["people"].items() if row["local_id"] == PERSON)
    row, = (s for s in view["sessions"].values() if s["motor_ms"] == 500)
    a.assign(row["receipts"][0], other, review)
    a.sync(relay, ka)
    b.sync(relay, kb)
    _check(a.snapshot() == b.snapshot(), "Fixture setup diverged")
    return {row["motor_ms"]: k for k, row in b.snapshot()["sessions"].items()}


def _verify_denials(relay, a, b, ids, key):
    a.sync(relay, relay.keys["A"])
    _check(read(a, relay, relay.keys["A"], "totals") == dict(sessions=2, scored=1),
           "Retained full access failed")
    _check(read(b, relay, key, "totals") == dict(sessions=1, scored=0)
           and read(b, relay, key, "sessions") == {"sessions": [{"id": ids[500], "motor_ms": 500}]},
           "Visible records changed")
    for request in (
        dict(resource="session", session=ids[16000]),
        dict(resource="surfaces", session=ids[16000]),
        dict(resource="frame", session=ids[16000]),
        dict(resource="totals", profile=SECOND_PERSON),
        dict(resource="export", revision=3),
    ):
        try:
            read(b, relay, key, **request)
        except PermissionError:
            continue
        raise ValueError("Restricted data returned")
    try:
        b.sync(relay, key)
    except PermissionError:
        return
    raise ValueError("Full synchronization must require the complete roster")


def run():
    with TemporaryDirectory(prefix="hum-scope-") as folder:
        root = Path(folder)
        history, policy, copy = (root / n for n in ("history", "current", "copy"))
        keys = {}
        with Client(root / "a", "A") as a, Client(root / "b", "B") as b:
            with ScopedRelay(history, keys, policy, create=True) as relay:
                ids = populate(relay, a, b)
                key = keys["B"]
                sid = ids[16000]
                _check(read(b, relay, key, "session", session=sid)["motor_ms"] == 16000
                       and len(read(b, relay, key, "surfaces", session=sid)["estimated_ms"]) == 16
                       and b64decode(read(b, relay, key, "frame", session=sid)["frame_base64"])
                       and read(b, relay, key, "totals", profile=SECOND_PERSON)["scored"] == 1
                       and read(b, relay, key, "export", revision=3)["zip_base64"],
                       "Missing full-access evidence")
                with closing(sqlite3.connect(copy)) as out:
                    relay.db.backup(out, name="main")
                relay.restrict("B", {PERSON})
                _verify_denials(relay, a, b, ids, key)
            with ScopedRelay(copy, dict(keys), policy) as restored:
                _verify_denials(restored, a, b, ids, key)
            _check(len(b.snapshot()["sessions"]) == 2, "Prior local evidence changed")
    print("Same key, two visible sessions reduced to one. Five restricted reads and full sync "
          "denied before and after relay restore. Earlier local copies remain available.")


if __name__ == "__main__":
    run()
