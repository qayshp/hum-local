"""Recover a synthetic offline correction and reconcile it in two local processes."""

from base64 import b64decode, b64encode
from contextlib import contextmanager
import json
import re
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_loss as drill
from hum_local.sync_lab import PERSON
from hum_local.sync_permissions import ScopedRelay
from hum_local.sync_trial import channel, run


class LostClientTests(TestCase):
    def test_restored_edit_conflicts_once_then_both_clients_agree(self):
        report = run(recovery=False, restricted=False, loss=True)
        self.assertEqual(report["host"], report["peer"])
        trial = report["loss"]
        self.assertIs(trial["restored_sharing"], False)
        self.assertIs(trial["old_request_denied"], True)
        self.assertEqual(trial["missed_reply_revision"], 6)
        self.assertRegex(trial["archive_sha256"], "^[0-9a-f]{64}$")
        self.assertEqual(trial["backed_up"], trial["restored"])
        self.assertEqual(trial["baseline"]["dashboard_sha256"], trial["resolved"]["dashboard_sha256"])
        self.assertNotEqual(trial["baseline"]["log_sha256"], trial["resolved"]["log_sha256"])
        for name, revision, pending, counts, attribution in (
            ("baseline", 4, 0, [1, 1], "assigned"),
            ("backed_up", 4, 1, [2, 0], "assigned"),
            ("restored", 4, 1, [2, 0], "assigned"),
            ("conflict", 6, 0, [1, 0], "review"),
            ("resolved", 7, 0, [1, 1], "assigned"),
        ):
            with self.subTest(stage=name):
                proof = trial[name]
                self.assertEqual(proof["revision"], revision)
                self.assertEqual(proof["pending"], pending)
                self.assertEqual(proof["profile_counts"], counts)
                self.assertEqual(proof["attribution"], attribution)
                self.assertEqual(proof["conflicts"], int(name == "conflict"))
                self.assertEqual(proof["decisions"], revision + pending - 2)
                self.assertEqual(proof["sessions"], 2)
                self.assertEqual(proof["receipts"], 3)
                self.assertEqual(proof["motor_ms"], [500, 16000])
                self.assertEqual(proof["scores"], [8])
                for key in ("dashboard_sha256", "log_sha256", "view_sha256", "zip_sha256"):
                    self.assertRegex(proof[key], "^[0-9a-f]{64}$")

        encoded = json.dumps(report)
        for field in ("key", "token", "archive", "recovery", "enrollment", "encoded",
                      "id", "phone", "person", "people", "reviewer", "reason", "names"):
            self.assertFalse(f'"{field}"' in encoded, f"Unexpected {field} in report")
        self.assertFalse(re.search(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", encoded, re.I),
                         "Unexpected identifier in report")

    def test_bad_archive_acknowledgement_stops_trial(self):
        self._reject_bad_reply("stage", "archive_sha256")

    def test_changed_archive_on_retrieval_stops_trial(self):
        with patch.object(ScopedRelay, "provision", side_effect=AssertionError("Used a changed archive")):
            self._reject_bad_reply("retrieve", "archive")

    def test_dashboard_disagreement_stops_before_resolution(self):
        self._reject_bad_reply("accept", "dashboard_sha256")

    def _reject_bad_reply(self, action, field):
        changed = False

        @contextmanager
        def connect():
            with channel() as send:
                def intercept(**message):
                    nonlocal changed
                    self.assertFalse(changed, "Continued after a mismatched reply")
                    reply = send(**message)
                    if message["action"] != action or (action == "accept" and reply["revision"] != 6):
                        return reply
                    value = reply[field]
                    if field == "archive":
                        # Keep the encoding and length valid so the content check must catch it.
                        data = bytearray(b64decode(value, validate=True))
                        data[len(data) // 2] ^= 1
                        reply[field] = b64encode(data).decode("ascii")
                    else:
                        reply[field] = ("1" if value[0] == "0" else "0") + value[1:]
                    changed = True
                    return reply
                yield intercept

        with self.assertRaises(ValueError):
            drill.trial(connect)
        self.assertTrue(changed, "Trial stopped before the altered reply")

    def test_narrowed_replacement_grant_prevents_provisioning(self):
        reenroll = ScopedRelay.reenroll

        def narrow(relay, phone, **grant):
            fresh = reenroll(relay, phone, **grant)
            relay.restrict(phone, {PERSON})
            return fresh

        with (patch.object(ScopedRelay, "reenroll", narrow),
              self.assertRaisesRegex(PermissionError, "Full current access required")):
            drill.trial(channel)
