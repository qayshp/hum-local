"""Phase 4 experiment. Two synthetic clients and an in-process relay, no sockets."""

from base64 import b64decode, b64encode
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from uuid import UUID, uuid4

try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError:
    if __name__ == "__main__":
        raise SystemExit("Install the recovery-drill extra to run the synthetic sync lab.") from None
    raise

from .consolidation import HistoryStore, publish_collection, require_new_database
from .consolidation_bundle import checked_manifest
from .consolidation_demo import PERSON, SECOND_PERSON, pair
from .history_projection import project, source_key
from .shared_manifest import object_ref


VERSION = 1
HOUSEHOLD = "synthetic-family"
PROFILES = frozenset({PERSON, SECOND_PERSON})
_PHONES = ("A", "B")
_MAX_MESSAGE = 2 * 1024**2
_MAX_PHONE_BYTES = 512 * 1024  # Leave room for both histories, framing and encryption.
_GRANTS = """CREATE TABLE grants (
    phone TEXT PRIMARY KEY, household TEXT NOT NULL, profiles TEXT NOT NULL,
    expires INTEGER NOT NULL, revoked INTEGER NOT NULL, key_id TEXT NOT NULL
)"""


def _encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def _check(value, message):
    if not value:
        raise ValueError(message)


def _fields(record, fields):
    _check(type(record) is dict and record.keys() == set(fields.split()), "Unexpected lab fields")


def _valid_id(key):
    return type(key) is str and str(UUID(key)) == key and UUID(key).version == 4


def _profiles(encoded):
    # Only accept a canonical nonempty subset of this lab's fixed roster.
    for scope in (PROFILES, frozenset({PERSON}), frozenset({SECOND_PERSON})):
        if encoded == json.dumps(sorted(scope)):
            return scope
    raise PermissionError("No current grant for this collection")


def _encrypt(key, direction, phone, **data):
    raw = _encode(dict(version=VERSION, direction=direction, household=HOUSEHOLD,
                       phone=phone, **data))
    token = Fernet(key).encrypt(raw)
    _check(len(token) <= _MAX_MESSAGE, "Lab message too large")
    return token


def _decrypt(key, direction, phone, token):
    _check(type(token) is bytes and len(token) <= _MAX_MESSAGE, "Bad lab message")
    try:
        raw = Fernet(key).decrypt(token)
    except InvalidToken as error:
        raise PermissionError("Invalid lab message") from error
    message = json.loads(raw)
    _check(_encode(message) == raw and type(message) is dict, "Noncanonical message")
    _check(type(message.get("version")) is int and message.pop("version") == VERSION
           and message.pop("direction", None) == direction
           and message.pop("phone", None) == phone
           and message.pop("household", None) == HOUSEHOLD, "Unknown protocol or scope")
    return message


def _source(phone, data):
    source = dict(kind="coach", installation=phone, handle=None, object=object_ref(data))
    return {source_key(source): source}, {source["object"]["sha256"]: data}


def _capture(phone):
    # Each phone generates its own stable identities before it ever contacts a relay.
    raw = pair()[_PHONES.index(phone)]
    sources, objects = _source(phone, raw)
    state = dict(sources=sources, decisions=[], identities={}, representatives={})
    project(state, objects, extend=True)
    return dict(encoded=b64encode(raw).decode("ascii"), state=state)


