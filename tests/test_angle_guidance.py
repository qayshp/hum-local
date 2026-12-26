"""Portable angle checks using published observations and invented counts only."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
from unittest import TestCase

from hum_local.angle_guidance import AngleGuide, GUIDED_SEQUENCE, _GRID, angle_fit
from hum_local.angle_map import ROWS


ROOT = Path(__file__).resolve().parents[1]


class AngleMapTests(TestCase):
    def test_both_clients_match_measured_table_and_zone_order(self):
        report = json.loads((ROOT / "evidence/angle-map-validation.json").read_bytes())
        self.assertEqual(len(_GRID), 89)
        self.assertEqual(len(set(GUIDED_SEQUENCE)), 16)
        self.assertEqual(tuple(report["order"]), GUIDED_SEQUENCE)
        data = b"".join(mask.to_bytes(2, "little") for row in _GRID for mask in row)
        self.assertEqual(len(data), 16020 * 2)
        self.assertEqual(sha256(data).hexdigest(), report["forward_masks_sha256"])
        swift = (ROOT / "ios/HumCoach/AngleMap.swift").read_text(encoding="utf-8")
        self.assertIn("private static let zones = " + json.dumps(GUIDED_SEQUENCE), swift)
        self.assertEqual(tuple(re.findall(r'^        "([0-9a-f: ]+)",$', swift, re.M)), ROWS)
        for bit, name in enumerate(GUIDED_SEQUENCE):
            summary = report["zones"][name]
            masks = [m for row in _GRID for m in row if m & (1 << bit)]
            self.assertGreater(len(masks), 0)
            self.assertEqual(len(masks), summary["accepted"])
            self.assertEqual(masks.count(1 << bit), summary["exclusive"])
            zero = [i * 2 - 180 for i, m in enumerate(_GRID[44]) if m & (1 << bit)]
            self.assertEqual(zero, [x for a, b in summary["at_zero_pitch"] for x in range(a, b+1, 2)])

    def test_shared_ios_decision_digest(self):
        data = bytes({None: 0, False: 1, True: 2}[angle_fit(zone, r, p)]
                     for zone in GUIDED_SEQUENCE for p in range(-87, 88, 6) for r in range(-179, 180, 6))
        self.assertEqual(len(data), 28800)
        self.assertEqual(sha256(data).hexdigest(), "0eed1557209782d2cf47739f255f909cbcb67566c63274f1ffd95dddf331b5c4")

    def test_offset_mesh_totals(self):
        votes = Counter(angle_fit(zone, r, p) for p in range(-87, 88, 2)
                        for r in range(-179, 180, 2) for zone in GUIDED_SEQUENCE)
        self.assertEqual(votes, {True: 64510, False: 184518, None: 4412})

    def test_wrap_pitch_split_ranges_uncertain_edges_and_invalid_inputs(self):
        for roll in (-540, -180, 180, 540):
            self.assertIs(angle_fit("LoIncInt", roll, 0), True)
            self.assertIs(angle_fit("UpIncInt", roll, 0), False)
        for roll in (-90, 90):
            self.assertIs(angle_fit("UpIncExt", roll, 0), True)
        self.assertIs(angle_fit("UpIncExt", 0, 0), False)
        self.assertIs(angle_fit("UpIncInt", 0, 0), True)
        self.assertIs(angle_fit("UpIncInt", 0, 83), False)
        self.assertIsNone(angle_fit("UpMolRiOcc", 48, 0))
        self.assertIsNone(angle_fit("LoMolRiInt", -179.85, -72))
        for args in [("unknown", 0, 0), ("LoIncInt", float("nan"), 0),
                     ("LoIncInt", 0, float("inf")), ("UpIncInt", 0, -88), ("UpIncInt", 0, 90)]:
            self.assertIsNone(angle_fit(*args))

    def test_zero_pose_is_compatible_with_five_zones(self):
        self.assertEqual([z for z in GUIDED_SEQUENCE if angle_fit(z, 0, 0)],
                         ["UpMolRiOcc", "UpMolRiInt", "UpIncInt", "UpMolLeInt", "UpMolLeOcc"])
        self.assertTrue(all(bool(m & 8) == bool(m & 128) for row in _GRID for m in row))


def packet(i, rate=None, gravity=1000):
    rate = rate if rate is not None else (8 if i % 2 == 0 else -8)
    return struct.pack("<H9h", i % 65536, 0, 0, gravity, rate, 0, 0, 0, 0, 0)


class GuideTests(TestCase):
    def setUp(self):
        self.g = AngleGuide(1, 1000)

    def play(self, start, count=25, prompt="UpIncInt", **kw):
        return [self.g.feed(packet(i, **kw), i * 20, prompt, True) for i in range(start, start + count)]

    def test_prompt_is_input_and_movement_is_required(self):
        self.assertEqual(self.play(65530), ["waiting"] * 24 + ["fits"])
        self.assertEqual(self.play(65555, prompt="UpIncExt"), ["waiting"] * 24 + ["check"])
        self.assertEqual(self.play(65580, rate=0)[-1], "still")
        self.assertEqual(self.play(65605, rate=8)[-1], "still")
        self.assertEqual(self.play(65630, gravity=0)[-1], "uncertain")

    def test_single_jolt_and_four_samples_are_insufficient(self):
        for moving, expected in ((1, "still"), (4, "still"), (5, "fits")):
            self.g.reset()
            for i in range(25):
                status = self.g.feed(packet(i, 16 if i < moving else 0), 20*i, "UpIncInt", True)
            self.assertEqual(status, expected)

    def test_pause_loss_gap_malformed_packet_and_clock_reversal_discard_feedback(self):
        for interrupt in (
            lambda: self.g.advance(500, "UpIncInt", False),
            lambda: self.g.advance(500, None, True),
            lambda: self.g.advance(500, "UpIncExt", True),
            lambda: self.g.advance(731, "UpIncInt", True),
            lambda: self.g.feed(b"bad", 500, "UpIncInt", True),
            lambda: self.g.feed(packet(25), 470, "UpIncInt", True),
            lambda: self.g.feed(packet(25), -1, "UpIncInt", True),
        ):
            self.g.reset()
            self.assertEqual(self.play(0)[-1], "fits")
            self.assertEqual(self.g.advance(730, "UpIncInt", True), "fits")
            self.assertEqual(interrupt(), "waiting")
            self.assertEqual(self.play(26), ["waiting"] * 24 + ["fits"])

    def test_tick_loss_discards_pending_and_previous_result(self):
        self.assertEqual(self.play(0, 35)[-1], "fits")
        self.assertEqual(self.play(36), ["waiting"] * 24 + ["fits"])
