"""Exercise the in-process service with a local or Windows review peer."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import sync_conflict, sync_lab as lab
from .sync_permissions import query
from .sync_reader import _report
from .sync_recovery import _expect_denial, keygen
from .sync_service import Service
from .sync_status import ClientStatus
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


def _restricted(connect, host, root, gui):
    """Follow the full reviewers with a fresh, dashboard-only process for B."""
    host.restrict("B", {lab.SECOND_PERSON})
    ka, kb = host.keys["A"], host.keys["B"]
    journal, backup, key = (root / name for name in ("returning", "backup", "key"))
    with lab.Client(journal, "A") as client:
        client.opt_in(True)
        status = ClientStatus(persistent=True)
        status.sync(client, host, ka)
        events, revision, _ = client._read()
        lab._check(revision == 7, "Missing conflict resolution")
        client.opt_in(False)
        sync_conflict._edit(client, None, "Remove disputed owner", gui, [events[-1]["id"]])
        keygen(key)
        status.backup(client, backup, key)
        before = status.describe(client)
        lab._check("Pending 1" in before and "unknown" not in before and before.endswith("Backup verified"),
                   "Missing pending backup evidence")

    with lab.Client(journal, "A") as client, connect() as send:
        status = ClientStatus(persistent=True, backup_files=(backup, key))
        lab._check(status.describe(client) == before, "Status changed across restart")
        sync_conflict._disabled(client, ka)
        counts = []

        def refresh(expected, **options):
            request = send(**options) if options else send(action="refresh")
            lab._fields(request, "query")
            reply = host.query("B", request["query"].encode("ascii"))
            observed = send(reply=reply.decode("ascii"))
            lab._check(observed == _report(query(host.query, "B", kb, "dashboard"))
                       and observed["sessions"] == observed["measured"] == expected,
                       "Unexpected restricted dashboard")
            counts.append(expected)

        def interrupt(change):
            def during_render(stage):
                lab._check(stage == "rendered", "Unexpected service interruption")
                change()
            reader = Service(host.root, host.authority, dict(host.keys), checkpoint=during_render)
            request = send(action="refresh")
            lab._fields(request, "query")
            _expect_denial(reader.query, "B", request["query"].encode("ascii"))
            lab._check(send(denied=True) == {"unavailable": True}, "Stale dashboard survived")

        def replace():
            nonlocal host
            host = host.takeover(root / "third")

        refresh(1, action="restricted", key=kb.decode("ascii"), gui=gui)
        old = host.head()
        interrupt(replace)
        current = host.head()
        lab._check((current.epoch, current.history, current.policy) ==
                   (old.epoch + 1, old.history, old.policy), "Takeover changed client data")
        refresh(1)
        client.opt_in(True)
        interrupt(lambda: status.sync(client, host, ka))
        final = host.head()
        lab._check(final.revision == 8 and final.policy == current.policy and not client.pending
                   and status.describe(client).endswith("Backup stale"), "Missing confirmed edit")
        refresh(0)
        lab._check(send(action="end") == {"status": "ended"}, "Viewer did not close")
    return dict(visible=counts, cleared=2, epoch=final.epoch, revision=final.revision,
                pending_before=1, pending_after=0, backup_before="verified", backup_after="stale")


def trial(connect, *, gui=False):
    with TemporaryDirectory(prefix="hum-service-") as folder:
        operator = _Rehearsal(Path(folder))
        result = sync_conflict.trial(connect, gui=gui, service=operator)
        head = operator.host.head()
        lab._check(operator.resumed and operator.replaced and head.epoch == 2
                   and head.revision == 7 and head.history == result["resolved"]["log_sha256"],
                   "Service recovery differs from client evidence")
        delivery = _restricted(connect, operator.host, Path(folder), gui)
        return dict(result, upload_resumed=True, stale_writer_denied=True, epoch=head.epoch,
                    policy_revision=head.policy_revision, delivery=delivery)
