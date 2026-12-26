"""Synthetic recovered reports only. Display calculations must not rewrite originals."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.consolidated_rows import history_rows
from hum_local.consolidation import HistoryStore
from hum_local.dashboard import recovered
from hum_local.reported_duration import compare, seconds_text
from test_consolidation_inputs import encoded, report


def sample(duration="120", end="2026-01-02T00:01:00Z", **extra):
    return dict(reported_duration=duration, created_by_user_at="2026-01-01T15:59:00-08:00",
                end_date=end, **extra)


class ReportedDurationTests(TestCase):
    def test_equal_instants_across_offsets_and_midnight(self):
        row = sample()
        result = compare([row, dict(row, reported_duration="120.000",
                                    created_by_user_at="2026-01-01T23:59:00Z")])
        self.assertEqual(result.reported_us, 120_000_000)
        self.assertEqual(result.elapsed_us, result.reported_us)
        self.assertEqual(result.group, "Exact match")
        self.assertEqual(compare([sample("0", "2026-01-01T23:59:00Z")]).group, "Exact match")

    def test_seconds_are_strict_and_preserve_zero(self):
        for value in (None, 12, False, "", " ", " 2", "NaN", "-1", "1e3", "0x80", "12 s",
                      "inf", "1.2.3", "1_000", "３", "1.0000001", "9" * 5000):
            with self.subTest(value=str(value)[:10]):
                check = compare([sample(value)])
                self.assertIsNone(check.reported_us)
                self.assertEqual(check.group, "Cannot compare")
        self.assertEqual(compare([sample("0")]).reported_us, 0)
        self.assertEqual(compare([sample("1.500005")]).reported_us, 1_500_005)
        self.assertEqual(seconds_text(-1_500_005), "-1.500005 s")
        self.assertEqual(seconds_text(0), "0 s")

    def test_missing_ambiguous_or_invalid_instants_do_not_invent_zero(self):
        for end in (None, "", "2026-01-02", "2026-01-02T00:01:00", "2026-01-02T00:01:00+00:60",
                    "2026-02-30T00:01:00Z", "2026-01-02T00:01:00.0000009Z"):
            check = compare([sample(end=end)])
            self.assertIsNone(check.elapsed_us)
            self.assertEqual(check.reported_us, 120_000_000)
            self.assertEqual(check.group, "Cannot compare")
        self.assertIsNone(compare([dict(reported_timestamp="12", assigned_date="2026-01-02")]).elapsed_us)

    def test_discrepancy_groups_compare_before_rounding(self):
        for end, group, difference in (
                ("2026-01-01T23:58:59Z", "End before start", None),
                ("2026-01-01T23:59:00Z", "Identical timestamps", -120_000_000),
                ("2026-01-02T00:00:59.999999Z", "Shorter interval", -1),
                ("2026-01-02T00:01:00.001Z", "Longer by up to 1 s", 1000),
                ("2026-01-02T00:01:01Z", "Longer by up to 1 s", 1_000_000),
                ("2026-01-02T00:01:01.000001Z", "Longer by over 1 s", 1_000_001)):
            with self.subTest(end=end):
                check = compare([sample(end=end)])
                self.assertEqual((check.group, check.difference_us), (group, difference))
                self.assertEqual(check.reported_us, 120_000_000)

    def test_versions_must_agree_and_cannot_supply_each_others_missing_fields(self):
        first = sample()
        self.assertIsNone(compare([first, sample("121")]).reported_us)
        self.assertIsNone(compare([first, sample(None)]).reported_us)
        check = compare([first, sample(end=None)])
        self.assertEqual(check.reported_us, 120_000_000)
        self.assertIsNone(check.elapsed_us)
        self.assertIsNone(compare([dict(first, end_date=None), dict(first, created_by_user_at=None)]).elapsed_us)

    def test_history_keeps_both_units_and_source_evidence_without_changing_snapshot(self):
        with TemporaryDirectory() as folder, HistoryStore(Path(folder) / "demo.sqlite", create=True) as store:
            for group, data in (("Raw", sample("0")), ("Both", sample("120", duration_ms=120010)),
                                ("Bad", sample("not measured")), ("Conflict", sample("20")),
                                ("Conflict", sample("21"))):
                store.import_bytes(encoded(report(**data)), installation=group, kind="recovered")
            before = store.snapshot()
            saved = store.collection()
            data = recovered(before)
            rows = history_rows(before)["Recovered"]
            self.assertEqual(len(data.records), 4)
            shown = {row.detail.splitlines()[0]: row for row in rows}
            self.assertEqual(shown["From Raw"].values[2], "0 s reported")
            self.assertEqual(shown["From Bad"].values[2], "—")
            self.assertIn("not measured", shown["From Bad"].detail)
            self.assertEqual(shown["From Conflict"].values[2], "Varies")
            keys = {r.key: r for r in data.records}
            self.assertIsNone(keys[shown["From Conflict"].record_id].duration_check.reported_us)
            both = shown["From Both"]
            self.assertIn("120010 ms", both.detail)
            self.assertIn("Reported duration · 120 s", both.detail)
            self.assertIn("End minus creation · 120 s", both.detail)
            self.assertEqual(keys[both.record_id].duration_ms, 120010)
            self.assertEqual(keys[both.record_id].duration_check.reported_us, 120_000_000)
            self.assertEqual(before, store.snapshot())
            self.assertEqual(saved, store.collection())
