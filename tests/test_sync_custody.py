"""Recover synthetic history with separate archive, permission and key custodians."""

from contextlib import contextmanager
import re
from unittest import SkipTest, TestCase

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_custody as drill
from hum_local.sync_peer import environment
from hum_local.sync_trial import channel, run


class SeparateCustodyTests(TestCase):
    def test_only_current_inputs_allow_recovery_and_one_retry(self):
        report = run(recovery=False, restricted=False, custody=True)
        # Restrict the entire public report without printing unexpected material on failure.
        self.assertTrue(report.keys() == {"host", "peer", "custody"})
        self.assertTrue(report["host"] == report["peer"] == environment())
        trial = report["custody"]
        self.assertTrue(trial.keys() == {
            "gui", "old_coordinator_removed", "revoked_denied", "missed_reply_revision",
            "archive_sha256", "refused", "baseline", "saved", "restored", "conflict", "resolved",
        })
        self.assertTrue(trial["gui"] is False)
        self.assertTrue(trial["old_coordinator_removed"] is True)
        self.assertTrue(trial["revoked_denied"] is True)
        self.assertTrue(trial["missed_reply_revision"] == 6)
        self.assertTrue(re.fullmatch("[0-9a-f]{64}", trial["archive_sha256"]))
        self.assertTrue(trial["refused"] == {
            "missing_archive": "missing",
            "missing_permission": "missing",
            "missing_key": "missing",
            "older_archive": "digest",
            "older_permission": "digest",
            "older_key": "decryption",
            "wrong_enrollment": "enrollment",
            "permission_rollback": "disagreement",
            "majority_rollback": "disagreement",
        })

        hashes = {"log_sha256", "zip_sha256", "view_sha256", "dashboard_sha256"}
        for name, revision, counts, attribution in (
            ("baseline", 4, [1, 1], "assigned"),
            ("saved", 5, [2, 0], "assigned"),
            ("restored", 5, [2, 0], "assigned"),
            ("conflict", 6, [1, 0], "review"),
            ("resolved", 7, [1, 1], "assigned"),
        ):
            with self.subTest(stage=name):
                proof = trial[name]
                expected = dict(revision=revision, pending=0, profile_counts=counts, attribution=attribution,
                                conflicts=int(name == "conflict"), decisions=revision - 2, candidates=0,
                                sessions=2, receipts=3, motor_ms=[500, 16000], scores=[8])
                self.assertTrue(proof.keys() == expected.keys() | hashes)
                for field, value in expected.items():
                    self.assertTrue(proof[field] == value, field)
                for field in hashes:
                    self.assertTrue(re.fullmatch("[0-9a-f]{64}", proof[field]), field)
        self.assertTrue(trial["saved"] == trial["restored"])
        self.assertTrue(trial["baseline"]["dashboard_sha256"] == trial["resolved"]["dashboard_sha256"])
        for field in hashes - {"dashboard_sha256"}:
            self.assertEqual(len({trial[s][field] for s in ("baseline", "saved", "conflict", "resolved")}), 4)

    def test_bad_deposit_acknowledgement_stops_trial(self):
        self._reject_bad_reply("deposit", "digest")

    def test_dashboard_disagreement_stops_before_resolution(self):
        self._reject_bad_reply("accept", "dashboard_sha256")

    def test_false_ready_instead_of_refusal_stops_trial(self):
        self._reject_bad_reply("check")

    def test_different_archive_receipt_stops_before_unlock(self):
        self._reject_bad_reply("check", "archive_sha256")

    def _reject_bad_reply(self, action, field=None):
        changed = False

        @contextmanager
        def connect():
            with channel() as send:
                def intercept(**message):
                    nonlocal changed
                    if changed:
                        self.assertTrue(message["action"] == "retire", "Continued after a mismatched reply")
                    reply = send(**message)
                    if message["action"] != action or (action == "accept" and reply["revision"] != 6):
                        return reply
                    if action == "check" and field:
                        if reply["status"] != "ready":
                            return reply
                        reply["witness"][field] = "0" * 64
                        changed = True
                        return reply
                    if action == "check":
                        if reply["status"] != "refused":
                            return reply
                        changed = True
                        return {"status": "ready"}
                    value = reply[field]
                    reply[field] = ("1" if value[0] == "0" else "0") + value[1:]
                    changed = True
                    return reply
                yield intercept

        with self.assertRaises(ValueError):
            drill.trial(connect, gui=False)
        self.assertTrue(changed, "Trial stopped before the altered reply")
