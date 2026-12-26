"""Exercise independent retention roles with synthetic files on a single host."""

from hashlib import sha256
import json
from pathlib import Path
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


def _witness(archive, policy):
    return json.dumps(dict(archive_sha256=sha256(archive).hexdigest(),
                           policy_sha256=sha256(policy).hexdigest()), sort_keys=True).encode()


def _recover(paths, latest, destination, enrollments):
    """Test operator supplies a trusted pointer outside the four file roles."""
    witness = paths["witness"].read_bytes()
    if sha256(witness).digest() != latest:
        raise PermissionError("Require the independently retained latest witness")
    return generation.restore(paths["archive"].read_bytes(), paths["key"].read_bytes(),
                              paths["policy"].read_bytes(), json.loads(witness),
                              destination, enrollments.copy())


class CustodyTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.active = self.root / "replacement"
        self.a = self.enterContext(Client(self.root / "a", "A"))
        self.b = self.enterContext(Client(self.root / "b", "B"))
        with TemporaryDirectory(dir=self.root) as lost:
            original = Path(lost)
            with ScopedRelay(original / "history", {}, original / "permissions", create=True) as relay:
                ids = populate(relay, self.a, self.b)
                self.keys = relay.keys.copy()
                old_key, key = Fernet.generate_key(), Fernet.generate_key()
                old_archive = generation.seal(relay, old_key)
                old_policy = generation.policy_snapshot(relay)
                first = self.a.snapshot()["sessions"][ids[500]]["person"]
                self.move = _edit(self.a, first, "Reassign in the synthetic household", False)
                self.a.sync(relay, self.keys["A"])
                self.confirmed = _proof(self.a, 5, moved=True)
                archive = generation.seal(relay, key)
                earlier = generation.policy_snapshot(relay)
                relay.revoke("A")
                current = generation.policy_snapshot(relay)
                self.assertEqual(relay._read()[1], 5)
                self.assertNotEqual(earlier, current)
                self.files = self.retain("now", archive, key, current)
                self.older = self.retain("before", old_archive, old_key, old_policy)
                self.previous = self.retain("prior-grant", archive, key, earlier)
                self.latest = sha256(_witness(archive, current)).digest()
        self.assertFalse(original.exists())

    def retain(self, name, archive, key, policy):
        files = {}
        for role, data in dict(archive=archive, key=key, policy=policy,
                               witness=_witness(archive, policy)).items():
            folder = self.root / role
            folder.mkdir(exist_ok=True)
            files[role] = folder / name
            files[role].write_bytes(data)
        return files

    def test_unavailable_wrong_or_older_individual_inputs(self):
        # Prove the old archive and key really were a valid generation.
        with _recover(self.older, sha256(self.older["witness"].read_bytes()).digest(),
                      self.root / "control", self.keys) as prior:
            self.assertEqual(prior._read()[1], 4)
        # Each wrong input comes from another valid collection.
        with ScopedRelay(self.root / "other", {}, self.root / "grants", create=True) as unrelated:
            other_key = Fernet.generate_key()
            wrong = self.retain("other", generation.seal(unrelated, other_key), other_key,
                                generation.policy_snapshot(unrelated))
        for role, path in self.files.items():
            old = self.previous[role] if role in ("policy", "witness") else self.older[role]
            for case, substitute in (("missing", path.with_name("absent")), ("wrong", wrong[role]), ("older", old)):
                with self.subTest(role=role, case=case):
                    error = FileNotFoundError if case == "missing" else (
                        PermissionError if role in ("key", "witness") else ValueError)
                    with self.assertRaises(error):
                        _recover(self.files | {role: substitute}, self.latest, self.active, self.keys)
                    self.assertFalse(self.active.exists())

    def test_policy_and_witness_must_not_establish_their_own_freshness(self):
        stale = self.files | {k: self.previous[k] for k in ("policy", "witness")}
        earlier = sha256(stale["witness"].read_bytes()).digest()
        # Same history, key and enrollments. A stale trust decision still admits A.
        with _recover(stale, earlier, self.root / "control", self.keys) as prior:
            self.assertEqual(read(self.a, prior, self.keys["A"], "totals"), dict(sessions=2, scored=1))
        with patch.object(generation, "restore") as restore:
            for files, pointer in ((stale, self.latest), (self.files, None), (self.files, earlier)):
                with self.assertRaisesRegex(PermissionError, "latest witness"):
                    _recover(files, pointer, self.active, self.keys)
            restore.assert_not_called()
        self.assertFalse(self.active.exists())

    def test_current_inputs_preserve_denial_and_allow_survivor_to_sync(self):
        with _recover(self.files, self.latest, self.active, self.keys) as relay:
            with self.assertRaises(PermissionError):
                read(self.a, relay, self.keys["A"], "totals")
            with self.assertRaises(PermissionError):
                self.a.sync(relay, self.keys["A"])
            self.b.sync(relay, self.keys["B"])
            self.assertEqual(_proof(self.b, 5, moved=True), self.confirmed)
            _edit(self.b, None, "Clear during a synthetic review", False, [self.move])
            relay.exchange("B", self.b.request(self.keys["B"]))  # Lose the reply.
            committed = relay._read()
            self.assertEqual((committed[1], self.b.pending), (6, 1))
            self.b.sync(relay, self.keys["B"])
            self.assertEqual((relay._read(), self.b.pending), (committed, 0))
            with self.assertRaises(PermissionError):
                self.a.sync(relay, self.keys["A"])
