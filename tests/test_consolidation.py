from base64 import b64decode
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from hum_local.consolidation import HistoryStore
from hum_local.consolidation_bundle import read_bundle, write_bundle
from hum_local.consolidation_demo import CLASSIC, SECOND_PERSON, pair
from test_consolidation_inputs import report
from test_iphone_coach_history import UNKNOWN, fixture, score_envelope


REVIEW = dict(by="fixture reviewer", at="2026-01-15T10:35:11-08:00", reason="synthetic inspection")


def encoded(value):
    return json.dumps(value).encode()


def owner(view):
    return next(key for key, p in view["people"].items() if p["local_id"] == SECOND_PERSON)


def confirm(db):
    aliases = {row["installation"]: key for key, row in db.snapshot()["brushes"].items()}
    return db.confirm_handle(aliases["B"], aliases["A"], review=REVIEW)


class ConsolidationTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.a, self.b = pair()
        self.db = self.enterContext(HistoryStore(self.root / "test.sqlite", create=True))

    def load(self):
        for name, raw in zip("AB", (self.a, self.b)):
            self.db.import_bytes(raw, kind="coach", installation=name)

    def test_review_revision_covers_evidence_and_prior_decision_order(self):
        self.load()
        view = self.db.snapshot()
        receipt = next(iter(view["receipts"]))
        first = self.db.assign(receipt, None, review=REVIEW, expected_revision=self.db.revision(view))
        self.db.assign(receipt, owner(view), review=REVIEW)
        current = self.db.snapshot()
        reordered = deepcopy(current)
        reordered["decisions"] = dict(reversed(list(current["decisions"].items())))
        self.assertEqual(reordered, current)
        self.assertNotEqual(self.db.revision(reordered), self.db.revision(current))
        with self.assertRaisesRegex(ValueError, "History changed"):
            self.db.assign(receipt, None, review=REVIEW, replaces=[first],
                           expected_revision=self.db.revision(reordered))
        self.assertEqual(self.db.snapshot(), current)

    def test_review_revision_checked_inside_write_transaction_and_on_unrelated_import(self):
        self.load()
        path = self.root / "test.sqlite"
        with HistoryStore(path, read_only=True) as reader:
            snapshot = reader.snapshot()
            revision = reader.revision(snapshot)
        receipt = next(iter(snapshot["receipts"]))
        with HistoryStore(path) as other:
            other.import_bytes(encoded(report()), kind="recovered", installation="Archive")
            newer = other.snapshot()
        self.assertEqual(newer["sessions"], snapshot["sessions"])
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Refresh and review"):
            self.db.assign(receipt, None, review=REVIEW, expected_revision=revision)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.db.snapshot(), newer)
        checked = []

        def check_lock(view):
            with sqlite3.connect(path, timeout=0) as rival:
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    rival.execute("BEGIN IMMEDIATE")
            rival.close()
            checked.append(True)
            return HistoryStore.revision(view)

        with patch.object(self.db, "revision", side_effect=check_lock):
            key = self.db.assign(receipt, None, review=REVIEW, expected_revision=HistoryStore.revision(newer))
        self.assertEqual(checked, [True])
        self.assertEqual(list(self.db.snapshot()["decisions"]), [key])

    def test_both_orders_retries_after_renaming_and_portable_restore(self):
        for order in ("AB", "BA"):
            archive = self.root / f"{order}.zip"
            database = self.root / f"{order}.sqlite"
            with HistoryStore(database, create=True) as db, TemporaryDirectory() as folder:
                for installation in order:
                    raw = self.a if installation == "A" else self.b
                    path = Path(folder) / f"{installation}.json"
                    path.write_bytes(raw)
                    key = db.import_file(path, installation=installation, kind="coach")
                    path = path.rename(path.with_suffix(".renamed"))
                    self.assertEqual(db.import_file(path, installation=installation, kind="coach"), key)
                    self.assertEqual(path.read_bytes(), db.source_bytes(key))
                before = db.snapshot()
                self.assertEqual(len(before["sources"]), 2)
                self.assertEqual(len(before["sessions"]), 3)
                self.assertEqual(len(before["candidates"]), 1)
                self.assertEqual(len(before["people"]), 2)
                confirm(db)
                saved = db.snapshot()
                self.assertEqual(len(saved["sessions"]), 2)
                self.assertEqual(len(saved["receipts"]), 3)
                self.assertFalse(saved["candidates"])
                short, long = sorted(saved["sessions"].values(), key=lambda r: r["motor_ms"])
                self.assertEqual(short["device_seconds"], long["device_seconds"])
                self.assertEqual((short["motor_ms"], short["attribution"], short["scores"]),
                                 (500, "unknown", []))
                self.assertEqual((long["person"], long["motor_ms"]), (owner(saved), 16000))
                self.assertEqual(len(long["receipts"]), 2)
                self.assertEqual(len(long["scores"]), 1)
                score = long["scores"][0]["report"]
                self.assertEqual((score["coverage_percent"], score["duration_ms"]), (8, 15500))
                db.import_bytes(self.a, kind="coach", installation="A")
                self.assertEqual(saved, db.snapshot())
                db.export(archive)
                with self.assertRaises(FileExistsError):
                    db.export(archive)
            with HistoryStore(database) as reopened:
                self.assertEqual(reopened.snapshot(), saved)
            database.unlink()
            with HistoryStore(self.root / f"restored-{order}", create=True) as restored:
                restored.restore(archive)
                self.assertEqual(saved, restored.snapshot())
                with self.assertRaises(ValueError):
                    restored.restore(archive)
                copy = self.root / f"copy-{order}.zip"
                restored.export(copy)
                self.assertEqual(archive.read_bytes(), copy.read_bytes())

    def test_later_score_adds_evidence_without_changing_session_ids(self):
        early = json.loads(self.b)
        del early["recordings"][0]["checkup"]
        self.db.import_bytes(encoded(early), kind="coach", installation="B")
        before = self.db.snapshot()
        self.db.import_bytes(self.b, kind="coach", installation="B")
        after = self.db.snapshot()
        self.assertEqual(before["sessions"].keys(), after["sessions"].keys())
        self.assertEqual(before["receipts"].keys(), after["receipts"].keys())
        self.assertEqual(len(after["sources"]), 2)
        self.assertEqual(sum(len(r["scores"]) for r in after["sessions"].values()), 1)

    def test_new_receipt_on_preferred_alias_keeps_the_existing_session(self):
        self.load()
        confirm(self.db)
        before = self.db.snapshot()
        updated = json.loads(self.a)
        new = json.loads(self.b)["recordings"][1]
        new["brush_id"] = updated["recordings"][0]["brush_id"]
        updated["recordings"].append(new)
        self.db.import_bytes(encoded(updated), kind="coach", installation="A")
        after = self.db.snapshot()
        self.assertEqual(len(after["receipts"]), 4)
        self.assertEqual({k: r["recording"] for k, r in before["sessions"].items()},
                         {k: r["recording"] for k, r in after["sessions"].items()})

    def test_model_conflicts_with_explicit_or_implicit_he1_score_never_link(self):
        for explicit in (True, False):
            bad = json.loads(self.b)
            if not explicit:
                del bad["recordings"][0]["brush_model_code"]
            bad["recordings"][1]["brush_model_code"] = 7
            for _ in range(2):
                bad["recordings"].reverse()
                with self.assertRaises(ValueError):
                    self.db.import_bytes(encoded(bad), kind="coach", installation="B")
        self.assertFalse(self.db.snapshot()["sources"])
        a, b = json.loads(self.a), json.loads(self.b)
        a["recordings"][0]["brush_model_code"] = 7
        for row in b["recordings"]:
            del row["brush_model_code"]
        self.db.import_bytes(encoded(a), kind="coach", installation="A")
        self.db.import_bytes(encoded(b), kind="coach", installation="B")
        with self.assertRaises(ValueError):
            confirm(self.db)
        self.assertEqual(len(self.db.snapshot()["sessions"]), 3)

    def test_same_local_observation_id_on_two_brushes_stays_separate(self):
        doc = fixture()
        self.db.import_bytes(encoded(doc), kind="coach", installation="A")
        doc["observations"][0]["brush_id"] = json.loads(self.b)["recordings"][0]["brush_id"]
        self.db.import_bytes(encoded(doc), kind="coach", installation="A")
        self.assertEqual(len(self.db.snapshot()["observations"]), 2)

    def test_cannot_commit_an_unexportable_state(self):
        self.db.import_bytes(self.a, kind="coach", installation="A")
        before = self.db.snapshot()
        with patch("hum_local.consolidation_bundle.MAX_OBJECTS", 1), self.assertRaises(ValueError):
            self.db.import_bytes(self.b, kind="coach", installation="B")
        with self.assertRaises(ValueError):
            self.db.assign(next(iter(before["receipts"])), None, review=dict(REVIEW, reason="\ud800"))
        self.assertEqual(self.db.snapshot(), before)
        self.db.export(self.root / "still-ok.zip")

    def test_explicit_unassignment_and_concurrent_edit_survive_merge_and_restore(self):
        self.load()
        before = self.db.snapshot()
        (left, right), = before["candidates"].values()
        first = before["sessions"][left]["receipts"][0]
        second = before["sessions"][right]["receipts"][0]
        a = self.db.assign(first, None, review=REVIEW)
        b = self.db.assign(second, owner(before), review=REVIEW)
        self.assertEqual(self.db.snapshot()["sessions"][left]["attribution"], "unassigned")
        confirm(self.db)
        conflict = self.db.snapshot()
        self.assertIn("review", {s["attribution"] for s in conflict["sessions"].values()})
        portable = self.root / "conflict.zip"
        self.db.export(portable)
        with HistoryStore(self.root / "copy", create=True) as copy:
            copy.restore(portable)
            self.assertEqual(copy.snapshot(), conflict)
            copy.assign(first, None, review=REVIEW, replaces=[a, b])
            resolved = copy.snapshot()
            self.assertEqual(len(resolved["decisions"]), 4)
            self.assertIn("unassigned", {s["attribution"] for s in resolved["sessions"].values()})
            self.assertEqual(resolved["receipts"], before["receipts"])
            self.assertEqual(self.db.snapshot(), conflict)

    def test_reports_observations_and_opaque_frames_are_separate(self):
        self.db.import_bytes(encoded(fixture()), kind="coach", installation="phone")
        recovered = report(duration_ms=123.5, reported_duration="unknown unit")
        self.db.import_bytes(encoded(recovered), kind="recovered", installation="realm")
        recovered["records"][0]["person"] = "new alias"
        self.db.import_bytes(encoded(recovered), kind="recovered", installation="realm")
        self.db.import_bytes(CLASSIC, kind="frame", installation="desk", handle="spare")
        opaque = self.db.import_bytes(UNKNOWN, kind="frame", installation="desk", handle="spare")
        view = self.db.snapshot()
        self.assertEqual(len(view["sessions"]), 2)
        self.assertEqual(len(view["observations"]), 1)
        self.assertEqual(len(view["receipts"]), 4)
        self.assertEqual(len(view["recovered"]), 1)
        versions, = view["recovered"].values()
        self.assertEqual(len(versions), 2)
        for row in versions.values():
            self.assertEqual(row["surfaces"][0]["effective_ms"], 0)
            self.assertEqual(row["duration_ms"], 123.5)
        self.assertTrue(view["sources"][opaque]["warnings"])
        self.assertEqual(UNKNOWN, self.db.source_bytes(opaque))
        archive = self.root / "all.zip"
        self.db.export(archive)
        with HistoryStore(self.root / "restored", create=True) as copy:
            copy.restore(archive)
            self.assertEqual(copy.snapshot(), view)
            self.assertEqual(copy.source_bytes(opaque), UNKNOWN)

    def test_failed_validation_writes_nothing(self):
        self.db.import_bytes(self.a, kind="coach", installation="A")
        before = self.db.snapshot()
        broken = json.loads(self.b)
        broken["recordings"][-1]["sha256"] = "0" * 64
        bad_score = json.loads(self.b)
        row = bad_score["recordings"][0]
        score = json.loads(b64decode(row["checkup"]["report"]))
        row["checkup"] = score_envelope(dict(score, coverage_percent=75))
        for raw in (encoded(broken), encoded(bad_score)):
            with self.assertRaises(ValueError):
                self.db.import_bytes(raw, kind="coach", installation="B")
        for raw in (CLASSIC[:-1], CLASSIC[:-1] + b"\xff"):
            with self.assertRaises(ValueError):
                self.db.import_bytes(raw, kind="frame", installation="B", handle="test")
        self.assertEqual(before, self.db.snapshot())

    def test_sql_failure_rolls_back_sources_objects_and_materialized_index(self):
        self.db.import_bytes(self.a, kind="coach", installation="A")
        before = self.db.snapshot()
        self.db._db.execute("CREATE TEMP TRIGGER fail BEFORE INSERT ON history "
                            "BEGIN SELECT RAISE(ABORT, 'fixture failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.import_bytes(self.b, kind="coach", installation="B")
        self.assertEqual(before, self.db.snapshot())

    def test_semantic_tampering_in_an_intact_zip_refused_before_restore(self):
        self.load()
        confirm(self.db)
        source = self.root / "valid.zip"
        self.db.export(source)
        state, objects = read_bundle(source)
        with HistoryStore(self.root / "other", create=True) as target:
            for name in ("identities", "decisions", "sources"):
                altered = deepcopy(state)
                if name == "decisions":
                    altered[name][0]["alias"] = "unknown"
                else:
                    altered[name].popitem()
                path = self.root / f"{name}.zip"
                write_bundle(path, altered, objects)
                with self.assertRaises(ValueError):
                    target.restore(path)
                self.assertFalse(target.snapshot()["sources"])

    def test_unrelated_existing_files_cannot_be_initialized_or_updated(self):
        path = self.root / "unrelated.sqlite"
        path.write_bytes(b"")
        with self.assertRaises(FileExistsError):
            HistoryStore(path, create=True)
        with self.assertRaises(ValueError):
            HistoryStore(path)
        self.assertEqual(path.read_bytes(), b"")
