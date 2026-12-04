from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from hum_local.labels import annotate


def packet(elapsed, tick):
    data = struct.pack("<H9h", tick, -100, 2, 3, 4, 5, 6, 7, 8, 9)
    return {"profile": "blue", "elapsed_s": elapsed, "hex": data.hex()}


class ObserverLabels(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.capture = folder / "trial.jsonl"
        self.csv = folder / "times.csv"
        self.out = folder / "labeled.jsonl"

    def inputs(self, packets, intervals):
        self.capture.write_text("".join(json.dumps(row) + "\n" for row in packets), encoding="utf-8")
        self.csv.write_text(intervals, encoding="utf-8")

    def annotate(self):
        return annotate(self.capture, self.csv, self.out, "session-1")

    def test_observations_preserve_wrong_prompt_scale_grouping_and_boundary(self):
        factors = {"accel": .25, "gyro": .5, "magnetometer": 2}
        self.inputs([{"event": "sensor_scales", "profile": "blue", "hand": "left", "factors": factors},
                     packet(.02, 65534), packet(.04, 65535), packet(.06, 0),
                     packet(.08, 1), packet(.10, 2)],
                    "start_s,end_s,actual_zone,prompted_zone\n"
                    ".04,.08,UpIncExt,LoIncExt\n.08,.10,LoIncInt,\n.25,.5,LoMolLeExt,\n")
        original = self.capture.read_bytes()
        self.assertEqual(self.annotate()["labeled_samples"], 3)
        self.assertEqual(self.capture.read_bytes(), original)
        metadata, first, wrap, next_interval, *stats = [
            json.loads(line) for line in self.out.read_text(encoding="utf-8").splitlines()]
        self.assertEqual((metadata["factors"], metadata["hand"]), (factors, "left"))
        self.assertEqual((first["actual_zone"], first["prompted_zone"]), ("UpIncExt", "LoIncExt"))
        self.assertEqual((first["accel"], first["magnetometer"]), ([-100, 2, 3], [7, 8, 9]))
        self.assertEqual((first["session"], first["profile"]), ("session-1", "blue"))
        self.assertEqual((wrap["tick"], wrap["segment"]), (0, 1))
        self.assertEqual((next_interval["interval"], next_interval["actual_zone"]), (2, "LoIncInt"))
        self.assertNotIn("prompted_zone", next_interval)
        self.assertEqual([row["samples"] for row in stats], [2, 1, 0])
        self.assertIsNone(stats[-1]["first_elapsed_s"])

    def test_discontinuities_split_segments_without_inventing_samples(self):
        self.inputs([packet(0, 10), packet(.02, 12), packet(.04, 13),
                     {"profile": "blue", "elapsed_s": .05, "hex": "ff"},
                     packet(.06, 14), packet(1, 15)],
                    "start_s,end_s,actual_zone\n0,2,UpIncExt\n")
        self.assertEqual(self.annotate()["unknown_packets_in_capture"], 1)
        *samples, summary = map(json.loads, self.out.read_text(encoding="utf-8").splitlines())
        self.assertEqual([row["segment"] for row in samples], [1, 2, 2, 3, 4])
        self.assertEqual((summary["samples"], summary["unknown_packets"]), (5, 1))

    def test_late_invalid_record_and_overlapping_intervals_publish_nothing(self):
        csv = "start_s,end_s,actual_zone\n0,2,LoIncInt\n"
        bad_rows = [[packet(1, 2), packet(0, 3)],
                    [packet(1, 2), {**packet(1.02, 3), "profile": "green"}],
                    [packet(1, 2), {**packet(1.02, 3), "tick": 4}]]
        cases = [(rows, csv) for rows in bad_rows] + [
            ([packet(0, 10)], csv + "1,3,UpIncInt\n"),
            ([packet(0, 10)], csv.replace("LoIncInt", "predicted")),
            ([packet(3, 10)], csv)]
        for rows, intervals in cases:
            with self.subTest(rows=rows, intervals=intervals):
                self.inputs(rows, intervals)
                with self.assertRaises(ValueError):
                    self.annotate()
                self.assertFalse(self.out.exists())
                self.assertEqual(list(self.out.parent.glob(".hum-labels-*")), [])

    def test_refuses_existing_destination(self):
        self.inputs([packet(0, 1)], "start_s,end_s,actual_zone\n0,1,LoIncInt\n")
        self.out.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            self.annotate()
        self.assertEqual(self.out.read_bytes(), b"keep")


class IPhoneObserverLabels(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.capture = folder / "trial.json"
        self.csv = folder / "times.csv"
        self.out = folder / "labeled.jsonl"

    def iphone_inputs(self, events, intervals, *, version=2):
        capture = {"format": "hum-local-motion-capture", "version": version, "brush_model_code": 6,
                   "left_handed": True, "stop_confirmed": False, "started_at_unix_s": 1760000000,
                   "accelerometer_scale": .25, "gyroscope_scale": .5, "magnetometer_scale": 0,
                   "events": events}
        self.capture.write_bytes(json.dumps(capture).encode())
        self.csv.write_text(intervals, encoding="utf-8")

    @staticmethod
    def motor(elapsed_ms, on):
        return {"kind": "motor", "elapsed_ms": elapsed_ms, "raw_hex": "210101" if on else "210100"}

    @staticmethod
    def motion(elapsed_ms, tick, prompt=None):
        event = {"kind": "motion", "elapsed_ms": elapsed_ms, "raw_hex": packet(0, tick)["hex"]}
        if prompt is not None:
            event["target_zone"] = prompt
        return event

    def annotate_phone(self):
        return annotate(self.capture, self.csv, self.out, "phone-session", profile="test-handle")

    def test_guided_labels_follow_host_clock_and_split_at_observed_boundaries(self):
        motion, motor = self.motion, self.motor
        upper, lower, observed = "UpIncExt", "LoIncExt", "UpMolLeExt"
        self.iphone_inputs([
            motion(40, 65533, upper), motion(100, 65534, upper), motor(100, True),
            motion(100, 65535, upper), motion(110, 0, upper),
            motor(120, False), motor(122, True), motion(130, 1, upper),
            motor(140, False), motion(140, 2, upper), motor(145, True), motion(150, 3, upper),
            motion(160, 5, upper), motion(170, 6, lower), motion(430, 7, lower),
            motion(450, 8), motion(510, 9),
        ], f"start_s,end_s,actual_zone\n.100,.450,{observed}\n.450,.510,{lower}\n")
        original = self.capture.read_bytes()
        report = self.annotate_phone()
        self.assertEqual(self.capture.read_bytes(), original)
        self.assertEqual(report["motor_off_samples_in_intervals"], 2)
        self.assertEqual(report["capture_sha256"], sha256(original).hexdigest())
        self.assertEqual(report["labeled_samples"], 8)
        metadata, *rows = map(json.loads, self.out.read_text(encoding="utf-8").splitlines())
        self.assertEqual(metadata["hand"], "left")
        self.assertEqual(metadata["factors"], {"accel": .25, "gyro": .5, "magnetometer": 0})
        self.assertEqual(metadata["capture_sha256"], report["capture_sha256"])
        self.assertFalse(metadata["capture_stop_confirmed"])
        samples, summaries = rows[:-2], rows[-2:]
        self.assertEqual([row["tick"] for row in samples], [65535, 0, 1, 3, 5, 6, 7, 8])
        self.assertEqual([row["segment"] for row in samples], [1, 1, 2, 3, 4, 5, 6, 1])
        self.assertEqual([row.get("prompted_zone") for row in samples], [upper] * 5 + [lower] * 2 + [None])
        self.assertEqual([row["actual_zone"] for row in samples], [observed] * 7 + [lower])
        self.assertEqual((samples[0]["elapsed_s"], samples[0]["sensor_elapsed_ms"]), (.1, 40))
        self.assertEqual((samples[6]["elapsed_s"], samples[6]["sensor_elapsed_ms"]), (.430, 200))
        self.assertEqual((samples[0]["accel"], samples[0]["gyro"]), ([-100, 2, 3], [4, 5, 6]))
        self.assertEqual([(r["samples"], r["segments"]) for r in summaries], [(7, 6), (1, 1)])

    def test_version_one_uses_only_the_explicit_optional_observer_prompt(self):
        self.iphone_inputs([self.motor(0, True), self.motion(10, 20), self.motion(20, 21)],
                          "start_s,end_s,actual_zone,prompted_zone\n0,.02,UpIncExt,LoIncExt\n.02,1,UpIncExt,\n",
                          version=1)
        self.assertEqual(self.annotate_phone()["capture_version"], 1)
        _, first, second, *_ = map(json.loads, self.out.read_text(encoding="utf-8").splitlines())
        self.assertEqual((first["prompted_zone"], first["actual_zone"]), ("LoIncExt", "UpIncExt"))
        self.assertNotIn("prompted_zone", second)

    def test_conflicting_guided_prompt_and_motor_off_capture_publish_nothing(self):
        self.iphone_inputs([self.motor(0, True), self.motion(20, 1, "UpIncExt"),
                            self.motion(40, 2, "LoIncExt")],
                           "start_s,end_s,actual_zone,prompted_zone\n0,1,LoIncExt,UpIncExt\n")
        with self.assertRaisesRegex(ValueError, "differs from the recorded iPhone prompt"):
            self.annotate_phone()
        self.assertFalse(self.out.exists())
        self.iphone_inputs([self.motion(20, 1, "UpIncExt")], "start_s,end_s,actual_zone\n0,1,UpIncExt\n")
        with self.assertRaisesRegex(ValueError, "No valid IMU packets"):
            self.annotate_phone()
        self.assertFalse(self.out.exists())
        self.assertEqual(list(self.out.parent.glob(".hum-labels-*")), [])