def _replay(events):
    """Validate each change and reconstruct a Phase 2 collection from the ordered log."""
    state = dict(sources={}, identities={}, decisions=[], representatives={})
    objects = {}
    seen = {}
    sequences = dict.fromkeys(_PHONES, 0)
    bases = dict.fromkeys(_PHONES, 0)
    sizes = dict.fromkeys(_PHONES, 0)
    match = None  # Exactly two aliases in this experiment.
    assignments = {}
    fixtures = pair()
    for position, event in enumerate(events):
        _fields(event, "id phone sequence base action body")
        phone, body, key = event["phone"], event["body"], event["id"]
        _check(phone in _PHONES and _valid_id(key) and key not in seen, "Invalid operation identity")
        _check(type(event["base"]) is int and bases[phone] <= event["base"] <= position
               and type(event["sequence"]) is int and event["sequence"] == sequences[phone] + 1,
               "Missing dependency or reordered change")
        bases[phone] = event["base"]
        seen[key] = position, phone
        sequences[phone] += 1
        sizes[phone] += len(_encode(event)) + 1
        _check(sequences[phone] <= 128 and sizes[phone] <= _MAX_PHONE_BYTES,
               "Lab history limit reached for this phone")
        if event["action"] == "capture":
            _fields(body, "encoded state")
            _check(type(body["encoded"]) is str, "Missing synthetic backup")
            raw = b64decode(body["encoded"], validate=True)
            _check(raw == fixtures[_PHONES.index(phone)], "Only the assigned synthetic export is allowed")
            sources, files = _source(phone, raw)
            single = body["state"]
            project(single, files)
            _check(single["sources"] == sources and not single["decisions"]
                   and not state["sources"].keys() & sources.keys()
                   and not state["identities"].keys() & single["identities"].keys(),
                   "Repeated or unrelated source")
            state["sources"].update(sources)
            state["identities"].update(single["identities"])
            for identity in single["identities"].values():
                _check(identity not in seen, "Repeated identity")
                seen[identity] = position, phone
            objects.update(files)
        else:
            _check(event["action"] in ("match", "assign") and type(body) is dict
                   and not {"id", "kind"} & body.keys(), "Unsupported change")
            # Only the designated reviewer can collapse two synthetic brush aliases.
            _check(event["action"] != "match" or phone == "A", "Reviewer required")
            if event["action"] == "match":
                _fields(body, "review alias target")
                references = [body["alias"], body["target"]]
                match = position, phone
            else:
                _fields(body, "review receipt person replaces")
                _check(type(body["replaces"]) is list, "Expected prior decisions")
                references = [body["receipt"], *body["replaces"]]
                if body["person"] is not None:
                    references.append(body["person"])
            for ref in references:
                _check(_valid_id(ref) and ref in seen and
                       (seen[ref][0] < event["base"] or seen[ref][1] == phone),
                       "Change refers to unseen evidence")
            if event["action"] == "assign":
                for parent in body["replaces"]:
                    if assignments.get(parent) != body["receipt"]:
                        _check(match and (match[0] < event["base"] or match[1] == phone),
                               "Cannot resolve across receipts before seeing the match")
                assignments[key] = body["receipt"]
            state["decisions"].append(dict(body, id=key, kind=event["action"]))
    # All identities came from validated captures. Rebuild only the chosen
    # representatives after matches. No device or arrival time wins an edit.
    view = project(state, objects, extend=True)
    checked_manifest(state, objects)
    return state, objects, view


def _check_filename(path):
    if Path(path).name.lower().endswith(("-wal", "-journal", "-shm")):
        raise ValueError("Reserved SQLite recovery filename")


