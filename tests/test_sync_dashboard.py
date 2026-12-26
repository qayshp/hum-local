"""Compare the read-only dashboard with two fully authorized synthetic clients."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the recovery-drill extra") from exc

from hum_local import dashboard, sync_lab as lab
from hum_local.consolidation import HistoryStore
from hum_local.sync_permissions import ScopedRelay, populate, read


class DashboardSyncTests(TestCase):
    def test_two_full_clients_before_during_and_after_assignment_conflict(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        keys = {}
        relay = self.enterContext(ScopedRelay(root / "relay", keys, root / "policy", create=True))
        a = self.enterContext(lab.Client(root / "a", "A"))
        b = self.enterContext(lab.Client(root / "b", "B"))
        ids = populate(relay, a, b)
        shared = a.snapshot()["sessions"][ids[16000]]
        left, right = shared["receipts"]
        owner = shared["person"]
        review = dict(by="fixture reviewer", at="2026-12-26T12:00:00Z", reason="Synthetic edit")

        def compare(revision, disputed, decisions=()):
            self.assertEqual(relay._read()[1], revision)
            datasets = []
            for client in (a, b):
                self.assertEqual(client._read()[1], revision)
                self.assertEqual(client.pending, 0)
                path = root / f"{client.phone}-{revision}.sqlite"
                client.materialize(path)
                with HistoryStore(path, read_only=True) as store:
                    view = store.snapshot()
                self.assertEqual(view, client.snapshot())
                self.assertTrue(set(decisions) <= view["decisions"].keys())
                data = dashboard.sessions(view)
                datasets.append(data)
                self.assertEqual(sorted(row.duration_ms for row in data.records), [500, 16000])
                self.assertEqual([(row.key, row.coverage, len(row.times)) for row in data.records if row.times],
                                 [(ids[16000], 8, 16)])
                self.assertEqual([row.key for row in data.select(person="review")],
                                 [ids[16000]] if disputed else [])
                key = keys[client.phone]
                self.assertEqual(read(client, relay, key, "totals"), dict(sessions=2, scored=1))
                for profile, duration in ((lab.PERSON, 500), (lab.SECOND_PERSON, 16000)):
                    person, = (k for k, p in view["people"].items()
                               if p["installation"] == "A" and p["local_id"] == profile)
                    expected = [] if disputed and duration == 16000 else [ids[duration]]
                    self.assertEqual([r.key for r in data.select(person=person)], expected)
                    self.assertEqual(read(client, relay, key, "totals", profile=profile),
                                     dict(sessions=len(expected), scored=int(ids[16000] in expected)))
            self.assertEqual(datasets[0], datasets[1])

        compare(4, False)
        # Commit conflicting local edits before either client talks to the relay.
        edits = [a.assign(left, owner, review), b.assign(right, None, review)]
        self.assertEqual((a.pending, b.pending), (1, 1))
        for client in (b, a, b):
            client.sync(relay, keys[client.phone])
        compare(6, True, edits)
        resolution = a.assign(left, owner, review, replaces=edits)
        a.sync(relay, keys["A"])
        b.sync(relay, keys["B"])
        compare(7, False, [*edits, resolution])
