"""Synthetic service authorization, publication races and recovery between requests."""

from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import time
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_lab as lab
from hum_local.scoped_dashboard import decode
from hum_local.sync_conflict import _edit
from hum_local.sync_permissions import populate, query
from hum_local.sync_peer import REVIEW
from hum_local.sync_service import Service
from hum_local.sync_trial import run
from hum_local.sync_upload import Uploads


class HouseholdTests(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.root, self.authority = self.base / "coordinator", self.base / "current"
        self.keys = {}
        self.service = Service(self.root, self.authority, self.keys, create=True)
        self.a = self.enterContext(lab.Client(self.base / "a", "A"))
        self.b = self.enterContext(lab.Client(self.base / "b", "B"))
        self.ids = populate(self.service, self.a, self.b)
        self.ka, self.kb = self.keys["A"], self.keys["B"]

    def restart(self, hook=None):
        return Service(self.root, self.authority, dict(self.keys), checkpoint=hook)

    def test_missing_authority_and_missing_selected_generation_never_fall_back(self):
        head = self.service.head()
        other = self.authority.rename(self.base / "offline")
        for action in (self.restart, self.service.head):
            with self.assertRaises(FileNotFoundError):
                action()
        self.assertFalse(self.authority.exists())
        other.rename(self.authority)
        policy = self.root / head.generation / "policy"
        policy.unlink()
        with self.assertRaises(PermissionError):
            self.restart()
        self.assertFalse(policy.exists())

    def test_replaying_a_pre_revocation_policy_cannot_authorize_same_history(self):
        old = self.service.head()
        self.service.revoke("B")
        current = self.service.head()
        self.assertEqual(old.history, current.history)
        self.assertNotEqual(old.policy, current.policy)
        copyfile(self.root / old.generation / "policy", self.root / current.generation / "policy")
        self.keys["B"] = self.kb
        with self.assertRaises(PermissionError):
            query(self.service.query, "B", self.kb, "totals")
        with self.assertRaises(PermissionError):
            self.restart()

    def test_stale_service_cannot_read_write_reopen_or_take_over(self):
        stale = self.restart()
        current = self.service.takeover(self.base / "successor")
        self.assertEqual(current.head().epoch, 2)
        token = self.a.request(self.ka)
        for call, args in ((stale.query, ("A", token)), (stale.exchange, ("A", token)),
                           (stale.takeover, (self.base / "third",)), (self.restart, ())):
            with self.assertRaises(PermissionError):
                call(*args)
        self.assertFalse((self.base / "third").exists())
        self.a.sync(current, self.ka)
        self.assertEqual(current.head().revision, 4)

    def test_takeover_during_restricted_read_discards_rendered_response(self):
        self.service.restrict("B", {lab.SECOND_PERSON})
        before = self.service.head()
        destination = self.base / "successor"

        def move(stage):
            self.assertEqual(stage, "rendered")
            self.service.takeover(destination)

        with self.assertRaises(PermissionError):
            query(self.restart(move).query, "B", self.kb, "dashboard")
        successor = Service(destination, self.authority, self.keys)
        after = successor.head()
        self.assertEqual((after.history, after.policy), (before.history, before.policy))
        self.assertEqual(after.epoch, before.epoch + 1)
        self.assertEqual(len(decode(query(successor.query, "B", self.kb, "dashboard")).records), 1)

    def test_takeover_cannot_overwrite_a_concurrent_revocation(self):
        before = self.service.head()
        destination = self.base / "proposed"
        keys = dict(self.keys)

        def revoke(stage):
            self.assertEqual(stage, "staged")
            self.service.revoke("B")

        with self.assertRaises(PermissionError):
            self.restart(revoke).takeover(destination)
        with self.assertRaises(PermissionError):
            Service(destination, self.authority, keys)
        surviving = Service(self.root, self.authority, keys)
        self.assertEqual(surviving.head().epoch, before.epoch)
        self.assertEqual(surviving.head().policy_revision, before.policy_revision + 1)
        with self.assertRaises(PermissionError):
            query(surviving.query, "B", self.kb, "dashboard")

    def test_no_storage_growth_on_denied_reads_writes_or_duplicate_exchanges(self):
        contents = set(self.root.iterdir())
        self.a.sync(self.service, self.ka)
        with self.assertRaises(PermissionError):
            self.service.exchange("A", self.b.request(self.kb))
        with self.assertRaises(PermissionError):
            query(self.service.query, "B", self.ka, "dashboard")
        self.assertEqual(set(self.root.iterdir()), contents)

    def test_incomplete_successor_does_not_displace_current_writer(self):
        before = self.service.head()
        for name in ("writer", "uploads.sqlite"):
            destination = self.base / ("lost-" + name)
            def lose_file(stage):
                self.assertEqual(stage, "staged")
                (destination / name).unlink()
            with self.assertRaises(FileNotFoundError):
                self.restart(lose_file).takeover(destination)
            self.assertEqual(self.service.head(), before)
            self.a.sync(self.service, self.ka)

    def test_wrong_successor_id_does_not_advance_epoch(self):
        destination = self.base / "changed"
        def change_identity(stage):
            self.assertEqual(stage, "staged")
            copyfile(self.root / "writer", destination / "writer")
        with self.assertRaises(PermissionError):
            self.restart(change_identity).takeover(destination)
        self.assertEqual(self.service.head().epoch, 1)

    def test_scope_changed_after_staging_blocks_publication(self):
        original = self.service.head()
        _edit(self.a, None, "Pending unassignment", False)
        def narrow(stage):
            self.assertEqual(stage, "staged")
            self.service.restrict("A", {lab.PERSON})
        with self.assertRaises(PermissionError):
            self.a.sync(self.restart(narrow), self.ka)
        after = self.service.head()
        self.assertEqual((after.history, after.revision), (original.history, 4))
        self.assertEqual(after.policy_revision, original.policy_revision + 1)
        self.assertEqual(self.a.pending, 1)

    def test_competing_writers_retry_without_replacing_each_other(self):
        _edit(self.a, None, "One pending edit", False)
        first = self.b.snapshot()["sessions"][self.ids[500]]["person"]
        _edit(self.b, first, "Other pending edit", False)
        def publish_other(stage):
            self.assertEqual(stage, "staged")
            self.b.sync(self.service, self.kb)
        with self.assertRaises(PermissionError):
            self.a.sync(self.restart(publish_other), self.ka)
        self.assertEqual(self.service.head().revision, 5)
        self.a.sync(self.service, self.ka)
        self.b.sync(self.service, self.kb)
        self.assertEqual(self.service.head().revision, 6)
        self.assertTrue(self.a.snapshot() == self.b.snapshot())
        self.assertEqual(self.a.snapshot()["sessions"][self.ids[16000]]["attribution"], "review")

    def test_revoked_after_publication_before_reply(self):
        _edit(self.b, None, "Withhold response", False)
        def revoke(stage):
            if stage == "published":
                self.service.revoke("B")
        with self.assertRaises(PermissionError):
            self.b.sync(self.restart(revoke), self.kb)
        self.assertEqual(self.b.pending, 1)
        self.assertEqual(self.service.head().revision, 5)
        self.a.sync(self.service, self.ka)
        self.assertEqual(self.a.snapshot()["sessions"][self.ids[16000]]["person"], None)

    def test_low_level_client_cannot_hide_an_incomplete_resolution(self):
        session = self.a.snapshot()["sessions"][self.ids[16000]]
        left, right = session["receipts"]
        first = self.a.snapshot()["sessions"][self.ids[500]]["person"]
        one = self.a.assign(left, first, REVIEW)
        self.b.assign(right, None, REVIEW)
        self.b.sync(self.service, self.kb)
        self.a.sync(self.service, self.ka)
        before = self.service.head()
        self.assertEqual(before.revision, 6)
        self.a.assign(left, None, REVIEW, replaces=[one])
        with self.assertRaisesRegex(ValueError, "active decisions"):
            self.a.sync(self.service, self.ka)
        self.assertEqual(self.service.head(), before)
        self.assertEqual(self.a.pending, 1)

    def test_earlier_queued_decision_is_visible_to_same_writer(self):
        session = self.a.snapshot()["sessions"][self.ids[16000]]
        left, right = session["receipts"]
        first = self.a.assign(left, None, REVIEW)
        self.a.assign(right, session["person"], REVIEW, replaces=[first])
        self.a.sync(self.service, self.ka)
        self.assertEqual(self.service.head().revision, 6)
        self.assertEqual(self.a.pending, 0)

    def test_restricted_view_rechecks_assignment_and_never_releases_original(self):
        self.service.restrict("B", {lab.SECOND_PERSON})
        def dashboard(service):
            return decode(query(service.query, "B", self.kb, "dashboard")).records
        self.assertEqual(len(dashboard(self.service)), 1)
        for resource in ("frame", "surfaces", "session", "export", "totals", "sessions"):
            fields = {"session": self.ids[16000]} if resource in ("frame", "surfaces", "session") else {}
            with self.assertRaises(PermissionError):
                query(self.service.query, "B", self.kb, resource, **fields)
        def change(stage):
            self.assertEqual(stage, "rendered")
            _edit(self.a, None, "No longer visible", False)
            self.a.sync(self.service, self.ka)
        before = self.service.head()
        with self.assertRaises(PermissionError):
            dashboard(self.restart(change))
        self.assertEqual(self.service.head().policy, before.policy)
        self.assertFalse(dashboard(self.service))

    def test_interrupted_upload_denies_other_phone_and_narrowed_or_replaced_key(self):
        data = self.b.request(self.kb)
        uid = self.service.begin("B", self.kb, len(data), sha256(data).hexdigest())
        self.service.put("B", self.kb, uid, 0, data[:10])
        with self.assertRaises(PermissionError):
            self.service.offset("A", self.ka, uid)
        with self.assertRaises(ValueError):
            self.restart().complete("B", self.kb, uid)
        self.service.restrict("B", {lab.PERSON})
        for action, args in ((self.service.put, (10, data[10:])), (self.service.offset, ()),
                             (self.service.complete, ())):
            with self.assertRaises(PermissionError):
                action("B", self.kb, uid, *args)
        self.service.revoke("B")
        with self.assertRaises(PermissionError):
            self.service.reenroll("B", household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                                  expires=int(time.time()) + 600)
        new = self.service.reenroll("B", household=lab.HOUSEHOLD, profiles={lab.PERSON},
                                    expires=int(time.time()) + 600)
        self.assertEqual(len(decode(query(self.service.query, "B", new, "dashboard")).records), 1)
        with self.assertRaises(PermissionError):
            query(self.service.query, "B", self.kb, "dashboard")

    def test_expiry_during_staging_rolls_back_offset(self):
        data = self.a.request(self.ka)
        uid = self.service.begin("A", self.ka, len(data), sha256(data).hexdigest())
        original = Uploads._lookup
        now = time.time()
        with patch("hum_local.sync_lab.time.time", return_value=now) as clock:
            def delayed(*args):
                found = original(*args)
                clock.return_value = now + 3600
                return found
            with patch.object(Uploads, "_lookup", staticmethod(delayed)):
                with self.assertRaises(PermissionError):
                    self.service.put("A", self.ka, uid, 0, data[:10])
        self.assertEqual(self.service.offset("A", self.ka, uid), 0)

    def test_upload_expires_before_publication_while_grant_is_current(self):
        before = self.service.head()
        _edit(self.a, None, "Unconfirmed correction", False)
        data = self.a.request(self.ka)
        now = int(time.time())
        with patch("hum_local.sync_upload.time.time", return_value=now - 3600) as clock:
            uid = self.service.begin("A", self.ka, len(data), sha256(data).hexdigest())
            self.service.put("A", self.ka, uid, 0, data)
            def expire(stage):
                self.assertEqual(stage, "staged")
                clock.return_value = now
            with self.assertRaises(PermissionError):
                self.restart(expire).complete("A", self.ka, uid)
        self.assertEqual(self.service.head(), before)
        self.assertEqual(self.a.pending, 1)
        self.a.sync(self.service, self.ka)
        self.assertEqual(self.service.head().revision, 5)


class ServiceTrialTests(TestCase):
    def test_replacement_and_review(self):
        report = run(recovery=False, restricted=False, service=True)
        trial = report["service"]
        self.assertEqual(report["host"], report["peer"])
        self.assertEqual(trial["epoch"], 2)
        self.assertEqual(trial["policy_revision"], 2)
        self.assertTrue(trial["upload_resumed"] and trial["stale_writer_denied"])
        self.assertEqual(trial["missed_reply_revision"], 5)
        self.assertEqual(trial["delivery"], dict(visible=[1, 1, 0], cleared=2, epoch=3, revision=8,
                                                pending_before=1, pending_after=0,
                                                backup_before="verified", backup_after="stale"))
        for stage, revision, counts in (("baseline", 4, [1, 1]), ("conflict", 6, [1, 0]),
                                        ("resolved", 7, [1, 1])):
            self.assertEqual(trial[stage]["revision"], revision)
            self.assertEqual(trial[stage]["pending"], 0)
            self.assertEqual(trial[stage]["profile_counts"], counts)
        self.assertEqual(trial["resolved"]["dashboard_sha256"], trial["baseline"]["dashboard_sha256"])
