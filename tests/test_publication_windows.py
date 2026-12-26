"""Same-host crash controls for the synthetic generation and scoped relay APIs."""

from contextlib import closing
from hashlib import sha256
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_generation as generation
from hum_local.sync_conflict import _edit, _proof
from hum_local.sync_lab import Client
from hum_local.sync_permissions import ScopedRelay, populate, read


def _retain(relay, folder, key):
    folder.mkdir()
    (folder / "archive").write_bytes(generation.seal(relay, key.read_bytes()))
    (folder / "policy").write_bytes(generation.policy_snapshot(relay))
    return _digests(folder)


def _digests(folder):
    return tuple(sha256((folder / role).read_bytes()).hexdigest() for role in ("archive", "policy"))


def _decision(path, expected=None, replace=None):
    """Test-only external decision. Reopen each time, never create on loss."""
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        current, = db.execute("SELECT writer, archive, policy FROM decision")
        if expected is not None and current != expected:
            raise PermissionError("Obsolete writer or generation")
        if replace is not None:
            db.execute("UPDATE decision SET writer=?, archive=?, policy=?", replace)
        return current


def _recover(authority, expected, source, destination, key, keys):
    _decision(authority, expected)
    _, archive, policy = expected
    return generation.restore((source / "archive").read_bytes(), key.read_bytes(),
                              (source / "policy").read_bytes(), dict(archive_sha256=archive, policy_sha256=policy),
                              destination, keys.copy())


def _interrupt(point, authority, expected, source, host, retained, key, keys, request):
    """Run only in a disposable child. Exit without stack unwinding or a reply."""
    if parent_process() is None:
        raise RuntimeError("Expected an isolated worker")
    publish = generation.publish_new

    def publish_file(staged, destination):
        publish(staged, destination)
        if point == "partial" and destination.name == "history.sqlite":
            os._exit(71)

    with (patch.object(generation, "publish_new", publish_file),
          _recover(authority, expected, source, host / "live", key, keys) as relay):
        relay.exchange("B", request)
        candidate = (expected[0], *_retain(relay, retained, key))
        if point == "before":
            os._exit(72)
        # A temporary independent reader checks the staged log before publication.
        with Client(host / "reader", "B") as reader:
            reader.opt_in(True)
            reader.sync(relay, keys["B"])
            (retained / "proof").write_text(json.dumps(_proof(reader, 6)), encoding="utf-8")
        _decision(authority, expected, candidate)
        os._exit(73)


class PublicationTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.authority = self.root / "decision.sqlite"
        self.source = self.root / "accepted"
        self.key = self.root / "disposable-key"
        self.key.write_bytes(Fernet.generate_key())
        self.a = self.enterContext(Client(self.root / "a", "A"))
        self.b = self.enterContext(Client(self.root / "b", "B"))
        with TemporaryDirectory(dir=self.root) as original:
            host = Path(original)
            with ScopedRelay(host / "history", {}, host / "grants", create=True) as relay:
                ids = populate(relay, self.a, self.b)
                self.keys = relay.keys.copy()
                self.b.opt_in(False)
                first = self.a.snapshot()["sessions"][ids[500]]["person"]
                self.move = _edit(self.a, first, "Move the synthetic scored session", False)
                self.clear = _edit(self.b, None, "Clear the synthetic assignment", False)
                self.a.sync(relay, self.keys["A"])
                relay.revoke("A")
                self.initial = (1, *_retain(relay, self.source, self.key))
        self.assertFalse(host.exists())
        with closing(sqlite3.connect(self.authority)) as db, db:
            db.execute("CREATE TABLE decision (writer INTEGER, archive TEXT, policy TEXT)")
            db.execute("INSERT INTO decision VALUES (?,?,?)", self.initial)
        self.b.opt_in(True)
        self.request = self.b.request(self.keys["B"])

    def stop_at(self, point, code, host):
        retained = self.root / point
        worker = get_context("spawn").Process(target=_interrupt, args=(
            point, self.authority, self.initial, self.source, host, retained, self.key, self.keys, self.request))
        worker.start()
        try:
            worker.join(timeout=60)
            self.assertEqual(worker.exitcode, code)
        finally:
            if worker.is_alive():
                worker.terminate()
                worker.join()
            worker.close()
        self.assertEqual(self.b.pending, 1)
        return retained

    def test_partial_publication_requires_a_clean_destination(self):
        host = self.root / "interrupted"
        host.mkdir()
        self.stop_at("partial", 71, host)
        partial = host / "live"
        history, policy = partial / "history.sqlite", partial / "policy.sqlite"
        self.assertTrue(history.is_file())
        self.assertFalse(policy.exists())
        before = history.read_bytes()
        with self.assertRaises(sqlite3.OperationalError):
            ScopedRelay(history, self.keys.copy(), policy)
        with self.assertRaises(FileExistsError):
            _recover(self.authority, self.initial, self.source, partial, self.key, self.keys)
        self.assertEqual(history.read_bytes(), before)
        self.assertFalse(policy.exists())
        with _recover(self.authority, self.initial, self.source, host / "new", self.key, self.keys) as restored:
            self.assertEqual(restored._read()[1], 5)
            with self.assertRaises(PermissionError):
                read(self.a, restored, self.keys["A"], "totals")

    def test_unpublished_work_and_return_of_the_old_writer(self):
        host = self.root / "sleeping"
        host.mkdir()
        staged = self.stop_at("before", 72, host)
        self.assertEqual(_decision(self.authority), self.initial)
        with self.assertRaises(ValueError):
            _recover(self.authority, self.initial, staged, self.root / "early", self.key, self.keys)
        self.assertFalse((self.root / "early").exists())
        # Replace the host while retaining exactly the same history and grants.
        takeover = (2, *self.initial[1:])
        _decision(self.authority, self.initial, takeover)
        with patch.object(generation, "restore") as restore:
            with self.assertRaisesRegex(PermissionError, "Obsolete"):
                _recover(self.authority, self.initial, self.source, self.root / "stale", self.key, self.keys)
            restore.assert_not_called()
        live = host / "live"
        with ScopedRelay(live / "history.sqlite", self.keys.copy(), live / "policy.sqlite") as old:
            # Negative control. Its two local databases agree and can serve B.
            self.assertEqual(old._read()[1], 6)
            self.assertEqual(read(self.b, old, self.keys["B"], "totals"), dict(sessions=2, scored=1))
            with patch.object(old, "query") as query:
                with self.assertRaisesRegex(PermissionError, "Obsolete"):
                    _decision(self.authority, self.initial)
                    read(self.b, old, self.keys["B"], "totals")
                query.assert_not_called()
            with self.assertRaisesRegex(PermissionError, "Obsolete"):
                _decision(self.authority, self.initial, (1, *_digests(staged)))
        self.assertEqual(_decision(self.authority), takeover)
        with _recover(self.authority, takeover, self.source, self.root / "fresh", self.key, self.keys) as relay:
            self.assertEqual(relay._read()[1], 5)
            self.b.sync(relay, self.keys["B"])
            _proof(self.b, 6)

    def test_lost_host_after_publication_and_before_reply(self):
        with TemporaryDirectory(dir=self.root) as lost:
            current = self.stop_at("after", 73, Path(lost))
        self.assertFalse(Path(lost).exists())
        accepted = _decision(self.authority)
        self.assertEqual(accepted, (1, *_digests(current)))
        self.assertNotEqual(accepted, self.initial)
        destination = self.root / "replacement"
        with self.assertRaises(ValueError):
            _recover(self.authority, accepted, self.source, destination, self.key, self.keys)
        for path in (self.authority, current / "archive", current / "policy", self.key):
            with self.subTest(lost=path.name):
                missing = path.with_suffix(".away")
                path.rename(missing)
                try:
                    error = sqlite3.OperationalError if path == self.authority else FileNotFoundError
                    with self.assertRaises(error):
                        _recover(self.authority, accepted, current, destination, self.key, self.keys)
                    self.assertFalse(path.exists())
                    self.assertFalse(destination.exists())
                finally:
                    missing.rename(path)
        takeover = (2, *accepted[1:])
        _decision(self.authority, accepted, takeover)
        with _recover(self.authority, takeover, current, destination, self.key, self.keys) as relay:
            committed = relay._read()
            self.assertEqual([event["id"] for event in committed[0][4:]], [self.move, self.clear])
            with self.assertRaises(PermissionError):
                self.a.sync(relay, self.keys["A"])
            self.b.sync(relay, self.keys["B"])
            self.assertEqual(relay._read(), committed)
            self.assertEqual(_proof(self.b, 6), json.loads((current / "proof").read_text(encoding="utf-8")))
            with self.assertRaises(PermissionError):
                read(self.a, relay, self.keys["A"], "totals")
