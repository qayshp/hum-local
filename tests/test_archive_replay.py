from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from zlib import crc32

from hum_local.history_archive import open_for_capture, record_frame
from hum_local.stored_file import decode_stored_file
from hum_local.surfaces import default_checkup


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
