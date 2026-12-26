from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the recovery-drill extra") from exc

from hum_local import sync_transfer as drill
from hum_local.sync_peer import write_line
from hum_local.sync_trial import channel


class ReplacementTests(TestCase):
    def test_requested_dashboard_inspection_precedes_enrollment(self):
        steps = []

        @contextmanager
        def missing_window():
            with channel() as send:
                def track(**message):
                    steps.append(message["action"])
                    if message["action"] == "inspect":
                        return {"status": "unavailable"}
                    return send(**message)
                yield track

        with self.assertRaisesRegex(ValueError, "inspection failed"):
            drill.transfer(missing_window, gui=True)
        self.assertEqual(steps, ["recover", "release", "inspect"])

    def test_peer_restores_before_enrollment_then_synchronizes_twice(self):
        steps = []

        @contextmanager
        def connect():
            with channel() as send:
                def track(**message):
                    steps.append((message["action"], sorted(set(message) - {"action"})))
                    return send(**message)
                yield track

        report = drill.transfer(connect)
        self.assertEqual(steps, [("recover", ["archive"]), ("release", ["recovery"]),
                                 ("enable", ["enrollment"]), ("accept", ["token"]),
                                 ("retry", []), ("accept", ["token"])])
        before = report["restored"]
        self.assertIs(report["restored_sharing"], False)
        self.assertTrue(report["old_request_denied"])
        self.assertEqual([before["revision"], before["pending"], before["conflicts"]], [4, 2, 1])
        self.assertEqual([before["sessions"], before["receipts"], before["decisions"]], [2, 3, 4])
        self.assertEqual([before["scores"], before["estimated_zones"]], [[8], 16])
        self.assertEqual(report["confirmed"], dict(before, revision=6, pending=0))
        for name in ("dashboard_sha256", "log_sha256", "view_sha256", "zip_sha256"):
            self.assertRegex(before[name], "^[0-9a-f]{64}$")
        for field in ("token", "archive", "recovery", "enrollment", "reason", "encoded", "people"):
            self.assertNotIn(f'"{field}"', json.dumps(report))

    @contextmanager
    def staging_only(self):
        def send(**message):
            self.assertEqual(message["action"], "recover", "Unexpected secret release")
            self.assertEqual(set(message), {"action", "archive"})
            data = b64decode(message["archive"], validate=True)
            return dict(archive_sha256=sha256(data).hexdigest())
        yield send

    def test_bad_archive_acknowledgement_prevents_replacement(self):
        @contextmanager
        def mismatch():
            yield lambda **message: {"archive_sha256": "wrong"}

        with (patch.object(drill.ScopedRelay, "reenroll") as replace,
              self.assertRaisesRegex(ValueError, "archive differs")):
            drill.transfer(mismatch)
        self.assertFalse(replace.called)

    def test_access_narrowed_before_key_delivery_blocks_release(self):
        provision = drill.ScopedRelay.provision

        def narrow(relay, *args):
            provision(relay, *args)
            relay.restrict("B", {drill.lab.PERSON})

        with (patch.object(drill.ScopedRelay, "provision", narrow),
              self.assertRaises(PermissionError)):
            drill.transfer(self.staging_only)

    def test_disagreement_on_restored_dashboard_stops_before_enrollment(self):
        steps = []
        # Give the worker a different root. The driver's cleanup must not hide
        # a stranded archive or plaintext database after a refused checkpoint.
        scratch = self.enterContext(TemporaryDirectory())
        command = [sys.executable, "-B", "-c",
                   "import os,sys; os.environ.update(dict.fromkeys("
                   "['HUM_SYNC_TMP','TMPDIR','TMP','TEMP'], sys.argv[1])); "
                   "from hum_local.sync_trial import serve; serve(sys.stdin.buffer, sys.stdout.buffer)", scratch]

        @contextmanager
        def mismatch():
            with channel(command) as send:
                def track(**message):
                    steps.append(message["action"])
                    result = send(**message)
                    if message["action"] == "release":
                        result["proof"]["dashboard_sha256"] = "wrong"
                    return result
                yield track

        with self.assertRaisesRegex(ValueError, "Offline restore"):
            drill.transfer(mismatch)
        self.assertEqual(steps, ["recover", "release"])
        self.assertEqual(list(Path(scratch).iterdir()), [])

    def test_grant_update_cannot_interleave_with_key_delivery(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        policy = root / "policy"
        relay = self.enterContext(drill.ScopedRelay(root / "relay", {}, policy, create=True))
        fresh = relay.enroll("B", household=drill.lab.HOUSEHOLD, profiles=drill.lab.PROFILES,
                             expires=4102444800)
        operator = sqlite3.connect(policy, timeout=0)
        self.addCleanup(operator.close)

        def deliver(**fields):
            with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                operator.execute("BEGIN IMMEDIATE")
            return fields["action"]

        self.assertEqual(drill._release(relay, fresh, deliver, action="release"), "release")
        operator.execute("BEGIN IMMEDIATE")
        operator.rollback()
        relay.restrict("B", {drill.lab.PERSON})
        with self.assertRaises(PermissionError):
            drill._release(relay, fresh, deliver, action="enable")

    def test_peer_rejects_paths_and_out_of_order_enrollment(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            start = dict(action="recover", archive="YWJj")
            with self.assertRaises(ValueError):
                drill.receive(dict(start, path="unexpected"), root, BytesIO(), BytesIO())
            self.assertFalse(list(root.iterdir()))
            reader = BytesIO()
            write_line(reader, dict(action="enable", enrollment="invalid"))
            reader.seek(0)
            with self.assertRaises(ValueError):
                drill.receive(start, root, reader, BytesIO())
            self.assertEqual([p.name for p in root.iterdir()], ["sealed"])
