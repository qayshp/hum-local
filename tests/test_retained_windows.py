"""Lose the synthetic service root and a reviewer together. Keep custody separate."""

from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from unittest import SkipTest, TestCase

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_generation as generation, sync_lab as lab, sync_recovery
from hum_local import sync_service as service
from hum_local.sync_conflict import _edit, _proof
from hum_local.sync_permissions import populate, query
from hum_local.sync_upload import Uploads


def _retain(host, folder):
    """Freeze one committed pair and an independent receipt before the outage."""
    folder.mkdir()
    key = Fernet.generate_key()
    with host._locked() as (_, head, relay):
        archive = generation.seal(relay, key)
        policy = generation.policy_snapshot(relay)
    receipt = dict(head=json.loads(head.encode()), archive_sha256=sha256(archive).hexdigest(),
                   policy_sha256=sha256(policy).hexdigest())
    inputs = dict(archive=archive, policy=policy, key=key, receipt=lab._encode(receipt),
                  enrollment=host.keys["B"])
    paths = {"authority": host.authority}
    for role, data in inputs.items():
        custody = folder / role
        custody.mkdir()
        paths[role] = custody / "retained"
        paths[role].write_bytes(data)
    return paths


def _recover(paths, target):
    """Test-only cold replacement. No reference to the original service or root."""
    # The real Service.takeover needs a readable original. Under the same
    # decision lock, substitute an independently verified generation for it.
    uri = paths["authority"].as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE")
        head = service._decision(db)
        receipt = json.loads(paths["receipt"].read_bytes())
        if lab._encode(receipt.pop("head")) != head.encode():
            raise PermissionError("Recovery receipt and current decision differ")
        keys = {"B": paths["enrollment"].read_bytes()}
        with (TemporaryDirectory(dir=target.parent) as scratch,
              generation.restore(paths["archive"].read_bytes(), paths["key"].read_bytes(),
                                 paths["policy"].read_bytes(), receipt,
                                 Path(scratch) / "pair", keys) as relay):
            service._require(service._inspect(relay, head.generation, head.writer, head.epoch,
                                              head.policy_revision) == head)
            service._require(relay._access("B")[1] == lab.PROFILES)
            writer = service._new_root(target)
            new = replace(head, writer=writer, epoch=head.epoch + 1)
            service._copy(relay, target / new.generation)
        with service._verified(target, new, keys) as active:
            service._require(service._writer_id(target) == writer)
            Uploads(target / "uploads.sqlite")
            active._access("B")
            service.Service._advance(db, head, new)


class RetainedServiceTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.original, self.destination = self.root / "host", self.root / "replacement"
        self.authority = self.root / "authority"
        self.old = service.Service(self.original, self.authority, {}, create=True)
        self.queue, self.key = self.root / "queue", self.root / "queue-key"
        sync_recovery.keygen(self.key)
        with (TemporaryDirectory(dir=self.root) as lost,
              lab.Client(Path(lost) / "a", "A") as a, lab.Client(Path(lost) / "b", "B") as b):
            ids = populate(self.old, a, b)
            self.ka, self.kb = self.old.keys["A"], self.old.keys["B"]
            first = a.snapshot()["sessions"][ids[500]]["person"]
            self.second = a.snapshot()["sessions"][ids[16000]]["person"]
            b.opt_in(False)
            self.clear = _edit(b, None, "Clear the disputed synthetic recording", False)
            self.pending = _proof(b, 4, pending=True)
            sync_recovery.backup(b, self.queue, self.key)
            self.move = _edit(a, first, "Reassign the synthetic recording", False)
            a.sync(self.old, self.ka)
            self.confirmed = _proof(a, 5, moved=True)
            self.earlier = _retain(self.old, self.root / "before")
            self.earlier["authority"] = self.root / "prior-decision"
            with (closing(sqlite3.connect(self.authority)) as db,
                  closing(sqlite3.connect(self.earlier["authority"])) as prior):
                db.backup(prior)
        self.assertFalse(Path(lost).exists())
        self.old.revoke("A")
        self.old.revoke("B")
        self.fresh = self.old.reenroll("B", household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                                       expires=int(time.time()) + 600)
        self.current = _retain(self.old, self.root / "after")
        self.head = self.old.head()
        self.assertEqual((self.head.epoch, self.head.revision, self.head.policy_revision), (1, 5, 5))
        self.detached = self.original.rename(self.root / "detached")
        self.assertFalse(self.original.exists())
        with self.assertRaises(PermissionError):
            self.old.head()

    def test_absent_or_older_input_cannot_activate_a_writer(self):
        # Both backups contain the same history. A revocation and a replacement
        # enrollment changed only the grant evidence.
        for role in self.current:
            for case, path in (("unavailable", self.root / "absent"), ("prior", self.earlier[role])):
                with self.subTest(role=role, case=case):
                    if case == "unavailable":
                        error = sqlite3.OperationalError if role == "authority" else FileNotFoundError
                    else:
                        error = ValueError if role in ("archive", "policy") else PermissionError
                    with self.assertRaises(error):
                        _recover(self.current | {role: path}, self.destination)
                    if case == "unavailable":
                        self.assertFalse(path.exists())
                    self.assertFalse(self.destination.exists())
        with self.assertRaises(PermissionError):
            _recover(self.earlier | {"authority": self.authority}, self.destination)
        self.assertFalse(self.destination.exists())
        with closing(sqlite3.connect(self.authority)) as db:
            self.assertEqual(service._decision(db), self.head)

    def test_old_policy_with_matching_digests_still_needs_current_grants(self):
        # A freshly labeled receipt cannot make a pre-revocation policy current.
        stale = json.loads(self.earlier["receipt"].read_bytes())
        stale["head"] = json.loads(self.head.encode())
        receipt = self.root / "mislabelled"
        receipt.write_bytes(lab._encode(stale))
        with self.assertRaises(PermissionError):
            _recover(self.earlier | {"authority": self.authority, "receipt": receipt}, self.destination)
        self.assertFalse(self.destination.exists())

    def assert_old_keys_denied(self, host):
        for phone, key in (("A", self.ka), ("B", self.kb)):
            with self.assertRaises(PermissionError):
                query(host.query, phone, key, "totals")
            with lab.Client(self.root / ("old-" + phone), phone) as rejected:
                rejected.opt_in(True)
                with self.assertRaises(PermissionError):
                    rejected.sync(host, key)

    def test_restore_without_original_then_return_obsolete_writer_and_replay_pending_review(self):
        worker = get_context("spawn").Process(target=_recover, args=(self.current, self.destination))
        worker.start()
        try:
            worker.join(timeout=60)
            self.assertEqual(worker.exitcode, 0)
        finally:
            if worker.is_alive():
                worker.terminate()
                worker.join()
            worker.close()
        self.assertFalse(self.original.exists())
        # Keep even A's invalidated key in the keyring. Denial must come from policy.
        keys = {"A": self.ka, "B": self.fresh}
        host = service.Service(self.destination, self.authority, keys)
        current = host.head()
        self.assertNotEqual(current.writer, self.head.writer)
        self.assertEqual(current, replace(self.head, writer=current.writer, epoch=2))
        self.assert_old_keys_denied(host)
        observer = self.enterContext(lab.Client(self.root / "observer", "B"))
        observer.opt_in(True)
        observer.sync(host, self.fresh)
        self.assertEqual(_proof(observer, 5, moved=True), self.confirmed)
        self.detached.rename(self.original)
        # Identical files, grants and revision. The writer change alone fences it.
        request = observer.request(self.fresh)
        with self.assertRaises(PermissionError):
            service.Service(self.original, self.authority, keys)
        with self.assertRaises(PermissionError):
            query(self.old.query, "B", self.fresh, "totals")
        with self.assertRaises(PermissionError):
            self.old.exchange("B", request)
        with self.assertRaises(PermissionError):
            self.old.takeover(self.root / "unexpected")
        with self.assertRaises(PermissionError):
            _recover(self.current, self.root / "duplicate")
        self.assertFalse((self.root / "duplicate").exists())
        self.assertEqual(host.head(), current)

        journal = self.root / "recovered"
        with host._locked() as (_, _, relay):
            with self.assertRaises(PermissionError):
                relay.provision("B", self.kb, self.queue, journal, self.key)
            self.assertFalse(journal.exists())
            relay.provision("B", self.fresh, self.queue, journal, self.key)
        b = self.enterContext(lab.Client(journal, "B"))
        self.assertEqual(_proof(b, 4, pending=True), self.pending)
        with self.assertRaises(PermissionError):
            b.request(self.fresh)
        b.opt_in(True)
        host.exchange("B", b.request(self.fresh))  # Committed, no reply delivered.
        six = host.head()
        self.assertEqual((six.revision, b.pending), (6, 1))
        host = service.Service(self.destination, self.authority, keys)
        observer.sync(host, self.fresh)
        conflict = _proof(observer, 6)
        b.sync(host, self.fresh)
        self.assertEqual(_proof(b, 6), conflict)
        self.assertEqual(host.head(), six)
        resolved = _edit(b, self.second, "Review both synthetic decisions", False, [self.move, self.clear])
        b.sync(host, self.fresh)
        observer.sync(host, self.fresh)
        self.assertEqual(_proof(b, 7), _proof(observer, 7))
        self.assertEqual([e["id"] for e in b._read()[0][4:]], [self.move, self.clear, resolved])
        self.assert_old_keys_denied(host)
        self.assertEqual(host.head().revision, 7)
