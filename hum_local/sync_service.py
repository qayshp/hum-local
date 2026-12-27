"""In-process synthetic service. Only the independent decision publishes a generation."""

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from hmac import compare_digest
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4

from . import sync_lab as lab
from .consolidation import require_new_database
from .consolidation_bundle import new_output
from .sync_permissions import ScopedRelay
from .sync_upload import Uploads


@dataclass(frozen=True)
class Head:
    """Operator evidence. Never send the household head to a restricted viewer."""

    collection: str
    writer: str
    epoch: int
    generation: str
    revision: int
    history: str
    policy_revision: int
    policy: str

    def encode(self):
        return lab._encode(asdict(self))


def _require(ok):
    if not ok:
        raise PermissionError("No current household authority")


def _decision(db):
    _require(db.execute("PRAGMA application_id").fetchone() == (0x48554131,))
    row, = db.execute("SELECT slot, record FROM decision").fetchall()
    head = Head(**json.loads(row[1]))
    _require(row == (1, head.encode()) and all(lab._valid_id(v) for v in
             (head.collection, head.writer, head.generation))
             and type(head.epoch) is int and head.epoch > 0
             and type(head.policy_revision) is int and head.policy_revision >= 0
             and type(head.revision) is int and head.revision >= 0)
    return head


def _inspect(relay, generation, writer, epoch, policy_revision):
    relay._require_current()
    events, revision, _ = relay._read()
    lab._check(revision == len(events), "Incomplete service history")
    lab._replay(events)
    grants = relay.db.execute(
        "SELECT phone, household, profiles, expires, revoked, key_id FROM policy.grants ORDER BY phone"
    ).fetchall()
    collection = relay._role.removeprefix("scoped-")
    policy = sha256(lab._encode([collection, grants])).hexdigest()
    return Head(collection, writer, epoch, generation, revision, lab._prefix(events), policy_revision, policy)


def _verify_reviews(events, start):
    """Check each new assignment in the view available when it was queued."""
    for position in range(start, len(events)):
        event = events[position]
        if event["action"] != "assign":
            continue
        base, body = event["base"], event["body"]
        known = events[:base] + [e for e in events[base:position] if e["phone"] == event["phone"]]
        view = lab._replay(known)[2]
        session, = (s for s in view["sessions"].values() if body["receipt"] in s["receipts"])
        lab._check(session["attribution"] in ("unknown", "review") or body["person"] != session["person"],
                   "Choose a different assignment")
        lab._check_replacements(view, session, body["replaces"])


def _new_root(root):
    root.mkdir(mode=0o700)
    writer = str(uuid4())
    with new_output(root / "writer") as stream:
        stream.write(writer.encode("ascii"))
    Uploads(root / "uploads.sqlite", create=True)
    return writer


def _writer_id(root):
    marker = root / "writer"
    _require(root.is_dir() and not root.is_symlink() and not marker.is_symlink())
    if not marker.exists():
        raise FileNotFoundError("Missing writer identity")
    _require(marker.is_file() and marker.stat().st_size == 36)
    return marker.read_bytes().decode("ascii")


def _copy(relay, destination):
    """Only copy a verified, committed pair. Never overwrite another generation."""
    destination.mkdir(mode=0o700)
    for schema, name in (("main", "history"), ("policy", "policy")):
        path = destination / name
        path.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(path)) as target:
            relay.db.backup(target, name=schema)


def _open(folder, keys):
    # ScopedRelay's journal constructor can initialize a missing history. Refuse
    # missing inputs here even when the previous generation was empty.
    _require(folder.is_dir() and not folder.is_symlink())
    for name in ("history", "policy"):
        path = folder / name
        _require(path.is_file() and not path.is_symlink() and path.stat().st_size > 0)
    return ScopedRelay(folder / "history", keys, folder / "policy")


@contextmanager
def _verified(root, head, keys):
    with _open(root / head.generation, keys) as relay:
        _require(_inspect(relay, head.generation, head.writer, head.epoch, head.policy_revision) == head)
        yield relay


