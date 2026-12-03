from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.history_archive import (
    archived_frames,
    archived_scored_frames,
    main,
    open_for_capture,
    read_archive,
    read_recorded_frame,
    record_frame,
    save_model_score,
)
from hum_local.legacy_history import ZONES
from hum_local.transport import handle_alias
from test_history_archive import classic


STAMP = 1800000000
HANDLE = "invented-brush"


def offline_report(frame):
    processed = {"version": 1, **{zone: {"expected_time": 50, "passes": []} for zone in ZONES}}
    processed["LoMolLeOcc"]["passes"] = [{"pass_datetime": 0, "effective_time": 4}]
    return {"brush_model": "HE1", "frame_sha256": sha256(frame).hexdigest(),
            "timestamp_seconds": STAMP, "duration_ms": 400, "motor_on_ms": 500,
            "coverage_percent": 1, "processed_data": processed}


class ArchiveScores(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "saved.sqlite3"
        self.frame = classic(STAMP)
        self.report = offline_report(self.frame)
        with open_for_capture(self.path, HANDLE) as connection:
            for frame in (self.frame, self.frame, classic(STAMP + 1)):
                record_frame(connection, frame, count=1)

    def test_old_archive_and_repeated_frames_keep_their_original_receipts(self):
        original = read_archive(self.path)
        old_frames = list(archived_frames(self.path))
        self.assertEqual(list(archived_scored_frames(self.path)), [(*row, None) for row in old_frames])
        self.assertEqual(read_recorded_frame(self.path, 2), self.frame)

        self.assertEqual(save_model_score(self.path, 2, self.report),
                         {"receipt_id": 2, "coverage_percent": 1, "state": "saved"})
        self.assertEqual(save_model_score(self.path, 1, self.report)["state"], "already_saved")
        self.assertEqual(read_archive(self.path), original)
        self.assertEqual(list(archived_frames(self.path)), old_frames)

        first, repeat, other = archived_scored_frames(self.path)
        self.assertEqual(first, (handle_alias(HANDLE), 1, sha256(self.frame).digest(), self.frame, self.report))
        self.assertEqual(repeat[-1], self.report)
        self.assertIsNone(other[-1])

    def test_scores_do_not_cross_handle_archives_with_identical_original_bytes(self):
        other = self.path.with_name("other.sqlite3")
        with open_for_capture(other, "another-brush") as connection:
            record_frame(connection, self.frame, count=1)
        save_model_score(self.path, 1, self.report)

        original, = archived_scored_frames(other)
        self.assertEqual(original, (handle_alias("another-brush"), 1, sha256(self.frame).digest(), self.frame, None))

    def test_rejects_mismatches_before_creating_an_attachment(self):
        before = self.path.read_bytes()
        for field, value, error in (
            ("frame_sha256", "0" * 64, "SHA-256"),
            ("brush_model", "HB1", "HE1"),
            ("timestamp_seconds", STAMP + 1, "timestamp_seconds"),
            ("motor_on_ms", 400, "motor_on_ms"),
            ("duration_ms", True, "duration_ms"),
            ("coverage_percent", 2, "surface passes"),
            ("coverage_percent", 101, "0 to 100"),
            ("processed_data", {"version": 1, "LoMolLeOcc": self.report["processed_data"]["LoMolLeOcc"]}, "16 zones"),
        ):
            with self.subTest(field=field, value=value):
                with self.assertRaisesRegex(ValueError, error):
                    save_model_score(self.path, 1, {**self.report, field: value})
        self.assertEqual(self.path.read_bytes(), before)

    def test_conflicting_score_is_retained_and_tampered_saved_score_is_not_shown(self):
        save_model_score(self.path, 1, self.report)
        with self.assertRaisesRegex(ValueError, "different model score"):
            save_model_score(self.path, 1, {**self.report, "duration_ms": 450})
        self.assertEqual(next(archived_scored_frames(self.path))[-1], self.report)

        bad_report = json.dumps({**self.report, "motor_on_ms": 400})
        with closing(sqlite3.connect(self.path)) as database, database:
            database.execute("UPDATE model_score SET report = ?", (bad_report,))
        with self.assertRaisesRegex(ValueError, "receipt 1 has an invalid model score.*motor_on_ms"):
            list(archived_scored_frames(self.path))
        self.assertEqual(read_recorded_frame(self.path, 1), self.frame)
        self.assertEqual(len(list(archived_frames(self.path))), 3)

    def test_attach_score_cli_accepts_a_saved_report_and_rejects_oversized_input(self):
        path = self.path.with_name("replay.json")
        path.write_text(json.dumps(self.report), encoding="utf-8")
        params = ["attach-score", str(self.path), "1", str(path)]
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(params), 0)
        self.assertEqual(json.loads(output.getvalue())["state"], "saved")

        path.write_bytes(b" " * (1024 * 1024 + 1))
        errors = StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as exception:
            main(params)
        self.assertEqual(exception.exception.code, 1)
        self.assertIn("1 MiB", errors.getvalue())
        self.assertEqual(next(archived_scored_frames(self.path))[-1], self.report)
