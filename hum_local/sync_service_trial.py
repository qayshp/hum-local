"""Exercise the in-process service with a local or Windows review peer."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import sync_conflict, sync_lab as lab
from .sync_recovery import _expect_denial
from .sync_service import Service
from .sync_upload import MAX_CHUNK


class _Rehearsal:
    """Adapt the existing two-reviewer sequence and interrupt its service twice."""

    def __init__(self, root):
        self.keys = {}
        self.host = Service(root / "first", root / "decision.sqlite", self.keys, create=True)
        self.resumed = False
        self.replaced = False

    def _read(self):
        # Only the test operator compares the committed log with B's pending edit.
        with self.host._locked() as (_, _, relay):
            return relay._read()

    def enroll(self, phone, **grant):
        return self.host.enroll(phone, **grant)

    def query(self, phone, token):
        return self.host.query(phone, token)

    def _resume(self, phone, token):
        key = self.keys[phone]
        before = self.host.head()
        upload = self.host.begin(phone, key, len(token), sha256(token).hexdigest())
        cut = min(MAX_CHUNK, len(token) // 2)
        self.host.put(phone, key, upload, 0, token[:cut])
        self.host = Service(self.host.root, self.host.authority, self.keys)
        offset = self.host.offset(phone, key, upload)
        lab._check(offset == cut and self.host.head() == before, "Partial upload visible")
        lab._check(self.host.put(phone, key, upload, 0, token[:cut]) == cut, "Retry moved offset")
        for start in range(offset, len(token), MAX_CHUNK):
            self.host.put(phone, key, upload, start, token[start:start + MAX_CHUNK])
        self.host.complete(phone, key, upload)  # Simulate a lost confirmation.
        accepted = self.host.head()
        reply = self.host.complete(phone, key, upload)
        lab._check(accepted.revision == before.revision + 1 and self.host.head() == accepted,
                   "Upload retry changed committed history")
        self.resumed = True
        return reply

    def exchange(self, phone, token):
        if not self.resumed:
            return self._resume(phone, token)
        reply = self.host.exchange(phone, token)
        if not self.replaced and self.host.head().revision == 5:
            # The calling trial drops this reply. B must retry against the successor.
            old = self.host
            self.host = old.takeover(old.root.parent / "second")
            _expect_denial(old.exchange, phone, token)
            _expect_denial(Service, old.root, old.authority, self.keys)
            self.replaced = True
        return reply


def trial(connect, *, gui=False):
    with TemporaryDirectory(prefix="hum-service-") as folder:
        operator = _Rehearsal(Path(folder))
        result = sync_conflict.trial(connect, gui=gui, service=operator)
        head = operator.host.head()
        lab._check(operator.resumed and operator.replaced and head.epoch == 2
                   and head.revision == 7 and head.history == result["resolved"]["log_sha256"],
                   "Service recovery differs from client evidence")
        return dict(result, upload_resumed=True, stale_writer_denied=True, epoch=head.epoch,
                    policy_revision=head.policy_revision)
