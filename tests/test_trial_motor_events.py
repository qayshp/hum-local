from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.protocol import characteristic
from hum_local.trial_motor_events import TrialMotorEvents, read_trial_motor_events


MOTOR = characteristic(4, 2)
STARTED = "210101"
PAUSED = "210100"
ENDED = "210000"


def event(name, elapsed, **extra):
    return dict(event=name, profile="trial", elapsed_s=elapsed, **extra)


def packet(elapsed, payload, uuid=MOTOR):
    return event("packet", elapsed, uuid=uuid, hex=payload)


def coach(elapsed, kind):
    return event("coach", elapsed, kind=kind, elapsed_seconds=0, prompt=None)


class TrialMotorLogTests(TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "motor.jsonl"

    def read(self, rows):
        text = "".join((row if isinstance(row, str) else json.dumps(row)) + "\n" for row in rows)
        self.path.write_text(text, encoding="utf-8")
        before = self.path.read_bytes()
        result = read_trial_motor_events(self.path)
        self.assertEqual(self.path.read_bytes(), before)
        return result

    def test_passive_packets_control_edges_and_duplicates_are_harmless(self):
        result = self.read([
            packet(0, ENDED), event("begin", 0.1, channels=[MOTOR]),
            packet(0.5, "bad", characteristic(1, 3)),
            packet(1.234, STARTED, MOTOR.upper()), coach(1.235, "started"),
            coach(1.236, "prompt"), packet(2, STARTED),
            packet(4, "2264000001"), packet(5, PAUSED), coach(5.001, "paused"),
            packet(6, PAUSED), packet(7.25, STARTED), coach(7.25, "resumed"),
            packet(9, STARTED), packet(10.098, ENDED), coach(10.099, "ended"),
            packet(10.100, ENDED), event("end", 10.101, connected=True),
        ])
        self.assertEqual(result, TrialMotorEvents(
            Decimal("1.234"), Decimal("10.098"), Decimal("10.098"),
            (("pause", Decimal("5")), ("resume", Decimal("7.25"))),
        ))

    def test_final_motor_off_precedes_end_when_there_is_no_final_resume(self):
        result = self.read([
            event("capture_status", 0, channel="motor", state="subscribed"),
            event("capture_status", 0.2, channel="capture", state="ready"),
            event("begin", 0.2, channels=["motor", "imu"]),
            event("capture_status", 1.001, channel="motor", state="receiving"),
            packet(1, STARTED), coach(1, "started"),
            packet(3, PAUSED), coach(3, "paused"), packet(4, STARTED), coach(4, "resumed"),
            packet(7, PAUSED), coach(7, "paused"), packet(9, PAUSED),
            packet(11, ENDED), coach(11, "ended"),
            event("capture_status", 11.2, channel="capture", state="ended"),
        ])
        self.assertEqual(result, TrialMotorEvents(
            Decimal(1), Decimal(11), Decimal(7),
            (("pause", Decimal(3)), ("resume", Decimal(4))),
        ))

    def test_raw_flags_need_no_idle_packet_or_wall_time(self):
        result = self.read([event("begin", 0), packet(2, "21ff0201"), packet(5, ENDED)])
        self.assertEqual(result, TrialMotorEvents(Decimal(2), Decimal(5), Decimal(5), ()))

    def test_early_stale_restarted_and_incomplete_sessions_fail(self):
        ready = event("begin", 1)
        for rows, message in (
            ([packet(0, STARTED), ready, packet(2, ENDED)], "active before readiness"),
            ([packet(0, PAUSED), ready, packet(2, STARTED), packet(3, ENDED)], "active before readiness"),
            ([ready, packet(1, PAUSED), packet(2, STARTED), packet(3, ENDED)], "active, paused"),
            ([ready, packet(2, STARTED), packet(3, ENDED), packet(4, STARTED)], "followed completion"),
            ([ready, packet(2, STARTED), packet(3, ENDED), packet(4, PAUSED)], "followed completion"),
            ([ready, packet(2, STARTED), packet(3, PAUSED)], "complete motor start and session end"),
            ([ready, packet(2, STARTED), packet(2, ENDED)], "final motor stop"),
            ([ready, ready, packet(2, STARTED), packet(3, ENDED)], "More than one readiness"),
            ([ready, packet(2, "210001"), packet(3, ENDED)], "session is inactive"),
            ([ready, packet(2, STARTED), event("end", 3), packet(4, ENDED)], "Capture ended"),
            ([ready, packet(2, STARTED), coach(3, "interrupted")], "reported an interrupted"),
            ([ready, packet(2, STARTED), event("capture_status", 3, channel="capture",
                                               state="disconnected")], "Capture ended"),
        ):
            with self.subTest(message=message, rows=rows), self.assertRaisesRegex(ValueError, message):
                self.read(rows)

    def test_malformed_uncertain_and_out_of_order_events_fail(self):
        start = [event("begin", 0), packet(1, STARTED)]
        end = [packet(4, ENDED)]
        for invalid, message in (
            (packet(2, "21"), "Unrecognized motor-channel"),
            (packet(2, "22"), "Unrecognized motor-channel"),
            (packet(2, "43bb000000"), "Unrecognized motor-channel"),
            (packet(2, "21broken"), "hexadecimal"),
            (packet(2, STARTED, "broken-uuid"), "UUID"),
            (packet(2, STARTED, None), "characteristic UUID"),
            (packet(0.9, STARTED), "nondecreasing"),
            (packet(-1, STARTED), "nonnegative"),
            (packet(True, STARTED), "numeric"),
            (packet("2", STARTED), "numeric"),
            (packet(float("inf"), STARTED), "finite"),
            ("{", "Motor log line 3"),
        ):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, message):
                self.read(start + [invalid] + end)
        with self.assertRaisesRegex(ValueError, "Unrecognized motor-channel"):
            self.read(start + end + [packet(5, "a1")])

    def test_coach_corroboration_cannot_replace_or_disagree_with_raw_edges(self):
        rows = [event("begin", 0), packet(1, STARTED), coach(1, "started")]
        for tail in ([coach(2, "ended")],
                     [packet(2, PAUSED), coach(2, "resumed"), packet(3, ENDED)],
                     [packet(3, ENDED)]):
            with self.subTest(tail=tail), self.assertRaisesRegex(ValueError, "Coach transitions"):
                self.read(rows + tail)
