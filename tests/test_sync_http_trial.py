"""Synthetic reviewers on separate processes, using the real loopback transport."""

from contextlib import contextmanager
import json
from multiprocessing import active_children
from pathlib import Path
import sys
import tempfile
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_http_trial as trial


class LoopbackTrialTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(tempfile, "tempdir", str(self.folder)))
        self.previous = set(active_children())

    def tearDown(self):
        self.assertFalse(set(active_children()) - self.previous)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_restart_retry_conflict_resolution_and_private_export(self):
        report = trial.run()
        self.assertEqual(report["resumed_bytes"], len(trial.lab.pair()[0]) // 2)
        self.assertEqual(report["pending_before_sync"], [1, 1])
        self.assertEqual(report["missed_reply_revision"], 5)
        stages = [report[k] for k in ("baseline", "conflict", "resolved", "revoked_local")]
        self.assertEqual([r["revision"] for r in stages], [4, 6, 7, 7])
        self.assertEqual([r["pending"] for r in stages], [0, 0, 0, 1])
        self.assertEqual([r["decisions"] for r in stages], [2, 4, 5, 6])
        self.assertEqual([r["conflicts"] for r in stages], [0, 1, 0, 0])
        self.assertEqual([r["profile_counts"] for r in stages], [[1, 1], [1, 0], [1, 1], [1, 0]])
        for entry in stages:
            self.assertEqual(entry["sessions"], 2)
            self.assertEqual(entry["receipts"], 3)
            self.assertEqual(entry["motor_ms"], [500, 16000])
            self.assertEqual(entry["scores"], [8])
        for field in ("log_sha256", "view_sha256", "zip_sha256"):
            self.assertEqual(len({r[field] for r in stages}), 4)
        self.assertEqual(stages[0]["dashboard_sha256"], stages[2]["dashboard_sha256"])
        self.assertNotEqual(stages[2]["dashboard_sha256"], stages[3]["dashboard_sha256"])
        for field in ("key", "invitation", "token", "encoded", "review", "person", "port"):
            self.assertNotIn(f'"{field}":', json.dumps(report))

    def test_mismatched_export_stops_before_resolution_and_cleans_up(self):
        original = trial._peer
        actions = []

        @contextmanager
        def disagree(root, phone):
            with original(root, phone) as send:
                def step(action, *args):
                    actions.append((phone, action))
                    result = send(action, *args)
                    if (phone, action) == ("B", "conflict"):
                        result["zip_sha256"] = "different"
                    return result
                yield step

        with patch.object(trial, "_peer", disagree), self.assertRaisesRegex(ValueError, "evidence differs"):
            trial.run()
        self.assertEqual(actions[-1], ("B", "conflict"))
        self.assertNotIn(("A", "resolve"), actions)

    def test_wrong_invitation_stops_both_workers_and_discards_stores(self):
        server = trial._server

        @contextmanager
        def wrong_recipient(host, **options):
            with server(host, **options) as (port, invitations):
                yield port, {"A": invitations["B"], "B": invitations["A"]}

        with (patch.object(trial, "_server", wrong_recipient),
              self.assertRaisesRegex(ValueError, "^Reviewer A failed during enroll$")):
            trial.run()

    def test_cli_refuses_external_inputs_without_echoing_them(self):
        with patch.object(sys, "argv", ["trial", "private-input"]), patch.object(trial, "run") as run:
            with self.assertRaises(SystemExit) as stopped:
                trial.main()
        self.assertNotIn("private-input", str(stopped.exception))
        run.assert_not_called()
