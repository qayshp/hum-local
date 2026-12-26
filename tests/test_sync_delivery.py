"""An authorized dashboard row can move between rendering and release."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_lab as lab
from hum_local.sync_conflict import _edit
from hum_local.sync_permissions import populate, query
from hum_local.sync_reader import _report
from hum_local.sync_service import Service
from hum_local.sync_status import ClientStatus
from hum_local.sync_trial import channel


class RestrictedDeliveryTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.store, self.authority = root / "service", root / "current"
        self.service = Service(self.store, self.authority, {}, create=True)
        self.db = root / "a"
        self.a = self.enterContext(lab.Client(self.db, "A"))
        b = self.enterContext(lab.Client(root / "b", "B"))
        ids = populate(self.service, self.a, b)
        self.service.restrict("B", {lab.SECOND_PERSON})
        self.key = self.service.keys["B"]
        sessions = self.a.snapshot()["sessions"]
        self.first = sessions[ids[500]]["person"]
        self.second = sessions[ids[16000]]["person"]
        self.status = ClientStatus(persistent=True)

    def move(self, person, replaces=()):
        change = _edit(self.a, person, "Synthetic reassignment", False, replaces)
        self.status.sync(self.a, self.service, self.service.keys["A"])
        return change

    def during_render(self, change):
        def hook(stage):
            self.assertEqual(stage, "rendered")
            change()
        return Service(self.store, self.authority, dict(self.service.keys), checkpoint=hook)

    def dashboard(self, service):
        return query(service.query, "B", self.key, "dashboard")

    def test_separate_reader_clears_its_view_before_refetch_after_reassignment(self):
        before = self.service.head()
        with channel() as send:
            def respond(request):
                token = self.service.query("B", request["query"].encode("ascii"))
                return send(reply=token.decode("ascii"))

            request = send(action="restricted", key=self.key.decode("ascii"), gui=False)
            visible = respond(request)
            self.assertEqual(visible, _report(self.dashboard(self.service)))
            self.assertEqual((visible["sessions"], visible["measured"]), (1, 1))
            raced = self.during_render(lambda: self.move(self.first))
            request = send(action="refresh")
            with self.assertRaises(PermissionError):
                raced.query("B", request["query"].encode("ascii"))
            self.assertEqual(send(denied=True), {"unavailable": True})
            empty = respond(send(action="refresh"))
            self.assertEqual(empty, _report(dict(version=1, records=[])))
            self.assertEqual(send(action="end"), {"status": "ended"})
        after = self.service.head()
        self.assertEqual((before.revision, after.revision), (4, 5))
        self.assertEqual(before.policy_revision, after.policy_revision)
        self.assertEqual(before.policy, after.policy)
        with lab.Client(self.db, "A") as reopened:
            text = ClientStatus(persistent=True).describe(reopened)
            self.assertIn("Pending 0", text)
            self.assertNotIn("Last sync unknown", text)

    def test_move_away_and_back_does_not_authorize_an_earlier_render(self):
        before = self.dashboard(self.service)

        def round_trip():
            edit = self.move(self.first)
            self.assertEqual(self.dashboard(self.service), dict(version=1, records=[]))
            self.move(self.second, [edit])

        with self.assertRaises(PermissionError):
            self.dashboard(self.during_render(round_trip))
        self.assertEqual(self.service.head().revision, 6)
        self.assertTrue(self.dashboard(self.service) == before)

    def test_unchanged_history_cannot_authorize_delivery_after_revocation(self):
        before = self.service.head()
        with self.assertRaises(PermissionError):
            self.dashboard(self.during_render(lambda: self.service.revoke("B")))
        after = self.service.head()
        self.assertEqual(after.history, before.history)
        self.assertEqual(after.policy_revision, before.policy_revision + 1)

    def test_grant_expires_during_render_without_a_new_generation(self):
        baseline = self.service.head()
        initial = lab.time.time()
        with patch.object(lab.time, "time", return_value=initial) as clock:
            with self.assertRaises(PermissionError):
                self.dashboard(self.during_render(lambda: setattr(clock, "return_value", initial + 601)))
            self.assertEqual(clock.return_value, initial + 601)
        self.assertEqual(self.service.head(), baseline)
