from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.consolidated_rows import MISSING, history_rows
from hum_local.consolidation import HistoryStore
from hum_local.consolidation_demo import pair
from test_consolidation import REVIEW, confirm, encoded, owner
from test_consolidation_inputs import report
from test_iphone_coach_history import PERSON, fixture


class ConsolidatedRowTests(TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.store = self.enterContext(HistoryStore(folder / "history.sqlite", create=True))

    def rows(self):
        return history_rows(self.store.snapshot())

    def test_candidate_sessions_stay_separate_until_confirmed(self):
        for installation, raw in zip("AB", pair()):
            self.store.import_bytes(raw, kind="coach", installation=installation)
        pending = self.rows()["Sessions"]
        self.assertEqual(len(pending), 3)
        self.assertEqual(sum("Check link" in row.values[4] for row in pending), 2)

        confirm(self.store)
        scored, short = sorted(self.rows()["Sessions"], key=lambda row: row.values[4], reverse=True)
        self.assertEqual(scored.values[0], short.values[0])
        self.assertIn("Sam", scored.values[1])
        self.assertEqual(scored.values[2:], ("16 s", "8%", "2"))
        self.assertIn("Motor time 16000 ms", scored.detail)
        self.assertEqual(short.values[1:], ("Unknown", "500 ms", MISSING, "1"))
        self.assertIn("Processed time 15500 ms", scored.detail)
        self.assertIn("Colgate Connect Android 2.27.0 ARM64", scored.detail)
        self.assertIn("2500 ms", scored.detail)
        self.assertIn("goal 5000 ms", scored.detail)
        self.assertNotIn("Model coverage", short.detail)

    def test_same_names_and_reviewed_choices_do_not_fall_back_to_defaults(self):
        doc = fixture()
        doc["recordings"][0]["person_id"] = PERSON
        self.store.import_bytes(encoded(doc), kind="coach", installation="phone")
        view = self.store.snapshot()
        session, = view["sessions"].values()
        receipt, = session["receipts"]
        tables = history_rows(view)
        saved, = tables["Sessions"]
        observed, = tables["Live observations"]
        for row in (saved, observed):
            self.assertIn("Sam", row.values[1])
        self.assertNotEqual(saved.values[1], observed.values[1])

        self.store.assign(receipt, None, review=REVIEW)
        cleared, = self.rows()["Sessions"]
        self.assertEqual(cleared.values[1], "Unassigned")
        self.store.assign(receipt, owner(view), review=dict(REVIEW, reason="Competing edit"))
        conflict, = self.rows()["Sessions"]
        self.assertEqual(conflict.values[1], "Needs review")
        self.assertIn(REVIEW["reason"], conflict.detail)
        self.assertIn("Competing edit", conflict.detail)

    def test_observation_variants_and_warnings_do_not_add_sessions(self):
        doc = fixture()
        for seconds in (0, 2.5):
            doc["observations"][0]["motor_seconds"] = seconds
            self.store.import_bytes(encoded(doc), kind="coach", installation="phone")
        tables = self.rows()
        session, = tables["Sessions"]
        self.assertEqual(session.values[1], "Unknown")
        self.assertEqual(session.values[4], "1")
        live, = tables["Live observations"]
        self.assertEqual(live.values[2:], ("Varies", "Fixture brush", "2"))
        for seconds in ("0 s", "2.5 s"):
            self.assertIn("Motor time " + seconds, live.detail)
        self.assertEqual(len(tables["Sources"]), 2)
        for source in tables["Sources"]:
            self.assertEqual(source.values[3], 2)  # Export warning and unsupported frame.
            self.assertIn(doc["warnings"][0], source.detail)

    def test_recovered_variants_keep_zero_missing_and_fractional_time_distinct(self):
        for person in ("First alias", "Second alias"):
            raw = encoded(report(person=person, duration_ms=123.5, reported_checkup_average="0"))
            self.store.import_bytes(raw, kind="recovered", installation="realm")
        tables = self.rows()
        self.assertEqual(tables["Sessions"], [])
        recovered, = tables["Recovered"]
        self.assertEqual(recovered.values, (MISSING, "Varies", "123.5 ms", "decoded", "2"))
        for text in ("First alias", "Second alias", "Lower front teeth, outer", "0 ms",
                     "goal " + MISSING, "passes 0", "Reported average (scale unknown)"):
            self.assertIn(text, recovered.detail)
        self.assertNotIn("0%", recovered.detail)
