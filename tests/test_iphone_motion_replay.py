from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch


LAB = Path(__file__).resolve().parents[1] / "tools" / "android-model-lab"
SPEC = spec_from_file_location("hum_live_iphone_test", LAB / "live.py")
live = module_from_spec(SPEC)
with patch.object(sys, "path", [str(LAB), *sys.path]):
    SPEC.loader.exec_module(live)


def motion(tick, elapsed):
    return {"kind": "motion", "elapsed_ms": elapsed, "raw_hex": struct.pack("<H9h", tick, *range(9)).hex()}


def motor(raw_hex, elapsed):
    return {"kind": "motor", "elapsed_ms": elapsed, "raw_hex": raw_hex}


class IPhoneMotionReplayTests(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.capture = Path(scratch.name) / "motion.json"
        self.document = {"format": "hum-local-motion-capture", "version": 1, "brush_model_code": 6,
                         "started_at_unix_s": 1796327000.25, "left_handed": True, "stop_confirmed": False,
                         "accelerometer_scale": 0.488296, "gyroscope_scale": 61.037018, "magnetometer_scale": 0.0,
                         "events": [motion(65534, 60), motor("210101ff", 66), motion(0, 99),
                                    motor("210100", 99), motion(1, 100), motor("210001", 130),
                                    motion(4, 163), motor("210101", 175), motion(5, 175)]}
        self.command = ["live.py", "archive.xapk", "--lab-apk", "lab.apk", "--serial", "emulator-5586"]

    def write_capture(self, document=None):
        raw = json.dumps(self.document if document is None else document).encode()
        self.capture.write_bytes(raw)
        return raw

    def test_preserves_original_packets_tick_wrap_and_gaps_with_observed_motor_state(self):
        original = self.write_capture()
        packet, samples, provenance = live.load_iphone_motion(self.capture, "UpIncExt")
        self.assertEqual([row["elapsed_ms"] for row in samples], [0, 40, 60, 120, 140])
        self.assertEqual([row["paused"] for row in samples], [True, False, True, True, False])
        self.assertEqual([row["target_zone"] for row in samples], ["UpIncExt"] * 5)
        self.assertEqual([row["raw_hex"] for row in samples],
                         [event["raw_hex"] for event in self.document["events"] if event["kind"] == "motion"])
        self.assertEqual(json.loads(packet), {"version": 1, "accelerometer_scale": 0.488296,
                                             "gyroscope_scale": 61.037018, "samples": samples})
        self.assertEqual(provenance, {"source": "iPhone motion capture", "capture_sha256": sha256(original).hexdigest(),
                                      "capture_stop_confirmed": False, "target_zone": "UpIncExt"})
        self.assertEqual(self.capture.read_bytes(), original)

    def test_rejects_invalid_root_and_event_types_and_packet_values(self):
        changes = (
            {"version": True},
            {"brush_model_code": 7},
            {"left_handed": 1},
            {"stop_confirmed": []},
            {"started_at_unix_s": float("nan")},
            {"accelerometer_scale": -1},
            {"magnetometer_scale": -1},
            {"events": {}},
            {"events": [True]},
            {"events": [motion(8, True)]},
            {"events": [motion(8, -1)]},
            {"events": [motion(8, 10), motion(9, 9)]},
            {"events": [motor("220101", 10), motion(8, 11)]},
            {"events": [motor("210101" + "00" * 510, 10), motion(8, 11)]},
            {"events": [dict(motion(65534, 10), raw_hex=motion(65534, 10)["raw_hex"].upper())]},
            {"events": [dict(motion(8, 10), raw_hex="00")]},
            {"events": [dict(motion(8, 10), kind=[])]},
            {"events": [motor("210101", 1)]},
        )
        for invalid in changes:
            with self.subTest(invalid=invalid):
                self.write_capture(self.document | invalid)
                with self.assertRaises(ValueError):
                    live.load_iphone_motion(self.capture, "UpIncExt")

    def test_rejects_duplicate_ticks_backwards_ticks_and_excessive_replay_elapsed(self):
        for ticks, message in (
            ([10, 10], "duplicate or out-of-order"),
            ([10, 9], "duplicate or out-of-order"),
            ([10, 32778], "duplicate or out-of-order"),
            ([10, 15011], "sample time"),
        ):
            with self.subTest(ticks=ticks):
                self.write_capture(self.document | {"events": [motion(tick, i) for i, tick in enumerate(ticks)]})
                with self.assertRaisesRegex(ValueError, message):
                    live.load_iphone_motion(self.capture, "UpIncExt")

    def test_rejects_duplicate_fields_and_oversize_capture(self):
        source = self.write_capture()
        self.capture.write_bytes(source.replace(b'"version": 1', b'"version": 1, "version": 1', 1))
        with self.assertRaisesRegex(ValueError, "repeats a JSON field"):
            live.load_iphone_motion(self.capture, "UpIncExt")
        with self.capture.open("wb") as destination:
            destination.truncate(live.MAX_INPUT_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "exceeds the replay limit"):
            live.load_iphone_motion(self.capture, "UpIncExt")

    def test_cli_requires_target_only_with_capture_and_a_single_input(self):
        for flags, message in (
            (["--iphone-motion", str(self.capture)], "requires --target-zone"),
            (["--target-zone", "UpIncExt"], "requires --iphone-motion"),
            (["--iphone-motion", str(self.capture), "--fixture", "paused"], "not allowed"),
        ):
            with self.subTest(flags=flags):
                error = StringIO()
                with (patch.object(sys, "argv", self.command + flags), redirect_stderr(error),
                      patch.object(live, "AndroidReplay") as guest, self.assertRaises(SystemExit) as failure):
                    live.main()
                self.assertEqual(failure.exception.code, 2)
                self.assertIn(message, error.getvalue())
                guest.assert_not_called()

    def test_cli_replays_only_the_converted_packet_and_reports_separate_hashes(self):
        document = deepcopy(self.document)
        document["stop_confirmed"] = True
        original = self.write_capture(document)
        output = StringIO()
        archive_members = (b"archived apk", b"archived library")

        def replay(lab_apk, inputs, *, live):
            self.assertTrue(live)
            self.assertEqual(lab_apk, Path("lab.apk"))
            self.assertEqual(inputs[:2], archive_members)
            converted = inputs[2]
            samples = json.loads(converted)["samples"]
            return {"motion_sha256": sha256(converted).hexdigest(), "brush_model": "HE1",
                    "sample_count": len(samples), "paused_sample_count": sum(row["paused"] for row in samples),
                    "updates": []}

        flags = ["--iphone-motion", str(self.capture), "--target-zone", "UpIncExt"]
        with (patch.object(sys, "argv", self.command + flags), redirect_stdout(output),
              patch.object(live, "archived_code", return_value=archive_members),
              patch.object(live.AndroidReplay, "replay", side_effect=replay)):
            live.main()
        result = json.loads(output.getvalue())
        self.assertEqual(result["source"], "iPhone motion capture")
        self.assertEqual(result["capture_sha256"], sha256(original).hexdigest())
        self.assertNotEqual(result["capture_sha256"], result["motion_sha256"])
        self.assertIs(result["capture_stop_confirmed"], True)
        self.assertEqual(result["target_zone"], "UpIncExt")
