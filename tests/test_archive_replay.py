from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from zlib import crc32

from hum_local.history_archive import open_for_capture, record_frame
from hum_local.stored_file import decode_stored_file
from hum_local.surfaces import default_checkup
from test_iphone_coach_history import scored_backup


LAB = Path(__file__).resolve().parents[1] / "tools" / "android-model-lab"
REPLAY_SPEC = spec_from_file_location("hum_archive_replay_test", LAB / "replay.py")
replay = module_from_spec(REPLAY_SPEC)
REPLAY_SPEC.loader.exec_module(replay)


class ArchiveReplayTests(TestCase):
    def test_replay_saves_one_score_for_duplicate_reads_and_can_resume_after_failure(self):
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "brush.sqlite3"
            first = replay.stock_classic_frame()
            second = replay.stock_classic_frame(decode_stored_file(first).timestamp_seconds + 1)
            unknown = bytes([254]) + first[1:-4]
            unknown += crc32(unknown).to_bytes(4, "little")
            with open_for_capture(archive, "invented-Hum-Electric") as connection:
                for frame in (first, first, unknown, second):
                    record_frame(connection, frame, count=4)

            args = SimpleNamespace(archive=archive, receipt=None, xapk="original.xapk",
                                   adb="adb", adb_port=5037, serial="emulator-5586", lab_apk="lab.apk")
            data = json.loads((Path(__file__).parent / "fixtures" / "native-processed-v1.json").read_text(
                encoding="utf-8"))
            processed = data.get("processed_data", data)
            streams = [b"archived app", b"archived library"]

            def native_report(frame):
                return {
                    "brush_model": "HE1",
                    "frame_sha256": sha256(frame).hexdigest(),
                    "timestamp_seconds": decode_stored_file(frame).timestamp_seconds,
                    "duration_ms": 15500,
                    "coverage_percent": default_checkup(data)["coverage_percent"],
                    "processed_data": processed,
                }

            with (patch.object(replay, "archived_code", return_value=streams) as code,
                  patch.object(replay.AndroidReplay, "replay", side_effect=[
                      native_report(first), ValueError("emulator stopped"), native_report(second),
                  ]) as android):
                with self.assertRaisesRegex(ValueError, "Receipt 4.*emulator stopped"):
                    replay.score_archive(args)
                results = replay.score_archive(args)["receipts"]
                self.assertEqual([(result["receipt_id"], result["state"]) for result in results],
                                 [(1, "already_saved"), (3, "unscorable"), (4, "saved")])
                self.assertEqual([call.args for call in android.call_args_list], [
                    (args.lab_apk, (*streams, frame)) for frame in (first, second, second)
                ])
                self.assertEqual(code.call_count, 2)

                args.receipt = 2
                self.assertEqual(replay.score_archive(args)["receipts"][0]["state"], "already_saved")
                self.assertEqual(android.call_count, 3)


