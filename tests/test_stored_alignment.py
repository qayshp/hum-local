from contextlib import redirect_stdout
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase

import test_hardware_motion
from hum_local.protocol import characteristic
from hum_local.stored_alignment import compare_trial, main
from test_stored_file import fixture


MOTOR = characteristic(4, 2)


def classic(mask):
    body = bytearray()
    for start in range(0, len(mask), 8):
        block = mask[start:start + 8]
        body.append(sum(active << index for index, active in enumerate(block)))
        body.extend(bytes(len(block) * 8))
    return fixture(1, 2, len(mask), body)


def write_motor_log(path):
    rows = [dict(event="begin", elapsed_s=0, profile="trial")]
    for time, packet, kind, motor_s in (
        (5.60, "210101", "started", 0),
        (7.10, "210100", "paused", 1.50),
        (8.12, "210101", "resumed", 1.50),
        (9.15, "210100", "paused", 2.53),
        (9.60, "210000", "ended", 2.53),
    ):
        rows.append(dict(event="packet", elapsed_s=time, profile="trial", uuid=MOTOR, hex=packet))
        rows.append(dict(event="coach", elapsed_s=time, profile="trial", kind=kind, elapsed_seconds=motor_s))
    rows.append(dict(event="end", elapsed_s=9.61, profile="trial", connected=True))
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


class StoredAlignmentTests(TestCase):
    def test_cli_finds_a_conditional_origin_from_internal_edges_only(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            frame = root / "first.brush"
            motor = root / "motor.jsonl"
            original = classic([0, 1, 1, 1, 0, 0, 1, 1, 0])
            frame.write_bytes(original)
            write_motor_log(motor)
            before = motor.read_bytes()
            stdout = StringIO()
            with redirect_stdout(stdout):
                code = main([str(frame), str(motor), "--max-host-delay", "0.20", "--stored-edge-uncertainty", "0.10"])
            self.assertEqual(code, 0)
            report = json.loads(stdout.getvalue())
            self.assertEqual(report["state"], "compatible")
            self.assertEqual((Decimal(report["offset_min_s"]), Decimal(report["offset_max_s"])),
                             (Decimal("4.82"), Decimal("5.20")))
            self.assertEqual(report["frame_sha256"], sha256(original).hexdigest())
            self.assertEqual(Decimal(report["observed_motor_on_s"]), Decimal("2.53"))
            self.assertEqual(Decimal(report["stored_active_s"]), Decimal("2.5"))
            self.assertEqual(Decimal(report["observed_final_motor_off_s"]), Decimal("9.15"))
            self.assertEqual(Decimal(report["observed_session_end_s"]), Decimal("9.60"))
            self.assertEqual([edge["kind"] for edge in report["live_pause_edges"]], ["pause", "resume"])
            self.assertEqual([Decimal(edge["time_s"]) for edge in report["stored_pause_edges"]],
                             [Decimal("2"), Decimal("3")])
            self.assertEqual((frame.read_bytes(), motor.read_bytes()), (original, before))

    def test_fails_for_invalid_crc_or_recording_without_an_active_sample(self):
        with TemporaryDirectory() as directory:
            frame = Path(directory) / "first.brush"
            motor = frame.with_name("motor.jsonl")
            write_motor_log(motor)
            valid = classic([0, 0])
            for contents, reason in (
                (valid[:-1] + bytes([valid[-1] ^ 1]), "CRC32"),
                (valid, "no active samples"),
            ):
                frame.write_bytes(contents)
                with self.assertRaisesRegex(ValueError, reason):
                    compare_trial(frame, motor, max_host_delay_s=Decimal("0.2"),
                                  stored_edge_uncertainty_s=Decimal("0.1"))

    def test_rejects_pathological_time_exponents_before_expanding_report(self):
        with TemporaryDirectory() as directory:
            frame = Path(directory) / "first.brush"
            frame.write_bytes(classic([1, 0, 1]))
            motor = frame.with_name("motor.jsonl")
            write_motor_log(motor)
            with self.assertRaisesRegex(ValueError, "unsupported numeric precision or range"):
                compare_trial(frame, motor, max_host_delay_s=Decimal("1e1000000"),
                              stored_edge_uncertainty_s=Decimal("0.1"))


class ExistingPairedFixtureTests(IsolatedAsyncioTestCase):
    async def test_equal_active_times_and_repeatable_file_do_not_align_a_missing_pause(self):
        # The paired trial fixture deliberately writes 70 continuous active half-second bins,
        # while the observed motor sequence has a pause between seconds 12 and 15.
        paired = test_hardware_motion.MotionTrialTests()
        paired.prepare(Path(self.enterContext(TemporaryDirectory())))
        trial = await paired.run_fake()
        root = paired.directory
        comparison = compare_trial(root / "history" / "first.brush", root / "motor.jsonl",
                                   max_host_delay_s=Decimal("0.2"), stored_edge_uncertainty_s=Decimal("0.5"))
        self.assertEqual(trial["state"], "observed_and_repeatable")
        self.assertEqual(comparison["state"], "unmatched_pauses")
        self.assertEqual(Decimal(comparison["observed_motor_on_s"]), Decimal(comparison["stored_active_s"]))
        self.assertIsNone(comparison["offset_min_s"])
        self.assertIsNone(comparison["offset_max_s"])
