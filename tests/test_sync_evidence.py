from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography.fernet
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_lab as lab
from hum_local.consolidation import HistoryStore
from hum_local.sync_evidence import checkpoint


REVIEW = dict(by="fixture operator", at="2026-12-26T00:00:00Z", reason="Test")


class CheckpointTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.a = self.enterContext(lab.Client(self.root / "a", "A"))
        self.b = self.enterContext(lab.Client(self.root / "b", "B"))
        self.a.capture()
        self.b.capture()

    def test_pending_captures_match_independent_exports(self):
        for client, motor, scores, state in ((self.a, [16000], [], None),
                                            (self.b, [500, 16000], [8], "unknown")):
            source = self.root / (client.phone + ".sqlite")
            archive = source.with_suffix(".zip")
            client.materialize(source)
            with HistoryStore(source, read_only=True) as store:
                canonical = json.dumps(store.snapshot(), sort_keys=True, separators=(",", ":"))
                store.export(archive)
            expected = dict(revision=0, pending=1, sessions=len(motor), receipts=len(motor),
                            decisions=0, candidates=0, conflicts=0, scores=scores, motor_ms=motor,
                            attribution=state, view_sha256=sha256(canonical.encode()).hexdigest(),
                            zip_sha256=sha256(archive.read_bytes()).hexdigest(),
                            log_sha256=lab._prefix(client._read()[0]))
            self.assertEqual(json.loads(json.dumps(checkpoint(client))), expected)

    def test_clients_agree_before_match_during_conflict_and_after_resolution(self):
        keys = {}
        relay = self.enterContext(lab.Relay(self.root / "relay", keys))
        for client in (self.a, self.b):
            relay.enroll(client.phone, household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                         expires=int(time.time()) + 600)
            client.opt_in(True)

        def exchange():
            for client in (self.a, self.b, self.a):
                client.sync(relay, keys[client.phone])
            result = checkpoint(self.a)
            self.assertEqual(result, checkpoint(self.b))
            self.assertEqual(result["pending"], 0)
            return result

        before = exchange()
        self.assertEqual((before["revision"], before["sessions"], before["candidates"]), (2, 3, 1))
        aliases = {v["installation"]: k for k, v in self.a.snapshot()["brushes"].items()}
        self.a.match(aliases["B"], aliases["A"], REVIEW)
        self.assertEqual(exchange()["attribution"], "assigned")
        shared, = (s for s in self.a.snapshot()["sessions"].values() if s["scores"])
        left, right = shared["receipts"]
        edits = [self.a.assign(left, shared["person"], REVIEW), self.b.assign(right, None, REVIEW)]
        conflict = exchange()
        self.assertEqual((conflict["conflicts"], conflict["attribution"]), (1, "review"))
        self.a.assign(left, shared["person"], REVIEW, replaces=edits)
        pending = checkpoint(self.a)
        self.assertEqual((pending["revision"], pending["pending"]), (5, 1))
        final = exchange()
        self.assertEqual(final, dict(pending, revision=6, pending=0))
        self.assertEqual((final["decisions"], final["conflicts"], final["attribution"]),
                         (4, 0, "assigned"))

    def test_rejects_changed_view_or_portable_bytes(self):
        with patch.object(self.a, "materialize", self.b.materialize):
            with self.assertRaisesRegex(ValueError, "client view"):
                checkpoint(self.a)
        with patch("hum_local.sync_evidence.bundle_bytes", side_effect=[b"before", b"after"]):
            with self.assertRaisesRegex(ValueError, "portable ZIP"):
                checkpoint(self.a)