class PhoneBackupReplayTests(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "iphone.json"
        self.output = self.root / "scored.json"
        self.document, _ = scored_backup()
        scored, other = self.document["recordings"]
        other["brush_model_code"] = 7
        known, legacy = (dict(scored, brush_id=f"f{i}000000-0000-4000-8000-000000000001") for i in (1, 2))
        known.pop("checkup")
        legacy.pop("checkup")
        known["brush_model_code"] = 6
        self.document["recordings"] += [known, legacy]
        self.source.write_text(json.dumps(self.document), encoding="utf-8")
        self.original_bytes = self.source.read_bytes()
        self.command = ["replay.py", "archive.xapk", "--lab-apk", "lab.apk", "--serial", "emulator-5586"]
        self.counts = dict(recordings=4, scores_added=1, scores_kept=1, other_model=1, unidentified=1,
                           unsupported=0, failed_scores=0)

    def fake_guest(self, lab_apk, model, source, staged, *, include_unlabeled):
        self.assertEqual(lab_apk, Path("lab.apk"))
        self.assertEqual(model, (b"apk", b"library"))
        self.assertNotEqual(source, self.source)
        self.assertEqual(source.read_bytes(), self.original_bytes)
        scored = deepcopy(self.document)
        old, _, known, legacy = scored["recordings"]
        known["checkup"] = old["checkup"]
        summary = self.counts.copy()
        if include_unlabeled:
            legacy["checkup"] = old["checkup"]
            summary.update(scores_added=2, unidentified=0)
        staged.write_text(json.dumps(scored), encoding="utf-8")
        return summary

    def invoke(self, *, flags=(), guest=None):
        if guest is None:
            guest = self.fake_guest
        captured = StringIO()
        arguments = [*self.command, "--phone-backup", str(self.source), "--output", str(self.output), *flags]
        with (patch.object(sys, "argv", arguments), redirect_stdout(captured),
              patch.object(replay, "archived_code", return_value=(b"apk", b"library")),
              patch.object(replay.AndroidReplay, "replay_phone_backup", side_effect=guest)):
            replay.main()
        return json.loads(captured.getvalue())

    def test_batch_writes_only_verified_copy_and_reports_compact_counts(self):
        for include_unlabeled in (False, True):
            with self.subTest(include_unlabeled=include_unlabeled):
                flags = ("--include-unlabeled-he1",) if include_unlabeled else ()
                counts = self.invoke(flags=flags)
                expected = self.counts.copy()
                if include_unlabeled:
                    expected.update(scores_added=2, unidentified=0)
                self.assertEqual(counts, expected)
                self.assertEqual(self.source.read_bytes(), self.original_bytes)
                result = json.loads(self.output.read_bytes())
                if os.name != "nt":
                    self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)
                self.assertEqual(result["people"], self.document["people"])
                self.assertEqual(result["recordings"][0:2], self.document["recordings"][0:2])
                self.assertIsNotNone(result["recordings"][2].get("checkup"))
                self.assertEqual("checkup" in result["recordings"][3], include_unlabeled)
                self.output.unlink()
                self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_bad_output_is_discarded_and_original_remains_unchanged(self):
        def corrupt_output(*args, **kwargs):
            counts = self.fake_guest(*args, **kwargs)
            staged = args[3]
            result = json.loads(staged.read_bytes())
            result["recordings"][2]["brush_name"] = "Unrelated brush"
            staged.write_text(json.dumps(result), encoding="utf-8")
            return counts

        errors = StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as failed:
            self.invoke(guest=corrupt_output)
        self.assertEqual(failed.exception.code, 1)
        self.assertIn("changed an original recording", errors.getvalue())
        self.assertEqual(self.source.read_bytes(), self.original_bytes)
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_output_path_created_during_replay_is_never_replaced(self):
        def create_competing_file(*args, **kwargs):
            result = self.fake_guest(*args, **kwargs)
            self.output.write_bytes(b"competing file")
            return result

        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as failed:
            self.invoke(guest=create_competing_file)
        self.assertEqual(failed.exception.code, 1)
        self.assertEqual(self.output.read_bytes(), b"competing file")
        self.assertCountEqual(self.root.iterdir(), [self.source, self.output])

    def test_offline_guest_transfer_is_checked_and_cleaned_up_after_failure(self):
        guest = replay.AndroidReplay("adb", 5037, "emulator-5586")
        def shell(command, **options):
            if "wc -c" in command:
                return SimpleNamespace(stdout=b"100")
            if command.endswith("/scored-history.json") and " cat " in command:
                options["stdout"].write(b"partial")

        with (patch.object(guest, "check_guest") as check,
              patch.object(guest, "command"),
              patch.object(guest, "shell", side_effect=shell) as adb,
              patch.object(guest, "wait_result", return_value=self.counts)):
            with self.assertRaisesRegex(ValueError, "transfer was incomplete"):
                guest.replay_phone_backup("lab.apk", (b"apk", b"library"), self.source, self.output,
                                         include_unlabeled=True)
        check.assert_called_once_with()
        commands = [call.args[0] for call in adb.call_args_list]
        self.assertTrue(any("history-input.json" in command for command in commands))
        self.assertTrue(any("--ez phone_backup true --ez include_unidentified true" in command
                            for command in commands))
        self.assertFalse(any("pm grant" in command for command in commands))
        self.assertEqual(commands[-2:], [f"am force-stop {replay.PACKAGE}",
                                         f"run-as {replay.PACKAGE} rm -rf {guest.directory}"])

    def test_phone_flags_require_new_output_and_are_exclusive_with_other_inputs(self):
        for options, expected in (
            (["--phone-backup", str(self.source)], "requires --output"),
            (["--include-unlabeled-he1"], "requires --phone-backup"),
            (["--phone-backup", str(self.source), "--record", "brush.bin"], "not allowed with argument"),
        ):
            with self.subTest(options=options):
                errors = StringIO()
                with (patch.object(sys, "argv", [*self.command, *options]), redirect_stderr(errors),
                      self.assertRaises(SystemExit) as failed):
                    replay.main()
                self.assertEqual(failed.exception.code, 2)
                self.assertIn(expected, errors.getvalue())