class _Journal:
    """A small durable log. A confirmed prefix plus a pending suffix form the local view."""

    def __init__(self, path, role):
        path = Path(path).absolute()
        _check_filename(path)
        create = not path.exists()
        if create:
            require_new_database(path)
            path.touch(mode=0o600, exist_ok=False)
        elif not path.is_file() or path.stat().st_size == 0:
            raise ValueError("Expected an existing nonempty journal")
        self.db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, isolation_level=None)
        try:
            self.db.execute("PRAGMA trusted_schema=OFF")
            with self._write():
                app = self.db.execute("PRAGMA application_id").fetchone()[0]
                if create:
                    self.db.execute("PRAGMA application_id=0x48554d53")  # HUMS
                    self.db.execute("PRAGMA user_version=1")
                    self.db.execute("CREATE TABLE lab (role TEXT PRIMARY KEY, revision INTEGER NOT NULL, "
                                    "enabled INTEGER NOT NULL, digest TEXT NOT NULL)")
                    self.db.execute("CREATE TABLE changes (position INTEGER PRIMARY KEY, "
                                    "operation TEXT UNIQUE NOT NULL, body BLOB NOT NULL)")
                    self.db.execute("INSERT INTO lab VALUES (?, 0, 0, ?)", (role, _prefix([])))
                    if role == "relay":
                        self.db.execute(_GRANTS)
                elif app != 0x48554d53 or self.db.execute("PRAGMA user_version").fetchone() != (1,):
                    raise ValueError("Expected a lab database v1")
                tables = {name for name, in self.db.execute("SELECT name FROM sqlite_schema "
                                                            "WHERE type='table'")}
                expected = {"lab", "changes", "grants"} if role == "relay" else {"lab", "changes"}
                _check(tables == expected, "Incomplete or incompatible journal")
                _check(self.db.execute("SELECT role FROM lab").fetchall() == [(role,)],
                       "Wrong lab database")
                self._read()
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    @contextmanager
    def _write(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def _read(self):
        if not self.db.in_transaction:
            with self.db:
                self.db.execute("BEGIN")
                return self._read()
        revision, enabled, digest = self.db.execute("SELECT revision, enabled, digest FROM lab").fetchone()
        events = []
        for position, operation, data in self.db.execute("SELECT * FROM changes ORDER BY position"):
            event = json.loads(data)
            _check(position == len(events) + 1 and type(event) is dict
                   and event.get("id") == operation and _encode(event) == data, "Invalid journal")
            events.append(event)
        _check(0 <= revision <= len(events) and digest == _prefix(events), "Missing local changes")
        return events, revision, enabled

    def _commit(self, events, revision):
        # Validate before making any new revision visible. Preserve every local
        # operation when replacing the optimistic order with the relay's order.
        _replay(events)
        prior, confirmed, _ = self._read()
        evidence = {e["id"]: _encode(e) for e in events}
        _check(confirmed <= revision <= len(events)
               and _encode(prior[:confirmed]) == _encode(events[:confirmed])
               and all(evidence.get(e["id"]) == _encode(e) for e in prior),
               "Cannot replace existing evidence")
        self.db.execute("DELETE FROM changes WHERE position > ?", (confirmed,))
        self.db.executemany("INSERT INTO changes VALUES (?, ?, ?)",
                            ((i, e["id"], evidence[e["id"]])
                             for i, e in enumerate(events[confirmed:], confirmed + 1)))
        self.db.execute("UPDATE lab SET revision=?, digest=?", (revision, _prefix(events)))


class Relay(_Journal):
    """One test household. The operator retains the disposable keys outside SQLite."""

    _grants = "main.grants"

    def __init__(self, path, keyring):
        super().__init__(path, "relay")
        self.keys = keyring

    def enroll(self, phone, *, household, profiles, expires):
        return self._grant(phone, household, profiles, expires, replace=False)

    def reenroll(self, phone, *, household, profiles, expires):
        """Operator-only replacement after withdrawing the lost device's grant."""
        return self._grant(phone, household, profiles, expires, replace=True)

    def _require_current(self):
        """The basic lab keeps all grants in this database. Scoped relays check separately."""

    def _grant(self, phone, household, profiles, expires, *, replace):
        _check(phone in _PHONES and type(expires) is int and type(household) is str
               and type(profiles) in (set, frozenset) and profiles <= PROFILES, "Invalid grant")
        key = Fernet.generate_key()
        values = (household, json.dumps(sorted(profiles)), expires, object_ref(key)["sha256"])
        with self._write():
            self._require_current()
            if replace:
                prior = self.db.execute(
                    f"SELECT household, profiles FROM {self._grants} WHERE phone=? AND revoked=1",
                    (phone,)).fetchone()
                _check(prior is not None, "Revoke the lost device before replacing its key")
                if household != prior[0] or not profiles or not profiles <= _profiles(prior[1]):
                    raise PermissionError("Replacement cannot expand access")
                changed = self.db.execute(
                    f"UPDATE {self._grants} SET household=?, profiles=?, expires=?, key_id=?, revoked=0 "
                    "WHERE phone=? AND revoked=1", (*values, phone))
                _check(changed.rowcount == 1, "Revoke the lost device before replacing its key")
            else:
                self.db.execute(f"INSERT INTO {self._grants} "
                                "(household, profiles, expires, key_id, phone, revoked) "
                                "VALUES (?, ?, ?, ?, ?, 0)", (*values, phone))
        self.keys[phone] = key
        return key

    def revoke(self, phone):
        with self._write():
            self._require_current()
            self.db.execute(f"UPDATE {self._grants} SET revoked=1 WHERE phone=?", (phone,))
        self.keys.pop(phone, None)

    def _access(self, phone):
        self._require_current()
        if phone not in _PHONES:
            raise PermissionError("No current grant for this collection")
        grant = self.db.execute(f"SELECT household, profiles, expires, revoked, key_id FROM {self._grants} "
                                "WHERE phone=?", (phone,)).fetchone()
        if (grant and grant[0] == HOUSEHOLD and type(grant[2]) is int and grant[2] > time.time()
                and grant[3] == 0 and phone in self.keys and object_ref(self.keys[phone])["sha256"] == grant[4]):
            return self.keys[phone], _profiles(grant[1])
        raise PermissionError("No current grant for this collection")

    def exchange(self, phone, token):
        with self._write():
            key, profiles = self._access(phone)
            # V1 files can contain a complete roster. Never expose even a count
            # to a client scoped to only part of the household.
            if profiles != PROFILES:
                raise PermissionError("No current grant for this collection")
            message = _decrypt(key, "request", phone, token)
            _fields(message, "nonce cursor prefix pending")
            events, revision, _ = self._read()
            cursor = message["cursor"]
            _check(type(cursor) is int and 0 <= cursor <= revision == len(events)
                   and message["prefix"] == _prefix(events[:cursor]), "Relay history diverged")
            _check(_valid_id(message["nonce"]) and type(message["pending"]) is list,
                   "Invalid exchange")
            _merge_pending(events, phone, cursor, message["pending"])
            self._commit(events, len(events))
            return _encrypt(key, "reply", phone, nonce=message["nonce"], events=events)


def _merge_pending(events, phone, cursor, pending):
    """Merge into a detached log so provisioning can validate it without committing."""
    known = {e["id"]: _encode(e) for e in events}
    for event in pending:
        _fields(event, "id phone sequence base action body")
        _check(event["phone"] == phone and type(event["id"]) is str
               and type(event["base"]) is int and event["base"] <= cursor, "Invalid origin or base")
        previous = known.get(event["id"])
        if previous is not None:
            _check(previous == _encode(event), "Reused operation ID with different evidence")
        else:
            events.append(event)
            known[event["id"]] = _encode(event)


def _prefix(events):
    return object_ref(_encode(events))["sha256"]


class Client(_Journal):
    def __init__(self, path, phone):
        _check(phone in _PHONES, "Unknown test phone")
        super().__init__(path, phone)
        self.phone = phone
        self._request = None

    def opt_in(self, enabled):
        _check(type(enabled) is bool, "Expected a boolean")
        self.db.execute("UPDATE lab SET enabled=?", (int(enabled),))
        self._request = None

    @property
    def pending(self):
        events, confirmed, _ = self._read()
        return len(events) - confirmed

    def _append(self, action, body):
        with self._write():
            events, confirmed, _ = self._read()
            return self._queue(events, confirmed, action, body)

    def _queue(self, events, confirmed, action, body):
        """Append under the caller's write lock. The confirmed cursor stays put."""
        key = str(uuid4())
        seq = sum(e["phone"] == self.phone for e in events) + 1
        events.append(dict(id=key, phone=self.phone, base=confirmed,
                           sequence=seq, action=action, body=body))
        self._commit(events, confirmed)
        return key

    def capture(self):
        return self._append("capture", _capture(self.phone))

    def match(self, alias, target, review):
        return self._append("match", dict(alias=alias, target=target, review=review))

    def assign(self, receipt, person, review, *, replaces=()):
        return self._append("assign", dict(receipt=receipt, person=person,
                                           review=review, replaces=list(replaces)))

    def review_assignment(self, receipt, person, *, review, replaces, expected_revision):
        """Queue one confirmed correction against the full view the reviewer saw."""
        with self._write():
            events, confirmed, _ = self._read()
            view = _replay(events)[2]
            _check(type(expected_revision) is str and expected_revision == HistoryStore.revision(view),
                   "History changed. Refresh and review the session again.")
            session = next((s for s in view["sessions"].values() if receipt in s["receipts"]), None)
            _check(session is not None, "Assignment needs a recognized recording")
            _check(person is None or (type(person) is str and person in view["people"]), "Unknown person")
            _check(session["attribution"] in ("unknown", "review") or person != session["person"],
                   "Choose a different assignment")

            # The same recording can carry decisions from several matched receipts.
            # Only the decisions visible locally can be superseded. A concurrent
            # offline choice remains independent when the relay merges the logs.
            edits = {key: d for key, d in view["decisions"].items()
                     if d["kind"] == "assign" and d["receipt"] in session["receipts"]}
            active = edits.keys() - {key for d in edits.values() for key in d["replaces"]}
            _check(type(replaces) in (list, tuple) and len(replaces) == len(active)
                   and all(type(key) is str for key in replaces) and set(replaces) == active,
                   "Review all active decisions for this session")
            body = dict(receipt=receipt, person=person, review=review, replaces=list(replaces))
            return self._queue(events, confirmed, "assign", body)

    def snapshot(self):
        return _replay(self._read()[0])[2]

    def materialize(self, destination):
        """Export the local view including pending changes with sync disabled."""
        state, objects, _ = _replay(self._read()[0])
        publish_collection(destination, state, objects)

    def request(self, key):
        events, cursor, enabled = self._read()
        if not enabled:
            raise PermissionError("Sharing disabled")
        nonce = str(uuid4())
        token = _encrypt(key, "request", self.phone, nonce=nonce, cursor=cursor,
                         prefix=_prefix(events[:cursor]), pending=events[cursor:])
        self._request = nonce, cursor, events, object_ref(key)["sha256"]
        return token

    def accept(self, key, token):
        with self._write():
            current, revision, enabled = self._read()
            if not enabled or self._request is None:
                raise PermissionError("No active exchange")
            nonce, sent_from, sent, key_id = self._request
            if object_ref(key)["sha256"] != key_id:
                raise PermissionError("Reply key differs from request")
            reply = _decrypt(key, "reply", self.phone, token)
            _fields(reply, "nonce events")
            events = reply["events"]
            _check(reply["nonce"] == nonce and type(events) is list and revision == sent_from
                   and current[:len(sent)] == sent and events[:revision] == sent[:revision],
                   "Stale or unrelated response")
            self._commit(events + current[len(sent):], len(events))
            self._request = None

    def sync(self, relay, key):
        self.accept(key, relay.exchange(self.phone, self.request(key)))


def run(*, conflict_copy=None):
    """Exercise lost acknowledgements, concurrent edits and a portable offline exit."""
    review = dict(by="fixture reviewer", at="2026-12-26T00:00:00Z", reason="Synthetic review")
    with TemporaryDirectory(prefix="hum-sync-") as tmp:
        root = Path(tmp)
        keys = {}
        with (Client(root / "a", "A") as a, Client(root / "b", "B") as b,
              Relay(root / "relay", keys) as relay):
            for client in (a, b):
                client.capture()
                relay.enroll(client.phone, household=HOUSEHOLD, profiles=PROFILES,
                             expires=int(time.time()) + 3600)
                client.opt_in(True)
            relay.exchange("B", b.request(keys["B"]))  # Drop the reply.
            a.sync(relay, keys["A"])
            before = a.snapshot()
            _check(len(before["sessions"]) == 3 and len(before["candidates"]) == 1,
                   "Expected one possible match")
            brushes = {v["installation"]: k for k, v in before["brushes"].items()}
            a.match(brushes["B"], brushes["A"], review)
            a.sync(relay, keys["A"])
            b.sync(relay, keys["B"])
            shared, = (s for s in b.snapshot()["sessions"].values() if s["scores"])
            left, right = shared["receipts"]
            owner = shared["person"]
            edits = [a.assign(left, owner, review), b.assign(right, None, review)]
            for client in (b, a, b):
                client.sync(relay, keys[client.phone])
            view = a.snapshot()
            _check(view == b.snapshot() and len(view["sessions"]) == 2
                   and len(view["receipts"]) == 3
                   and sum(s["attribution"] == "review" for s in view["sessions"].values()) == 1,
                   "Expected a visible attribution conflict")
            if conflict_copy is not None:
                b.materialize(conflict_copy)
            a.assign(left, owner, review, replaces=edits)
            a.sync(relay, keys["A"])
            b.sync(relay, keys["B"])
            final = a.snapshot()
            scored, = (s for s in final["sessions"].values() if s["scores"])
            _check(final == b.snapshot() and owner and scored["person"] == owner
                   and scored["scores"][0]["report"]["coverage_percent"] == 8
                   and not a.pending and not b.pending, "Clients did not converge")
            prior_key = keys["B"]
            relay.revoke("B")
            try:
                b.sync(relay, prior_key)
            except PermissionError:
                pass
            else:
                raise ValueError("Expected access to stop")
            b.opt_in(False)
            b.materialize(root / "history.sqlite")
        with HistoryStore(root / "history.sqlite", read_only=True) as recovered:
            _check(recovered.snapshot() == final, "Offline export changed the history")
        print("Two synthetic clients converged after a lost reply and a reviewed conflict. "
              "3 receipts, 2 sessions, one 8% score. Revoked client retained its local export.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--save-conflict", type=Path, metavar="NEW_DATABASE",
                        help="Keep a plaintext synthetic database from before the resolution")
    args = parser.parse_args()
    try:
        run(conflict_copy=args.save_conflict)
    except FileExistsError:
        parser.exit(2, "Choose a new database name without existing SQLite sidecars.\n")
    except FileNotFoundError:
        parser.exit(2, "Check the destination directory and run from the source checkout.\n")
