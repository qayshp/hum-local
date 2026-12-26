"""Stop a synthetic service process on either side of the authority commit."""

from multiprocessing import get_context
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest import SkipTest, TestCase

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local.sync_evidence import checkpoint
from hum_local.sync_lab import Client, HOUSEHOLD, PROFILES
from hum_local.sync_permissions import read
from hum_local.sync_service import Service


_INTERRUPTED = 73


def _interrupt(root, authority, keys, stop, upload):
    def crash(point):
        if point == stop:
            os._exit(_INTERRUPTED)  # Skip context managers, rollbacks and cleanup.

    service = Service(root, authority, keys, checkpoint=crash)
    if upload is None:
        service.revoke("A")
    else:
        service.exchange("A", upload)


class ServiceCrashTests(TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.root = folder / "service"
        self.authority = folder / "authority.sqlite"
        self.keys = {}
        service = Service(self.root, self.authority, self.keys, create=True)
        self.a = self.enterContext(Client(folder / "a", "A"))
        self.b = self.enterContext(Client(folder / "b", "B"))
        for client in (self.a, self.b):
            service.enroll(client.phone, household=HOUSEHOLD, profiles=PROFILES,
                           expires=int(time.time()) + 600)
            client.opt_in(True)
        self.b.capture()
        self.b.sync(service, self.keys["B"])
        self.a.sync(service, self.keys["A"])
        self.before = service.head()
        self.assertEqual(self.before.revision, 1)
        self.a.capture()
        self.pending = checkpoint(self.a)
        self.assertEqual(self.pending["pending"], 1)
        self.upload = self.a.request(self.keys["A"])

    def interrupt(self, stop, upload=None):
        worker = get_context("spawn").Process(
            target=_interrupt, args=(self.root, self.authority, self.keys, stop, upload))
        worker.start()
        try:
            worker.join(timeout=30)
            self.assertEqual(worker.exitcode, _INTERRUPTED)
        finally:
            if worker.is_alive():
                worker.kill()
                worker.join(timeout=5)
            worker.close()
        self.assertEqual(checkpoint(self.a), self.pending)
        return Service(self.root, self.authority, dict(self.keys))

    def recover_upload(self, stop):
        service = self.interrupt(stop, self.upload)
        recovered = service.head()
        if stop == "staged":
            self.assertEqual(recovered, self.before)
            sessions = 2
        else:
            self.assertEqual(recovered.revision, 2)
            self.assertEqual(recovered.history, self.pending["log_sha256"])
            sessions = 3
        self.assertEqual(read(self.b, service, self.keys["B"], "totals"),
                         dict(sessions=sessions, scored=1))

        # Retry the identical encrypted request, then retry the same operation
        # under a new nonce after another lost reply.
        service.exchange("A", self.upload)
        accepted = service.head()
        if stop == "published":
            self.assertEqual(accepted, recovered)
        self.assertEqual(accepted.revision, 2)
        self.assertEqual(accepted.history, self.pending["log_sha256"])
        self.assertEqual(accepted.policy_revision, self.before.policy_revision)
        self.assertEqual(accepted.policy, self.before.policy)
        self.a.sync(service, self.keys["A"])
        self.b.sync(service, self.keys["B"])
        self.assertEqual(service.head(), accepted)
        confirmed = dict(self.pending, revision=2, pending=0)
        self.assertEqual(checkpoint(self.a), confirmed)
        self.assertEqual(checkpoint(self.b), confirmed)

    def test_upload_staged_before_commit(self):
        self.recover_upload("staged")

    def test_upload_committed_before_reply(self):
        self.recover_upload("published")

    def recover_revocation(self, stop):
        service = self.interrupt(stop)
        if stop == "staged":
            self.assertEqual(service.head(), self.before)
            self.assertEqual(read(self.a, service, self.keys["A"], "totals"),
                             dict(sessions=2, scored=1))
            service.revoke("A")
            service = Service(self.root, self.authority, dict(self.keys))

        # Both reopen paths retain the original keys so dropping a key cannot
        # mask a rolled-back grant. B still sees the same committed history.
        revoked = service.head()
        self.assertEqual(revoked.policy_revision, self.before.policy_revision + 1)
        self.assertNotEqual(revoked.policy, self.before.policy)
        self.assertEqual(revoked.revision, self.before.revision)
        self.assertEqual(revoked.history, self.before.history)
        with self.assertRaises(PermissionError):
            read(self.a, service, self.keys["A"], "totals")
        with self.assertRaises(PermissionError):
            service.exchange("A", self.upload)
        self.assertEqual(read(self.b, service, self.keys["B"], "totals"),
                         dict(sessions=2, scored=1))
        self.assertEqual(service.head(), revoked)
        self.assertEqual(checkpoint(self.a), self.pending)

    def test_revocation_staged_before_commit(self):
        self.recover_revocation("staged")

    def test_revocation_committed_before_reply(self):
        self.recover_revocation("published")
