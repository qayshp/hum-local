from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.consolidation import HistoryStore
from hum_local.consolidation_demo import BRUSH, PERSON, SECOND_PERSON, pair
from hum_local.consolidated_rows import history_rows, saved_day
from hum_local.dashboard import average, recovered, sessions, weeks
from hum_local.dashboard_demo import REPLACEMENT, populate
from test_consolidation import confirm, encoded
from test_consolidation_inputs import report


def nov(day):
    return date(2026, 11, day)


class DashboardTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as folder:
            with HistoryStore(Path(folder) / "demo.sqlite", create=True) as store:
                populate(store)
                cls.view = store.snapshot()
        cls.data = sessions(cls.view)
        cls.people = {p["local_id"]: key for key, p in cls.view["people"].items()}
        cls.brushes = {b["local_id"]: b["group"] for b in cls.view["brushes"].values()}

    def test_count_sessions_once_and_use_measurement_specific_denominators(self):
        rows = self.data.select()
        self.assertCountEqual([row.key for row in rows], self.view["sessions"])
        self.assertEqual(len(rows), 12)
        self.assertEqual(average(row.coverage for row in rows), (65.375, 8))
        self.assertEqual(sum(bool(row.times) for row in rows), 8)
        first, = self.data.select(end=nov(2))
        self.assertEqual((first.duration_ms, first.coverage), (96000, 38))
        self.assertEqual(first.times["LoMolLeOcc"], 0)
        self.assertEqual(len(first.times), 16)
        self.assertFalse(first.candidate or first.ambiguous)
        self.assertEqual(average([None, 0, 1]), (0.5, 2))
        self.assertEqual(average([None]), (None, 0))
        self.assertEqual(average([]), (None, 0))

    def test_filter_by_historical_person_and_confirmed_handle(self):
        mint, coral = self.brushes[BRUSH], self.brushes[REPLACEMENT]
        self.assertEqual(set(self.data.brushes), {mint, coral})
        self.assertIn("Travel mint", self.data.brushes[mint])
        self.assertEqual(len(self.data.select(brush=mint)), 9)
        robin, alexis = self.people[PERSON], self.people[SECOND_PERSON]
        self.assertEqual(len(self.data.select(person=robin)), 5)
        self.assertEqual(self.data.select(person=alexis, brush=coral), [])
        rows = self.data.select(person=robin, brush=coral, start=nov(16), end=nov(23))
        self.assertCountEqual([r.day for r in rows], [nov(16), nov(23)])
        for state, day in (("unknown", 6), ("review", 12), ("unassigned", 18)):
            row, = self.data.select(person=state, brush=mint)
            self.assertEqual(row.day, nov(day))
        # The two recordings at this time are distinct, even on the same handle.
        same_time = self.data.select(brush=mint, start=nov(18), end=nov(18))
        self.assertCountEqual([r.person for r in same_time], [alexis, "unassigned"])

    def test_date_bounds_ignore_missing_brush_timestamp_and_never_use_import_date(self):
        undated, = self.data.select(undated=True)
        self.assertIsNone(undated.day)
        dated = self.data.select(start=nov(1))
        self.assertEqual(max(row.day for row in dated), nov(25))
        self.assertEqual(self.data.select(end=nov(30)), dated)
        self.assertEqual(len(dated), 11)
        for bad in (dict(start=nov(2), end=nov(1)), dict(start=nov(2), undated=True),
                    dict(end=nov(2), undated=True)):
            with self.subTest(filters=bad), self.assertRaises(ValueError):
                self.data.select(**bad)

    def test_weekly_trends_use_mondays_and_only_filtered_dated_sessions(self):
        trend = weeks(self.data.select())
        self.assertEqual([(day, len(rows), average(r.coverage for r in rows))
                          for day, rows in trend],
                         [(nov(23), 2, (80, 2)), (nov(16), 3, (72.5, 2)),
                          (nov(9), 3, (63.5, 2)), (nov(2), 3, (45.5, 2))])
        self.assertEqual(weeks(self.data.select(undated=True)), [])
        week, = weeks(self.data.select(start=nov(9), end=nov(12), person=self.people[SECOND_PERSON]))
        self.assertEqual((week[0], average(r.coverage for r in week[1])), (nov(9), (None, 0)))

    def test_differing_scores_keep_motor_time_but_no_arbitrary_model_result(self):
        view = deepcopy(self.view)
        key, row = next((k, r) for k, r in view["sessions"].items() if len(r["receipts"]) == 2)
        alternate = deepcopy(row["scores"][0])
        alternate["report"]["duration_ms"] -= 100
        row["scores"].append(alternate)
        data = sessions(view)
        ambiguous, = (r for r in data.records if r.ambiguous)
        self.assertEqual((ambiguous.key, ambiguous.duration_ms), (key, 96000))
        self.assertEqual((ambiguous.coverage, ambiguous.times), (None, {}))
        self.assertEqual(average(r.coverage for r in data.records)[1], 7)

    def test_possible_matches_remain_distinct_until_confirmed(self):
        with TemporaryDirectory() as folder:
            with HistoryStore(Path(folder) / "pair.sqlite", create=True) as store:
                for installation, raw in zip("AB", pair()):
                    store.import_bytes(raw, kind="coach", installation=installation)
                pending = sessions(store.snapshot())
                confirm(store)
                merged = sessions(store.snapshot())
        self.assertEqual(len(pending.records), 3)
        self.assertEqual(sum(row.candidate for row in pending.records), 2)
        self.assertEqual(len(merged.records), 2)
        self.assertFalse(any(row.candidate for row in merged.records))
        self.assertEqual(average(r.coverage for r in merged.records), (8, 1))

    def test_saved_calendar_day_and_fallbacks(self):
        row = dict(assigned_date="2026-11-01", created_by_user_at="2026-11-02T22:00:00-08:00",
                   end_date="2026-11-03")
        self.assertEqual(saved_day(row), nov(1))
        self.assertEqual(saved_day(dict(row, assigned_date="2026-02-30")), nov(2))
        self.assertEqual(saved_day(dict(row, assigned_date=None, created_by_user_at="bad")), nov(3))
        self.assertIsNone(saved_day(dict(reported_timestamp="2026-11-04")))
        view = deepcopy(self.view)
        entry = next(iter(next(iter(view["recovered"].values())).values()))
        entry.update(row)
        first = history_rows(view)["Recovered"][0]
        self.assertEqual(first.values[0], "2026-11-01")
        self.assertIn("Created · 2026-11-02T22:00:00-08:00", first.detail)
        self.assertEqual(recovered(view).select(start=nov(1))[0].key, first.record_id)

    def test_saved_surface_zeros_are_measured_and_missing_zones_have_no_weight(self):
        data = recovered(self.view)
        self.assertEqual(data.brushes, {})
        rows = data.select(person="unknown")
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r.brush is None and r.coverage is None for r in rows))
        self.assertEqual(sum(bool(row.times) for row in rows), 2)
        self.assertEqual(average(r.times.get("LoIncExt") for r in rows), (0, 1))
        self.assertEqual(average(r.times.get("UpIncExt") for r in rows), (3800, 2))

    def test_report_variants_preserve_only_agreed_fields_and_scope_labels_to_installation(self):
        base = dict(person="Sam", assigned_date="2026-11-01", duration_ms=123.5)
        with TemporaryDirectory() as folder:
            with HistoryStore(Path(folder) / "archive.sqlite", create=True) as store:
                for name in ("A", "B", "C"):
                    store.import_bytes(encoded(report(**base)), kind="recovered", installation=name)
                conflict = dict(base, person="Other", assigned_date="2026-11-02", duration_ms=321)
                store.import_bytes(encoded(report(**conflict)), kind="recovered", installation="A")
                absent = dict(base, coverage_status="absent", surfaces=[])
                store.import_bytes(encoded(report(**absent)), kind="recovered", installation="B")
                data = recovered(store.snapshot())
        self.assertEqual(len(data.records), 3)
        disputed, = data.select(person="review", undated=True)
        self.assertIsNone(disputed.duration_ms)
        self.assertEqual(disputed.times, {"LoIncExt": 0})
        self.assertFalse(disputed.ambiguous)
        missing, = data.select(person=("B", "Sam"))
        self.assertEqual((missing.day, missing.duration_ms), (nov(1), 123.5))
        self.assertTrue(missing.ambiguous)
        self.assertEqual(missing.times, {})
        agreed, = data.select(person=("C", "Sam"))
        self.assertEqual(agreed.times, {"LoIncExt": 0})
