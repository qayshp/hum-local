"""Lose the synthetic coordinator while a second reviewer has a pending edit."""

from contextlib import contextmanager
import json
import re
from unittest import SkipTest, TestCase

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_coordinator as drill
from hum_local.sync_trial import channel, run


class LostCoordinatorTests(TestCase):
    def test_replacement_recovers_current_grants_and_reconciles_one_retry(self):
        report = run(recovery=False, restricted=False, coordinator=True)
        self.assertEqual(report["host"], report["peer"])
        trial = report["coordinator"]
        self.assertIs(trial["old_coordinator_removed"], True)
        self.assertIs(trial["stale_policy_denied"], True)
        self.assertIs(trial["revoked_denied"], True)
        self.assertEqual(trial["missed_reply_revision"], 6)
        self.assertEqual(trial["saved"], trial["restored"])
        self.assertEqual(trial["baseline"]["dashboard_sha256"], trial["resolved"]["dashboard_sha256"])
        for name, revision, counts, attribution in (
            ("baseline", 4, [1, 1], "assigned"),
            ("saved", 5, [2, 0], "assigned"),
            ("restored", 5, [2, 0], "assigned"),
            ("conflict", 6, [1, 0], "review"),
            ("resolved", 7, [1, 1], "assigned"),
        ):
            with self.subTest(stage=name):
                proof = trial[name]
                self.assertEqual(proof["revision"], revision)
                self.assertEqual(proof["pending"], 0)
                self.assertEqual(proof["profile_counts"], counts)
                self.assertEqual(proof["attribution"], attribution)
                self.assertEqual(proof["conflicts"], int(name == "conflict"))
                self.assertEqual(proof["decisions"], revision - 2)
                self.assertEqual(proof["sessions"], 2)
                self.assertEqual(proof["receipts"], 3)
                self.assertEqual(proof["motor_ms"], [500, 16000])
                self.assertEqual(proof["scores"], [8])
                for field in ("log_sha256", "zip_sha256", "view_sha256", "dashboard_sha256"):
                    self.assertRegex(proof[field], "^[0-9a-f]{64}$")
        # Restoring the original attribution must preserve both corrections in the history.
        for field in ("log_sha256", "zip_sha256", "view_sha256"):
            self.assertEqual(len({trial[s][field] for s in ("baseline", "saved", "conflict", "resolved")}), 4)

        encoded = json.dumps(report)
        for field in ("key", "keys", "token", "archive", "policy", "recovery", "enrollment",
                      "encoded", "id", "phone", "person", "people", "reviewer", "reason", "names"):
            self.assertFalse(f'"{field}"' in encoded, f"Unexpected {field} in report")
        self.assertFalse(re.search(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", encoded, re.I),
                         "Unexpected identifier in report")

    def test_bad_archive_acknowledgement_stops_trial(self):
        self._reject_bad_reply("retain", "archive_sha256")

    def test_different_policy_witness_stops_trial(self):
        self._reject_bad_reply("witness", "policy_sha256")

    def test_dashboard_disagreement_stops_before_resolution(self):
        self._reject_bad_reply("accept", "dashboard_sha256")

    def test_false_denial_from_a_damaged_historical_control_fails(self):
        for name in ("A", "probe", "earlier"):
            with self.subTest(name=name):
                self._reject_bad_reply("recover", name)

    def _reject_bad_reply(self, action, field):
        changed = False

        @contextmanager
        def connect():
            with channel() as send:
                def intercept(**message):
                    nonlocal changed
                    if changed:
                        # The replacement must fetch the independent decision before
                        # validating the retrieved files. No B exchange may follow.
                        self.assertEqual((action, message["action"]), ("recover", "witness"))
                    reply = send(**message)
                    if message["action"] != action or (action == "accept" and reply["revision"] != 6):
                        return reply
                    if action == "recover":
                        reply[field] = reply["B"] if field == "A" else ""
                    else:
                        # Return a well-formed digest for different content.
                        value = reply[field]
                        reply[field] = ("1" if value[0] == "0" else "0") + value[1:]
                    changed = True
                    return reply
                yield intercept

        with self.assertRaises((ValueError, EOFError, PermissionError)):
            drill.trial(connect)
        self.assertTrue(changed, "Trial stopped before the altered reply")
