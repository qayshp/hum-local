"""Use two real processes with invented histories and no network or display."""

from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_conflict as drill
from hum_local.sync_trial import channel, run


class OfflineConflictTests(TestCase):
    def test_offline_edits_reopen_retry_and_resolve(self):
        report = run(restricted=False, recovery=False, conflict=True)
        self.assertEqual(report["host"], report["peer"])
        trial = report["conflict"]
        self.assertEqual(trial["pending_before_sync"], [1, 1])
        self.assertEqual(trial["missed_reply_revision"], 5)
        stages = [trial[k] for k in ("baseline", "conflict", "resolved")]
        self.assertEqual([r["revision"] for r in stages], [4, 6, 7])
        self.assertEqual([r["profile_counts"] for r in stages], [[1, 1], [1, 0], [1, 1]])
        self.assertEqual([r["attribution"] for r in stages], ["assigned", "review", "assigned"])
        self.assertEqual([r["decisions"] for r in stages], [2, 4, 5])
        for stage in stages:
            self.assertEqual(stage["pending"], 0)
            self.assertEqual(stage["receipts"], 3)
            self.assertEqual(stage["sessions"], 2)
            self.assertEqual(stage["scores"], [8])
        for digest in ("log_sha256", "view_sha256", "zip_sha256"):
            self.assertEqual(len({r[digest] for r in stages}), 3)
        for field in ("key", "token", "reviewer", "reason", "encoded", "names", "person"):
            self.assertNotIn(f'"{field}"', json.dumps(report))

    def test_divergent_conflict_checkpoint_stops_before_resolution(self):
        steps = []

        @contextmanager
        def connect():
            with channel() as send:
                def disagree(**message):
                    steps.append(message["action"])
                    response = send(**message)
                    if response.get("revision") == 6:
                        response["zip_sha256"] = "mismatch"
                    return response
                yield disagree

        with self.assertRaisesRegex(ValueError, "evidence differs"):
            drill.trial(connect)
        self.assertEqual(steps, ["conflict", "accept", "offline", "enable", "retry", "accept"])

    def test_worker_rejects_unexpected_fields_before_creating_a_journal(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for extra in (dict(gui=1), dict(gui=False, path="external"), dict(gui=False, person="other")):
                with self.assertRaises(ValueError):
                    drill.receive(dict(action="conflict", key="", **extra), root, BytesIO(), BytesIO())
            self.assertFalse(list(root.iterdir()))
