"""Exercise grants, object boundaries and delayed delivery over actual loopback HTTP."""

from base64 import b64decode, b64encode
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch
from uuid import uuid4

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    raise SkipTest("Install the recovery-drill extra") from exc

from hum_local import sync_http as http, sync_lab as lab
from hum_local.scoped_dashboard import decode
from hum_local.sync_conflict import _edit
from hum_local.sync_fresh_view import queued_dashboard
from hum_local.sync_permissions import populate, query
from hum_local.sync_service import Service


class HttpTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.keys = {}
        self.service = Service(self.root / "service", self.root / "authority", self.keys, create=True)
        self.gateway = http.Gateway(self.service)
        self.port = self.enterContext(http.serve(self.gateway))
        self.a = self.enterContext(lab.Client(self.root / "a", "A"))
        self.b = self.enterContext(lab.Client(self.root / "b", "B"))

    def enroll(self, client):
        code = self.gateway.invite(client.phone)
        key = http.redeem(self.port, client.phone, code)
        client.opt_in(True)
        return http.Remote(self.port, client.phone, key)

    def test_invitation_is_once_only_and_bound_to_device(self):
        invitation = self.gateway.invite("A")
        with self.assertRaises(PermissionError):
            http.redeem(self.port, "B", invitation)
        with self.assertRaises(PermissionError):
            http.redeem(self.port, "A", Fernet.generate_key())
        key = http.redeem(self.port, "A", invitation)
        self.assertTrue(key == self.keys["A"] and key != invitation)
        with self.assertRaises(PermissionError):
            http.redeem(self.port, "A", invitation)
        self.assertEqual(self.service.head().policy_revision, 1)

    def test_expired_and_replaced_invites_have_no_effect(self):
        old = self.gateway.invite("A")
        with patch("hum_local.sync_http.time.monotonic", return_value=0):
            expired = self.gateway.invite("A", lifetime=1)
        for value in (old, expired):
            with self.assertRaises(PermissionError):
                http.redeem(self.port, "A", value)
        self.assertFalse(self.keys)

    def test_lost_enrollment_requires_operator_revocation_and_same_or_narrower_scope(self):
        grant = {lab.SECOND_PERSON}
        first = self.gateway.invite("A", profiles=grant)
        old = http.redeem(self.port, "A", first)  # Do not give this reply to the client.
        with self.assertRaises(PermissionError):
            self.gateway.invite("A", profiles=grant, replace=True)
        self.service.revoke("A")
        with self.assertRaises(PermissionError):
            self.gateway.invite("A", replace=True)
        with self.assertRaises(PermissionError):
            self.gateway.invite("A")
        renewed = self.gateway.invite("A", profiles=grant, replace=True)
        new = http.redeem(self.port, "A", renewed)
        self.assertTrue(old != new)
        with self.assertRaises(PermissionError):
            query(http.Remote(self.port, "A", old).query, "A", old, "dashboard")
        self.assertFalse(decode(query(http.Remote(self.port, "A", new).query, "A", new, "dashboard")).records)

    def test_metadata_cannot_carry_inline_files_or_reference_another_device(self):
        remote, other = self.enroll(self.a), self.enroll(self.b)
        key = self.keys["A"]
        self.a.capture()
        token = self.a.request(key)
        changes = lab._decrypt(key, "request", "A", token)
        with self.assertRaises(ValueError):
            remote._request("POST", "/v1/changes", changes=changes, uploads={})
        data = lab.pair()[0]
        digest = sha256(data).hexdigest()
        uid = remote.begin(len(data), digest)
        remote.put(uid, 0, data[:32])
        with self.assertRaises(PermissionError):
            other.offset(uid)
        with self.assertRaises(ValueError):
            remote.exchange("A", token, uploads={digest: uid})
        with self.assertRaises(ValueError):
            remote.put(uid, 32, b"incorrect")
        self.assertEqual(remote.offset(uid), 32)
        head = self.service.head()
        self.assertEqual(head.revision, 0)
        with self.assertRaises(PermissionError):
            remote._request("GET", "/v1/objects/" + digest, generation=head.generation, offset=0)
        self.assertEqual(self.a.pending, 1)

    def test_retries_do_not_exhaust_the_household_upload_quota(self):
        remote = self.enroll(self.a)
        data = lab.pair()[0]
        digest = sha256(data).hexdigest()
        uid = remote.begin(len(data), digest)
        remote.put(uid, 0, data[:32])
        # One slot is enough for a resumed request, even in a fresh transport.
        with patch("hum_local.sync_upload._MAX_UPLOADS", 1):
            self.a.capture()
            key = self.keys["A"]
            token = self.a.request(key)
            remote.exchange("A", token)
            head = self.service.head()
            self.a.sync(http.Remote(self.port, "A", key), key)
        self.assertEqual(remote.offset(uid), len(data))
        self.assertEqual(self.service.head(), head)
        self.assertEqual((head.revision, self.a.pending), (1, 0))

    def test_first_exchange_detaches_files_in_both_directions(self):
        remote = self.enroll(self.a)
        self.a.capture()
        key = self.keys["A"]
        data = lab.pair()[0]
        bodies = []
        request = remote._request

        def observe(method, path, **payload):
            result = request(method, path, **payload)
            if path == "/v1/changes":
                bodies.extend((lab._encode(payload), lab._encode(result)))
            return result

        with patch.object(remote, "_request", observe):
            self.a.sync(remote, key)
        self.assertEqual(len(bodies), 2)
        for body in bodies:
            self.assertTrue(b64encode(data) not in body and b'"encoded"' not in body)
            self.assertTrue(sha256(data).hexdigest().encode() in body)

    def test_interrupted_download_retries_from_saved_offset_without_moving_cursor(self):
        remote, other = self.enroll(self.a), self.enroll(self.b)
        self.b.capture()
        self.b.sync(other, self.keys["B"])
        request, offsets = remote._request, []

        def interrupt(method, path, **payload):
            if path.startswith("/v1/objects/"):
                offsets.append(payload["offset"])
                if len(offsets) == 2:
                    raise OSError("Synthetic interruption")
            return request(method, path, **payload)

        with patch.object(remote, "_request", interrupt):
            with self.assertRaises(OSError):
                self.a.sync(remote, self.keys["A"])
            self.assertEqual(self.a._read()[1], 0)
            self.a.sync(remote, self.keys["A"])
        self.assertEqual(offsets, [0, 1024, 1024, 2048])
        self.assertTrue(self.a.snapshot() == self.b.snapshot())
        self.assertFalse(remote._partial)

    def test_changed_response_bytes_leave_cursor_and_pending_work_unchanged(self):
        remote = self.enroll(self.a)
        self.a.capture()
        request = remote._request

        def corrupt(method, path, **payload):
            result = request(method, path, **payload)
            if path.startswith("/v1/objects/") and payload["offset"] == 0:
                chunk = b64decode(result["chunk"])
                result["chunk"] = b64encode(bytes([chunk[0] ^ 1]) + chunk[1:]).decode()
            return result

        with patch.object(remote, "_request", corrupt), self.assertRaisesRegex(ValueError, "original"):
            self.a.sync(remote, self.keys["A"])
        self.assertEqual((self.a._read()[1], self.a.pending, self.service.head().revision), (0, 1, 1))
        self.a.sync(remote, self.keys["A"])
        self.assertEqual((self.a._read()[1], self.a.pending), (1, 0))

    def test_narrowing_during_download_denies_next_chunk_and_retry(self):
        remote, other = self.enroll(self.a), self.enroll(self.b)
        self.b.capture()
        self.b.sync(other, self.keys["B"])
        request = remote._request

        def narrow(method, path, **payload):
            result = request(method, path, **payload)
            if path.startswith("/v1/objects/"):
                self.service.restrict("A", {lab.PERSON})
            return result

        with patch.object(remote, "_request", narrow), self.assertRaises(PermissionError):
            self.a.sync(remote, self.keys["A"])
        self.assertFalse(remote._partial)
        self.assertEqual(self.a._read()[1], 0)
        with self.assertRaises(PermissionError):
            self.a.sync(remote, self.keys["A"])

    def test_expiry_during_publication_cannot_commit_detached_bytes(self):
        now = 123456
        with patch("hum_local.sync_upload.time.time", return_value=now) as clock:
            remote = self.enroll(self.a)
            self.a.capture()
            # Backdate the upload only so the enrollment is still current.
            clock.return_value -= 3600

            def expire(stage):
                if stage == "staged":
                    clock.return_value = now

            with patch.object(self.service, "_checkpoint", expire), self.assertRaises(PermissionError):
                self.a.sync(remote, self.keys["A"])
            self.assertEqual((self.a.pending, self.service.head().revision), (1, 0))

    def reader(self):
        populate(self.service, self.a, self.b)
        self.service.restrict("B", {lab.SECOND_PERSON})
        return http.Remote(self.port, "B", self.keys["B"])

    def ticket(self, remote):
        token = lab._encrypt(self.keys["B"], "query", "B", nonce=str(uuid4()),
                             selection={"resource": "dashboard"})
        return remote.prepare(token)

    def test_old_ticket_cannot_cancel_the_current_one_or_release_twice(self):
        remote = self.reader()
        old, new = self.ticket(remote), self.ticket(remote)
        with self.assertRaises(PermissionError):
            remote.release(old)
        self.assertIsInstance(remote.release(new), bytes)
        with self.assertRaises(PermissionError):
            remote.release(new)

    def test_queued_dashboard_invalidated_by_reassignment_with_unchanged_grant(self):
        remote = self.reader()
        before = self.service.head()
        self.assertEqual(len(decode(query(remote.query, "B", self.keys["B"], "dashboard")).records), 1)
        ticket = self.ticket(remote)
        _edit(self.a, None, "No longer assigned", False)
        self.a.sync(http.Remote(self.port, "A", self.keys["A"]), self.keys["A"])
        self.assertEqual(self.service.head().policy, before.policy)
        with self.assertRaises(PermissionError):
            remote.release(ticket)
        self.assertFalse(decode(query(remote.query, "B", self.keys["B"], "dashboard")).records)

    def test_queued_reader_refreshes_after_a_delivered_http_reply_becomes_stale(self):
        remote = self.reader()
        read = remote.query
        count = 0

        def deliver_late(phone, token):
            nonlocal count
            result = read(phone, token)
            count += 1
            if count == 1:
                _edit(self.a, None, "No longer assigned", False)
                self.a.sync(http.Remote(self.port, "A", self.keys["A"]), self.keys["A"])
            return result

        with patch.object(remote, "query", deliver_late):
            self.assertFalse(queued_dashboard(remote.query, "B", self.keys["B"]).records)
        self.assertEqual(count, 2)

    def test_restricted_reader_cannot_request_files_or_release_after_revocation(self):
        remote = self.reader()
        head = self.service.head()
        digest = sha256(lab.pair()[1]).hexdigest()
        with self.assertRaises(PermissionError):
            remote._request("GET", "/v1/objects/" + digest, generation=head.generation, offset=0)
        with self.assertRaises(PermissionError):
            query(remote.query, "B", self.keys["B"], "totals")
        ticket = self.ticket(remote)
        self.service.revoke("B")
        with self.assertRaises(PermissionError):
            remote.release(ticket)
        self.assertEqual(self.service.head().history, head.history)

    def test_wrong_route_and_replayed_reply_do_not_authorize_an_exchange(self):
        remote = self.reader()
        key = self.keys["B"]
        token = http._pack(key, "http-request", "B", "GET", "/v1/dashboard", str(uuid4()), {})
        with self.assertRaises(PermissionError):
            http.request(self.port, "POST", "/v1/changes", b"B." + token)
        fake = http._pack(key, "http-reply", "B", "GET", "/v1/dashboard", str(uuid4()),
                          {"ticket": str(uuid4())})
        with patch.object(http, "request", return_value=fake), self.assertRaises(PermissionError):
            self.ticket(remote)
