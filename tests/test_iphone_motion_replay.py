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

from hum_local.iphone_motion import read_iphone_capture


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

    def guided_document(self):
        document = deepcopy(self.document)
        document["version"] = 2
        for index in (2, 4, 6):
            document["events"][index]["target_zone"] = "UpIncExt"
        document["events"][8]["target_zone"] = "LoMolLeOcc"
        document["events"].append(motion(6, 179))
        return document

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

    def test_shared_reader_preserves_arrival_clock_and_between_sample_motor_transitions(self):
        document = self.document | {"version": 2, "left_handed": False, "stop_confirmed": True, "events": [
            motion(65535, 20), motor("210101", 20), dict(motion(0, 20), target_zone="UpIncExt"),
            motor("210101", 20), dict(motion(1, 20), target_zone="UpIncExt"),
            motor("210100", 21), motor("210101", 21), dict(motion(2, 21), target_zone="LoMolLeOcc"),
            motor("210000", 21), motion(3, 21),
        ]}
        original = self.write_capture(document)
        capture = read_iphone_capture(self.capture)
        self.assertEqual((capture.version, capture.stop_confirmed, capture.hand), (2, True, "right"))
        self.assertEqual(capture.capture_sha256, sha256(original).hexdigest())
        self.assertEqual([sample.arrival_ms for sample in capture.samples], [20, 20, 20, 21, 21])
        self.assertEqual([sample.sensor_elapsed_ms for sample in capture.samples], [0, 20, 40, 60, 80])
        self.assertEqual([sample.paused for sample in capture.samples], [True, False, False, False, True])
        self.assertEqual([sample.motor_epoch for sample in capture.samples], [0, 1, 1, 3, 4])
        self.assertEqual([sample.target_zone for sample in capture.samples],
                         [None, "UpIncExt", "UpIncExt", "LoMolLeOcc", None])
        self.assertEqual(capture.samples[1].sample.accel, (0, 1, 2))

    def test_replays_recorded_targets_and_trims_only_the_unlabeled_edges(self):
        document = self.guided_document()
        original = self.write_capture(document)
        packet, samples, provenance = live.load_iphone_motion(self.capture)
        self.assertEqual([row["elapsed_ms"] for row in samples], [0, 20, 80, 100])
        self.assertEqual([row["paused"] for row in samples], [False, True, True, False])
        self.assertEqual([row["target_zone"] for row in samples], ["UpIncExt"] * 3 + ["LoMolLeOcc"])
        self.assertEqual([row["raw_hex"] for row in samples],
                         [event["raw_hex"] for event in document["events"] if "target_zone" in event])
        self.assertEqual(json.loads(packet)["samples"], samples)
        self.assertEqual(provenance, {
            "source": "iPhone guided motion capture",
            "capture_sha256": sha256(original).hexdigest(),
            "capture_stop_confirmed": False,
            "skipped_unlabeled_samples": 2,
            "target_zones": ["UpIncExt", "LoMolLeOcc"],
            "target_transitions": [
                {"sample_index": 0, "elapsed_ms": 0, "target_zone": "UpIncExt"},
                {"sample_index": 3, "elapsed_ms": 100, "target_zone": "LoMolLeOcc"},
            ],
        })
        self.assertEqual(self.capture.read_bytes(), original)

    def test_guided_replay_rejects_empty_or_interrupted_labels_and_invalid_targets(self):
        self.write_capture(self.document | {"version": 2})
        with self.assertRaisesRegex(ValueError, "no motion with a recorded target"):
            live.load_iphone_motion(self.capture)

        document = self.guided_document()
        del document["events"][4]["target_zone"]
        self.write_capture(document)
        with self.assertRaisesRegex(ValueError, "no target between recorded prompts"):
            live.load_iphone_motion(self.capture)

        for invalid in ("UpOutside", False, []):
            with self.subTest(invalid=invalid):
                document = self.guided_document()
                document["events"][4]["target_zone"] = invalid
                self.write_capture(document)
                with self.assertRaisesRegex(ValueError, "invalid target surface"):
                    live.load_iphone_motion(self.capture)

        document = self.guided_document()
        document["events"][3]["target_zone"] = "UpIncExt"
        self.write_capture(document)
        with self.assertRaisesRegex(ValueError, "target belongs on an iPhone motion packet"):
            live.load_iphone_motion(self.capture)

    def test_ticks_remain_validated_in_packets_trimmed_from_guided_replay(self):
        document = self.guided_document()
        document["events"][-1] = motion(5, 179)
        self.write_capture(document)
        with self.assertRaisesRegex(ValueError, "duplicate or out-of-order"):
            live.load_iphone_motion(self.capture)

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
            {"events": [motion(8, 1 << 63)]},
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

    def test_shared_reader_rejects_excessive_json_nesting(self):
        self.write_capture()
        with (patch("hum_local.iphone_motion.json.loads", side_effect=RecursionError),
              self.assertRaisesRegex(ValueError, "nested too deeply")):
            read_iphone_capture(self.capture)

    def test_cli_requires_target_only_with_capture_and_a_single_input(self):
        self.write_capture()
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

    def test_cli_rejects_relabeling_a_guided_capture(self):
        self.write_capture(self.guided_document())
        flags = ["--iphone-motion", str(self.capture), "--target-zone", "UpIncExt"]
        error = StringIO()
        with (patch.object(sys, "argv", self.command + flags), redirect_stderr(error),
              patch.object(live, "AndroidReplay") as guest, self.assertRaises(SystemExit) as failure):
            live.main()
        self.assertEqual(failure.exception.code, 2)
        self.assertIn("Omit --target-zone", error.getvalue())
        guest.assert_not_called()

    def test_cli_replays_a_guided_capture_without_an_override(self):
        original = self.write_capture(self.guided_document())
        output = StringIO()

        def replay(lab_apk, inputs, *, live):
            self.assertTrue(live)
            packet = inputs[-1]
            samples = json.loads(packet)["samples"]
            self.assertEqual([sample["target_zone"] for sample in samples], ["UpIncExt"] * 3 + ["LoMolLeOcc"])
            sample = samples[-1]
            callback = {"sample_index": 3, **sample, "tick": 5, "reported_zone": "LoMolLeOcc",
                        "zone_correct": True, "prompt_credit": True}
            return {"motion_sha256": sha256(packet).hexdigest(), "brush_model": "HE1",
                    "sample_count": 4, "paused_sample_count": 2, "updates": [callback]}

        flags = ["--iphone-motion", str(self.capture)]
        with (patch.object(sys, "argv", self.command + flags), redirect_stdout(output),
              patch.object(live, "archived_code", return_value=(b"apk", b"library")),
              patch.object(live.AndroidReplay, "replay", side_effect=replay)):
            live.main()
        result = json.loads(output.getvalue())
        self.assertEqual(result["source"], "iPhone guided motion capture")
        self.assertEqual(result["capture_sha256"], sha256(original).hexdigest())
        self.assertEqual(result["target_zones"], ["UpIncExt", "LoMolLeOcc"])
        self.assertEqual(result["skipped_unlabeled_samples"], 2)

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
