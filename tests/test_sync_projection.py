from base64 import b64decode
import json
from unittest import SkipTest, TestCase
from uuid import uuid4

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_lab as lab
from hum_local.consolidation_bundle import bundle_bytes
from hum_local.consolidation_demo import CLASSIC
from hum_local.sync_projection import select


FIRST = frozenset({lab.PERSON})
SECOND = frozenset({lab.SECOND_PERSON})
REVIEW = dict(by="fixture reviewer", at="2026-12-26T00:00:00Z", reason="Synthetic review")


class ProjectionTests(TestCase):
    def setUp(self):
        self.events = [dict(id=str(uuid4()), phone=p, sequence=1, base=0, action="capture",
                            body=lab._capture(p)) for p in ("A", "B")]
        before = lab._replay(self.events)[2]
        brushes = {b["installation"]: k for k, b in before["brushes"].items()}
        self.change("match", alias=brushes["B"], target=brushes["A"])
        view = lab._replay(self.events)[2]
        self.people = {p["local_id"]: k for k, p in view["people"].items()}
        self.shared, = (k for k, s in view["sessions"].items() if s["scores"])
        self.other, = (k for k in view["sessions"] if k != self.shared)
        self.left, self.right = view["sessions"][self.shared]["receipts"]
        self.single, = view["sessions"][self.other]["receipts"]

    def change(self, action, **body):
        # After both captures, A authors each review against the entire prefix.
        key = str(uuid4())
        self.events.append(dict(id=key, phone="A", sequence=len(self.events), base=len(self.events),
                                action=action, body=dict(review=REVIEW, **body)))
        return key

    def denied(self, profiles, **request):
        with self.subTest(request=request), self.assertRaises(PermissionError) as caught:
            select(self.events, profiles, **request)
        self.assertEqual(caught.exception.args, ("Unavailable",))

    def test_duplicate_before_matching_and_unknown_owner_are_withheld(self):
        self.assertEqual(select(self.events[:1], SECOND, resource="totals"),
                         dict(sessions=1, scored=0))
        for profiles in (FIRST, SECOND):
            self.assertEqual(select(self.events[:2], profiles, resource="sessions"), dict(sessions=[]))
            self.assertEqual(select(self.events[:2], profiles, resource="totals"),
                             dict(sessions=0, scored=0))
            with self.assertRaises(PermissionError):
                select(self.events[:2], profiles, resource="frame", session=self.shared)
            self.denied(profiles, resource="frame", session=self.other)
        self.assertEqual(select(self.events, lab.PROFILES, resource="totals"),
                         dict(sessions=2, scored=1))

    def test_only_current_owner_and_selected_recording_are_returned(self):
        self.change("assign", receipt=self.single, person=self.people[lab.PERSON], replaces=[])
        original = json.loads(lab.pair()[0])["recordings"][0]["frame_base64"]
        for profiles, key, motor, count, frame in (
                (FIRST, self.other, 500, 0, CLASSIC),
                (SECOND, self.shared, 16000, 1, b64decode(original))):
            profile, = profiles
            summary = dict(id=key, motor_ms=motor)
            listing = dict(sessions=[summary])
            self.assertEqual(select(self.events, profiles, resource="sessions"), listing)
            self.assertEqual(select(self.events, profiles, resource="session", session=key), summary)
            self.assertEqual(select(self.events, lab.PROFILES, resource="sessions", profile=profile),
                             listing)
            self.assertEqual(select(self.events, profiles, resource="totals"),
                             dict(sessions=1, scored=count))
            result = select(self.events, profiles, resource="frame", session=key)
            self.assertEqual(set(result), {"frame_base64"})
            self.assertEqual(b64decode(result["frame_base64"], validate=True), frame)
        report = select(self.events, SECOND, resource="surfaces", session=self.shared)
        self.assertEqual(set(report), {"estimated_ms", "coverage_percent"})
        self.assertEqual(report["coverage_percent"], 8)
        self.assertEqual(sorted(report["estimated_ms"].values()), [0] * 14 + [2500, 3500])
        self.denied(FIRST, resource="surfaces", session=self.other)

    def test_guessed_ids_and_filters_do_not_override_grants(self):
        for resource in ("session", "surfaces", "frame"):
            for key in (self.shared, self.left, self.people[lab.SECOND_PERSON], str(uuid4())):
                self.denied(FIRST, resource=resource, session=key, profile=lab.PERSON)
                self.denied(lab.PROFILES, resource=resource, session=key, profile=lab.PERSON)
            self.denied(FIRST, resource=resource, session=self.shared, profile=lab.SECOND_PERSON)
        for resource in ("sessions", "totals"):
            self.denied(FIRST, resource=resource, profile=lab.SECOND_PERSON)
            self.denied(FIRST, resource=resource, profile=self.people[lab.PERSON])

    def test_reassignment_conflict_and_unassignment_apply_to_existing_ids(self):
        a = self.change("assign", receipt=self.left, person=self.people[lab.PERSON], replaces=[])
        self.denied(SECOND, resource="frame", session=self.shared)
        self.assertEqual(select(self.events, FIRST, resource="totals"), dict(sessions=1, scored=1))
        b = self.change("assign", receipt=self.right, person=None, replaces=[])
        for status in ("review", "unassigned"):
            session = lab._replay(self.events)[2]["sessions"][self.shared]
            self.assertEqual(session["attribution"], status)
            for profiles in (FIRST, SECOND):
                self.assertEqual(select(self.events, profiles, resource="sessions"), dict(sessions=[]))
                self.denied(profiles, resource="surfaces", session=self.shared)
            if status == "review":
                self.change("assign", receipt=self.right, person=None, replaces=[a, b])

    def test_only_unfiltered_full_exports_allow_a_revision(self):
        for revision in (None, 0, 1, 2, 3):
            result = select(self.events, lab.PROFILES, resource="export", revision=revision)
            self.assertEqual(set(result), {"zip_base64"})
            self.assertEqual(b64decode(result["zip_base64"], validate=True),
                             bundle_bytes(*lab._replay(self.events[:revision])[:2]))
            self.denied(SECOND, resource="export", revision=revision)
        for revision in (True, -1, 4, 2.0, "1"):
            self.denied(lab.PROFILES, resource="export", revision=revision)
        self.denied(lab.PROFILES, resource="export", profile=lab.PERSON)
        self.denied(lab.PROFILES, resource="export", session=self.shared)
        for profiles in (SECOND, lab.PROFILES):
            self.denied(profiles, resource="totals", revision=1)
            self.denied(profiles, resource="frame", session=self.shared, revision=1)

    def test_bad_scope_or_shape_never_broadens_the_request(self):
        for profiles in (None, frozenset(), frozenset({"unknown"}), lab.PROFILES | {"unknown"}):
            self.denied(profiles, resource="totals")
        for resource in ("source", "frame", "session", "surfaces", "events", [], None):
            self.denied(lab.PROFILES, resource=resource)
        self.denied(SECOND, resource="frame", session=[self.shared])
        self.denied(SECOND, resource="sessions", profile=[])
        self.denied(SECOND, resource="totals", session=self.shared)
