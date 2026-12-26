"""Recover a disposable coordinator after a grant changed without a history edit."""

from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local.sync_conflict import _disabled, _edit, _proof
from hum_local.sync_evidence import checkpoint
from hum_local.sync_lab import Client
from hum_local.sync_permissions import ScopedRelay, populate, read


def _retain(relay, schema, path):
    with closing(sqlite3.connect(path)) as out:
        relay.db.backup(out, name=schema)


def _original(root, directory):
    """Run the original coordinator in a child that exits before recovery."""
    with (Client(root / "a", "A") as a, Client(root / "b", "B") as b,
          ScopedRelay(directory / "history", {}, directory / "policy", create=True) as relay):
        ids = populate(relay, a, b)
        initial = _proof(a, 4)
        sessions = a.snapshot()["sessions"]
        first = sessions[ids[500]]["person"]
        second = sessions[ids[16000]]["person"]
        keys = dict(relay.keys)
        for client in (a, b):
            client.opt_in(False)
        move = _edit(a, first, "Assign to first person", False)
        clear = _edit(b, None, "Clear assignment", False)
        for client in (a, b):
            _disabled(client, keys[client.phone])
            _proof(client, 4, pending=True)
        a.opt_in(True)
        a.sync(relay, keys["A"])
        confirmed = checkpoint(a)
        _retain(relay, "main", root / "history")
        _retain(relay, "policy", root / "earlier")
        relay.revoke("A")
        _retain(relay, "policy", root / "current")
        # The parent retains this independent decision outside both snapshot files.
        expected = sha256((root / "current").read_bytes()).digest()
        return keys, expected, initial, confirmed, move, clear, second


def _recover(root, candidate, expected, keys):
    """Test-only operator check before starting the replacement."""
    policy = candidate.read_bytes()
    if sha256(policy).digest() != expected:
        raise PermissionError("Policy differs from the retained decision")
    # Stage exactly the checked bytes in an empty private directory.
    live = root / "replacement"
    live.mkdir()
    (live / "policy").write_bytes(policy)
    (live / "history").write_bytes((root / "history").read_bytes())
    return ScopedRelay(live / "history", dict(keys), live / "policy")


class CoordinatorLossTests(TestCase):
    def test_current_grant_must_survive_coordinator_loss(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        with TemporaryDirectory(dir=root) as lost:
            with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as original:
                retained = original.submit(_original, root, Path(lost)).result(timeout=60)
        self.assertFalse(Path(lost).exists())
        keys, expected, initial, confirmed, move, clear, second = retained
        self.assertEqual((confirmed["revision"], confirmed["pending"]), (5, 0))
        a = self.enterContext(Client(root / "a", "A"))
        b = self.enterContext(Client(root / "b", "B"))
        _disabled(b, keys["B"])
        _proof(b, 4, pending=True)

        # Negative control. Both permissions snapshots match the same history head.
        with ScopedRelay(root / "history", dict(keys), root / "earlier") as stale:
            self.assertEqual(read(a, stale, keys["A"], "totals"), dict(sessions=2, scored=1))
        with self.assertRaisesRegex(PermissionError, "retained decision"):
            self.enterContext(_recover(root, root / "earlier", expected, keys))
        self.assertFalse((root / "replacement").exists())

        with _recover(root, root / "current", expected, keys) as relay:
            # Retain both original keys so only the permission decision excludes A.
            with self.assertRaises(PermissionError):
                read(a, relay, keys["A"], "totals")
            with self.assertRaises(PermissionError):
                a.sync(relay, keys["A"])
            self.assertEqual(checkpoint(a), confirmed)
            self.assertEqual(relay._read()[:2], a._read()[:2])
            b.opt_in(True)
            upload = b.request(keys["B"])
            relay.exchange("B", upload)  # Discard the first reply.
            committed = relay._read()
            self.assertEqual(committed[1], 6)
            _proof(b, 4, pending=True)
            b.sync(relay, keys["B"])
            self.assertEqual(relay._read(), committed)
            _proof(b, 6)

            with self.assertRaisesRegex(ValueError, "active"):
                _edit(b, second, "Incomplete review", False, [clear])
            resolution = _edit(b, second, "Reviewed both changes", False, [move, clear])
            b.sync(relay, keys["B"])
            final = _proof(b, 7)
            self.assertEqual(initial["dashboard_sha256"], final["dashboard_sha256"])
            events = relay._read()
            self.assertEqual(events[:2], b._read()[:2])
            self.assertEqual([e["id"] for e in events[0][4:]], [move, clear, resolution])
            self.assertCountEqual(b.snapshot()["decisions"][resolution]["replaces"], [move, clear])
            b.sync(relay, keys["B"])
            self.assertEqual(relay._read(), events)
            self.assertEqual(_proof(b, 7), final)
            with self.assertRaises(PermissionError):
                a.sync(relay, keys["A"])