class Service:
    """One synthetic collection. Trusted local administration, no network listener.

    The caller retains the enrollment keys across restarts. Each request opens
    fresh connections. A checkpoint callback can interrupt the rehearsal.
    """

    def __init__(self, root, authority, keys, *, create=False, checkpoint=None):
        self.root = Path(root).absolute()
        self.authority = Path(authority).absolute()
        self.keys = keys
        self._checkpoint = checkpoint or (lambda step: None)
        lab._check_filename(self.authority)
        lab._check(not self.authority.resolve().is_relative_to(self.root.resolve()),
                   "Keep the authority outside the service store")
        if create:
            self._create()
        self._identity = self.authority.stat()
        self._writer = _writer_id(self.root)
        self._last = None
        self.head()

    def _create(self):
        require_new_database(self.authority)
        writer = _new_root(self.root)
        generation = str(uuid4())
        folder = self.root / generation
        folder.mkdir(mode=0o700)
        with ScopedRelay(folder / "history", {}, folder / "policy", create=True) as relay:
            initial = _inspect(relay, generation, writer, 1, 0)
        self.authority.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(self.authority)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("PRAGMA application_id=0x48554131")
            db.execute("CREATE TABLE decision (slot INTEGER PRIMARY KEY CHECK(slot=1), record BLOB NOT NULL)")
            db.execute("INSERT INTO decision VALUES (1,?)", (initial.encode(),))

    def _present(self):
        _require(os.path.samestat(self._identity, self.authority.stat())
                 and _writer_id(self.root) == self._writer)

    @contextmanager
    def _locked(self, *, expected=None):
        """Serialize final authorization, publication and takeover in one store."""
        self._present()
        with closing(sqlite3.connect(self.authority.as_uri() + "?mode=rw", uri=True)) as db, db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            self._present()
            head = _decision(db)
            _require(head.writer == self._writer and (expected is None or head == expected))
            prior = self._last
            if prior is not None:
                _require((head.collection, head.epoch) == (prior.collection, prior.epoch)
                         and head.revision >= prior.revision and head.policy_revision >= prior.policy_revision
                         and (head.revision > prior.revision or head.history == prior.history)
                         and (head.policy_revision > prior.policy_revision or head.policy == prior.policy))
            self._last = head
            with _verified(self.root, head, dict(self.keys)) as relay:
                yield db, head, relay
            self._present()

    def head(self):
        with self._locked() as (_, head, _):
            return head

    @staticmethod
    def _advance(db, old, new):
        changed = db.execute("UPDATE decision SET record=? WHERE slot=1 AND record=?",
                             (new.encode(), old.encode()))
        _require(changed.rowcount == 1)

    def _stage(self, action, phone, *args, **kwargs):
        """Stage without holding the authority lock across an interruptible operation."""
        generation = str(uuid4())
        with TemporaryDirectory(dir=self.root, prefix=".working-") as scratch:
            folder = Path(scratch) / generation
            with self._locked() as (_, old, relay):
                if action == "exchange":
                    key, profiles = relay._access(phone)
                    _require(profiles == lab.PROFILES)
                    lab._decrypt(key, "request", phone, args[0])
                keys = dict(relay.keys)
                _copy(relay, folder)
            with _open(folder, keys) as draft:
                result = getattr(draft, action)(phone, *args, **kwargs)
                new = _inspect(draft, generation, old.writer, old.epoch, old.policy_revision)
                if new.revision > old.revision:
                    _verify_reviews(draft._read()[0], old.revision)
            _require(new.collection == old.collection)
            if new.policy != old.policy:
                new = replace(new, policy_revision=old.policy_revision + 1)
            if (new.history, new.policy) == (old.history, old.policy):
                return old, old, keys, result
            # From this point keep the candidate even if the commit outcome
            # becomes uncertain. A restart follows only the authority record.
            folder.rename(self.root / generation)
            return old, new, keys, result

    def _change(self, action, phone, *args, upload=None, originals=(), **kwargs):
        old, new, keys, result = self._stage(action, phone, *args, **kwargs)
        changed = new != old
        if changed:
            self._checkpoint("staged")
        with self._locked(expected=old) as (db, _, current):
            with _verified(self.root, new, keys) as candidate:
                if action == "exchange":
                    _require(current._access(phone)[1] == lab.PROFILES)
                    if upload is not None:
                        key, uid = upload
                        stored = self._transfer(current, old, phone, key, "complete", uid)
                        _require(compare_digest(stored, args[0]))
                    # A detached transfer may expire or change while its
                    # reassembled request is staged. Check again at publication.
                    for key, uid, original in originals:
                        stored = self._transfer(current, old, phone, key, "complete", uid)
                        _require(compare_digest(stored, original))
                if action != "revoke":
                    candidate._access(phone)
                if changed:
                    self._advance(db, old, new)
        if changed:
            self._last = new
            if action in ("enroll", "reenroll"):
                self.keys[phone] = result
            elif action == "revoke":
                self.keys.pop(phone, None)
            self._checkpoint("published")
        if action == "exchange":
            with self._locked(expected=new) as (_, _, active):
                _require(active._access(phone)[1] == lab.PROFILES)
        return result

    def enroll(self, phone, *, household, profiles, expires):
        _require(household == lab.HOUSEHOLD and profiles)
        return self._change("enroll", phone, household=household, profiles=profiles, expires=expires)

    def reenroll(self, phone, *, household, profiles, expires):
        return self._change("reenroll", phone, household=household, profiles=profiles, expires=expires)

    def restrict(self, phone, profiles):
        self._change("restrict", phone, profiles)

    def revoke(self, phone):
        self._change("revoke", phone)

    def exchange(self, phone, token):
        return self._change("exchange", phone, token)

    def exchange_originals(self, phone, key, request, uploads):
        """Reassemble detached synthetic captures before applying the lab validators."""
        from .sync_http_objects import join

        lab._fields(request, "nonce cursor prefix pending")
        retained = {}

        def load(ref):
            digest = ref["sha256"]
            lab._check(digest in uploads and digest not in retained, "Missing or repeated upload")
            uid = uploads[digest]
            raw = self._upload(phone, key, "complete", uid)
            retained[digest] = (key, uid, raw)
            return raw

        lab._check(type(uploads) is dict and len(uploads) <= 1, "Invalid synthetic upload set")
        join(request["pending"], load)
        lab._check(uploads.keys() == retained.keys(), "Unreferenced upload")
        token = lab._encrypt(key, "request", phone, **request)
        return self._change("exchange", phone, token, originals=tuple(retained.values()))

    def query(self, phone, token):
        with self._locked() as (_, head, relay):
            key, profiles = relay._access(phone)
            if profiles != lab.PROFILES:
                request = lab._decrypt(key, "query", phone, token)
                _require(request.get("selection") == {"resource": "dashboard"})
            result = relay.query(phone, token)
        self._checkpoint("rendered")
        # A changed assignment alone can make a rendered row private.
        with self._locked(expected=head) as (_, _, current):
            current._access(phone)
        return result

    def _transfer(self, relay, head, phone, key, action, *args):
        active, profiles = relay._access(phone)
        _require(profiles == lab.PROFILES and type(key) is bytes and compare_digest(active, key))
        owner = sha256(lab._encode([head.collection, phone, sha256(key).hexdigest()])).hexdigest()
        store = Uploads(self.root / "uploads.sqlite", authorize=lambda: relay._access(phone))
        result = getattr(store, action)(owner, *args)
        relay._access(phone)
        return result

    def _upload(self, phone, key, action, *args):
        with self._locked() as (_, head, relay):
            return self._transfer(relay, head, phone, key, action, *args)

    def begin(self, phone, key, size, digest, *, reuse=False):
        return self._upload(phone, key, "begin", size, digest, reuse)

    def offset(self, phone, key, upload_id):
        return self._upload(phone, key, "offset", upload_id)

    def put(self, phone, key, upload_id, offset, chunk):
        return self._upload(phone, key, "put", upload_id, offset, chunk)

    def complete(self, phone, key, upload_id):
        token = self._upload(phone, key, "complete", upload_id)
        return self._change("exchange", phone, token, upload=(key, upload_id))

    def takeover(self, destination):
        """Operator hands off to a fresh store. Fence the old root, even on reopen."""
        root = Path(destination).absolute()
        lab._check(not root.resolve().is_relative_to(self.root.resolve()), "Use a separate store")
        with self._locked() as (_, old, relay):
            writer = _new_root(root)
            new = replace(old, writer=writer, epoch=old.epoch + 1, generation=str(uuid4()))
            _copy(relay, root / new.generation)
        self._checkpoint("staged")
        with self._locked(expected=old) as (db, _, _), _verified(root, new, dict(self.keys)):
            _require(_writer_id(root) == new.writer)
            Uploads(root / "uploads.sqlite")
            self._advance(db, old, new)
        self._checkpoint("published")
        return Service(root, self.authority, self.keys)
