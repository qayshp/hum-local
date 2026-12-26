from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.consolidation import HistoryStore
from hum_local.dashboard_demo import populate


class DashboardDemoTests(TestCase):
    def test_standalone_demo_reopens_with_separate_sources(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "demo.sqlite"
            with HistoryStore(path, create=True) as store:
                populate(store)
            with HistoryStore(path, read_only=True) as store:
                view = store.snapshot()

        sessions = list(view["sessions"].values())
        self.assertEqual(len(view["sources"]), 3)
        self.assertEqual(len(view["receipts"]), 13)
        self.assertEqual(Counter(s["attribution"] for s in sessions),
                         {"assigned": 9, "unknown": 1, "review": 1, "unassigned": 1})
        self.assertCountEqual(Counter(s["handle"] for s in sessions).values(), [9, 3])
        dates = Counter(s["device_seconds"] for s in sessions)
        self.assertEqual((dates[0], len(dates)), (1, 11))

        duplicate, = (s for s in sessions if len(s["receipts"]) > 1)
        score, = duplicate["scores"]
        self.assertEqual(len(score["inputs"]), 2)
        self.assertEqual(score["report"]["processed_data"]["LoMolLeOcc"]["passes"], [])
        self.assertCountEqual([score["report"]["coverage_percent"] for s in sessions for score in s["scores"]],
                              [38, 53, 61, 66, 74, 71, 81, 79])

        recovered = [next(iter(reports.values())) for reports in view["recovered"].values()]
        self.assertCountEqual([r["coverage_status"] for r in recovered], ["decoded", "absent", "decoded"])
        self.assertCountEqual([zone["effective_ms"] for r in recovered for zone in r["surfaces"]],
                              [0, 3200, 4400])
