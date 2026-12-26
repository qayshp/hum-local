from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import dashboard, sync_lab as lab
from hum_local.scoped_dashboard import decode
from hum_local.sync_permissions import ScopedRelay, populate, read
from hum_local.sync_projection import select


class ScopedDashboardTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.relay = self.enterContext(ScopedRelay(root / "relay", {}, root / "policy", create=True))
        self.a = self.enterContext(lab.Client(root / "a", "A"))
        self.b = self.enterContext(lab.Client(root / "b", "B"))
        self.ids = populate(self.relay, self.a, self.b)
        self.key = self.relay.keys["B"]

    def fetch(self, **options):
        return read(self.b, self.relay, self.key, "dashboard", **options)

    def test_homonyms_and_shared_brush_do_not_expose_rosters_or_other_sources(self):
        view = self.b.snapshot()
        self.assertEqual({name for p in view["people"].values() for name in p["names"].values()}, {"Sam"})
        original = dashboard.sessions(view)
        full = decode(self.fetch())
        self.assertEqual(len(full.people), 2)
        self.assertEqual(len(set(full.people.values())), 2)
        self.assertEqual(full.brushes, {"brush-1": "Brush 1"})
        for row in original.records:
            expected = [r.key for r in full.select(person=row.person)]
            self.assertEqual(expected, [row.key])
        permitted = self.fetch(profile=lab.PERSON)
        self.relay.restrict("B", {lab.PERSON})
        self.assertEqual(self.fetch(), permitted)
        # Exact wire fields also exclude source names, review text, history
        # revision, shared brush UUID, hidden session IDs and the other person.
        allowed_id = self.ids[500]
        person = view["sessions"][allowed_id]["person"]
        self.assertEqual(permitted, dict(version=1, records=[
            dict(key=allowed_id, person=person, brush="brush-1", day="2023-11-14",
                 duration_ms=500, coverage=None, times={}, candidate=False, ambiguous=False)
        ]))
        self.assertEqual(set(decode(permitted).people), {person})
        self.assertEqual(len(self.b.snapshot()["sessions"]), 2)

    def test_retained_second_profile_includes_only_its_measurements(self):
        self.relay.restrict("B", {lab.SECOND_PERSON})
        data = decode(self.fetch())
        row, = data.records
        self.assertEqual((row.key, row.day, row.duration_ms, row.coverage),
                         (self.ids[16000], date(2023, 11, 14), 16000, 8))
        self.assertEqual(set(data.people), {row.person})
        self.assertEqual(sorted(row.times.values()), [0] * 14 + [2500, 3500])
        times = read(self.b, self.relay, self.key, "surfaces", session=row.key)
        self.assertEqual(row.times, times["estimated_ms"])
        self.assertEqual(self.fetch(), self.fetch(profile=lab.SECOND_PERSON))
        with self.assertRaises(PermissionError):
            self.fetch(profile=lab.PERSON)

    def test_no_choices_from_disputed_out_of_scope_or_possible_duplicate_records(self):
        events = self.relay._read()[0]
        for profile in lab.PROFILES:
            self.assertEqual(select(events[:2], frozenset({profile}), resource="dashboard"),
                             dict(version=1, records=[]))
        self.relay.restrict("B", {lab.SECOND_PERSON})
        row = self.a.snapshot()["sessions"][self.ids[16000]]
        left, right = row["receipts"]
        review = dict(by="fixture reviewer", at="2026-12-26T11:00:00Z", reason="Synthetic conflict")
        self.a.assign(left, row["person"], review)
        self.a.assign(right, None, review)
        self.a.sync(self.relay, self.relay.keys["A"])
        self.assertEqual(decode(self.fetch()), dashboard.Dataset([], {}, {}))
        full = decode(read(self.a, self.relay, self.relay.keys["A"], "dashboard"))
        self.assertEqual([r.key for r in full.select(person="review")], [self.ids[16000]])

    def test_bad_arguments_wrong_household_expiry_and_revocation(self):
        for request in (dict(session=self.ids[500]), dict(revision=1), dict(profile="unknown")):
            with self.subTest(request=request), self.assertRaises(PermissionError):
                self.fetch(**request)
        self.relay.revoke("B")
        with self.assertRaises(PermissionError):
            self.fetch()
        for household, expires in (("other", 4102444800), (lab.HOUSEHOLD, 0)):
            with self.subTest(household=household):
                with self.relay.db:
                    self.relay.db.execute("UPDATE policy.grants SET household=?, expires=? WHERE phone='A'",
                                          (household, expires))
                with self.assertRaises(PermissionError):
                    read(self.a, self.relay, self.relay.keys["A"], "dashboard")

    def test_short_id_collisions_still_give_distinct_visible_choices(self):
        reply = self.fetch()
        first, second = reply["records"]
        first["person"] = "a1000000-0000-4000-8000-000000000001"
        second["person"] = "a1000000-0000-4000-8000-000000000002"
        self.assertEqual(len(set(decode(reply).people.values())), 2)

    def test_decode_rejects_metadata_invalid_values_and_duplicate_ids(self):
        reply = self.fetch(profile=lab.SECOND_PERSON)
        row, = reply["records"]
        for bad in (dict(reply, version=True), dict(reply, people={}), dict(reply, records=[row, row])):
            with self.assertRaises(ValueError):
                decode(bad)
        for changes in (dict(alias="name"), dict(brush="brush-2"), dict(person="guest"), dict(key=None),
                        dict(duration_ms=True), dict(coverage=101), dict(times={"invalid": 0}),
                        dict(ambiguous=True), dict(day="2023-02-30"), dict(candidate=0),
                        dict(coverage=None), dict(coverage=9), dict(times={}),
                        dict(times={next(iter(row["times"])): -1})):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                decode(dict(reply, records=[dict(row, **changes)]))
