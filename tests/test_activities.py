from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local import activities
from hum_local.consolidation import HistoryStore
from hum_local.dashboard import Record, recovered
from hum_local.legacy_history import ZONES
from hum_local.reported_duration import DurationCheck
from test_consolidation_inputs import encoded, report


def row(key, code="of", day=0, seconds=120, score=50, ordinal=1):
    return Record(key, date(2026, 4, 5) + timedelta(days=day), ("A", "Robin"), None, None, {},
                  duration_check=DurationCheck(seconds * 1_000_000),
                  activity=code, profile=("A", "integer", "1"), surface_coverage=score,
                  origin=("source", ordinal))


class ActivityTests(TestCase):
    def test_complete_surface_times_only_measured_zero_and_default_rounding(self):
        times = dict.fromkeys(ZONES, 0)
        self.assertEqual(activities.estimate(times), 0)
        times[ZONES[0]], times[ZONES[1]] = 2500.0, 3500
        self.assertEqual(activities.estimate(times), 8)
        times[ZONES[0]] = 90000
        self.assertEqual(activities.estimate(times), 11)
        for value in (True, -1, 20.1, None):
            times[ZONES[0]] = value
            self.assertIsNone(activities.estimate(times))
        times.pop(ZONES[0])
        self.assertIsNone(activities.estimate(times))

    def test_existing_report_supplement_preserves_one_identity_and_flags_conflict(self):
        with TemporaryDirectory() as folder:
            with HistoryStore(Path(folder) / "history.sqlite", create=True) as store:
                def add(**kwargs):
                    store.import_bytes(encoded(report(**kwargs)), kind="recovered", installation="A")
                    return recovered(store.snapshot())

                missing, = add().select(activity=activities.MISSING)
                guided, = add(activity_code="co+").records
                self.assertEqual((guided.key, guided.activity), (missing.key, "co+"))
                data = add(activity_code="of")
                self.assertEqual(len(data.records), 1)
                self.assertFalse(data.select(activity="of"))
                conflict, = data.select(activity=activities.CONFLICT)
                self.assertEqual((conflict.key, conflict.times), (missing.key, {"LoIncExt": 0}))
        self.assertEqual(activities.label("OF"), "Other · OF")
        self.assertEqual(activities.label("mti"), "Other · mti")

    def test_matches_require_complete_measurements_profile_duration_and_day(self):
        g = row("g", "co+", score=75)
        o = row("o", score=0)
        for other in (replace(o, profile=None), replace(o, day=None), replace(o, person="review"),
                      replace(o, profile=("A", "string", "1")), replace(o, profile=("B", "integer", "1")),
                      replace(o, profile=("A", "integer", "2")), replace(o, surface_coverage=None),
                      replace(o, duration_check=DurationCheck(), duration_ms=120000),
                      row("late", day=31), row("early", day=-31), row("short", seconds=109),
                      row("long", seconds=131), row("game", "gp"), row("missing", "")):
            result, = activities.comparisons([g, other])
            self.assertEqual(result.pairs, ())
        result, = activities.comparisons([g, o, row("g2", "co+", score=None)])
        self.assertEqual(result.guided_count, 2)
        self.assertEqual(result.means(lambda r: r.surface_coverage), (75, 0))
        self.assertEqual(list(activities.comparisons([replace(g, person="unknown"), o])), [])

    def test_inclusive_windows_do_not_reuse_or_depend_on_scores_or_import_order(self):
        g = row("g", "co", day=-1)
        later = row("g2", "co+")
        o = row("o", day=29, seconds=130)
        result, = activities.comparisons([later, o, g])
        self.assertEqual(result.pairs, ((g, o),))
        tight, = activities.comparisons([g, o], days=14, seconds=5)
        self.assertFalse(tight.pairs)
        # Equal dates and durations. The earlier source ordinal wins even if
        # the local UUID, input order and coverage would point the other way.
        for score in (0, 100):
            first = row("z", ordinal=1, score=score)
            last = row("a", ordinal=2, score=50)
            for candidates in ([g, last, first], [first, g, last]):
                result, = activities.comparisons(candidates)
                self.assertEqual(result.pairs, ((g, first),))
        with self.assertRaises(ValueError):
            list(activities.comparisons([g, o], seconds=0))

    def test_joint_distance_balances_duration_and_calendar_date(self):
        g = row("g", "co+")
        closer = row("best", day=3, seconds=121)
        choices = [row("same day", seconds=126), row("same time", day=25),
                   row("shorter", day=3, seconds=118), closer]
        result, = activities.comparisons([g, *choices])
        self.assertEqual(result.pairs, ((g, closer),))
