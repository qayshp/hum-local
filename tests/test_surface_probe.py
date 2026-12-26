"""Synthetic paired motion checks. No APK, emulator or hardware required."""

from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch


LAB = Path(__file__).resolve().parents[1] / "tools" / "android-model-lab"
SPEC = spec_from_file_location("surface_probe_test", LAB / "live.py")
live = module_from_spec(SPEC)
with patch.object(sys, "path", [str(LAB), *sys.path]):
    SPEC.loader.exec_module(live)


def pair():
    motion = live.synthetic_motion("stationary")
    samples = motion["samples"] = motion["samples"][:100]
    samples[24]["target_zone"] = "LoIncInt"
    samples[61]["paused"] = True
    samples[75:100] = [dict(sample, paused=True) for sample in samples[75:100]]
    updates = []
    angles = []
    for i in (24, 49, 74, 99):
        sample = samples[i]
        updates.append(dict(sample_index=i, tick=live.decode_raw(bytes.fromhex(sample["raw_hex"])).tick,
                            elapsed_ms=sample["elapsed_ms"], target_zone=sample["target_zone"],
                            reported_zone="UpIncExt", zone_correct=i in (24, 74),
                            paused=sample["paused"], prompt_credit=i == 74,
                            orientation_degrees=dict(roll=0, pitch=0, yaw=0)))
        angles.append(dict(sample_index=i, nearest="UpIncExt" if i < 99 else None,
                           nearest_reversed="UpIncInt" if i == 24 else "UpIncExt" if i < 99 else None))
    fixed = {zone: dict(accepted_indices=[], processed=None) for zone in live.ZONES}
    fixed["UpIncExt"]["accepted_indices"] = [24, 74]
    fixed["UpIncInt"]["accepted_indices"] = [24]
    zero = {"version": 1, **{zone: {"passes": [], "expected_time": 50} for zone in live.ZONES}}
    source = json.dumps(motion).encode()
    return source, dict(motion_sha256=sha256(source).hexdigest(), brush_model="HE1",
                        sample_count=100, paused_sample_count=26, updates=updates,
                        comparison=dict(angles=angles, fixed=fixed, guided=None, free=zero))


class SurfaceProbeTests(TestCase):
    def test_published_controls_reproduce_the_inputs_and_window_counts(self):
        evidence = LAB.parents[1] / "evidence" / "live-surface-controls.json"
        fixtures = json.loads(evidence.read_bytes())["fixtures"]
        self.assertEqual(set(fixtures), set(live.FIXTURES))
        for name, row in fixtures.items():
            with self.subTest(name=name):
                source, samples = live.load_motion(None, name)
                self.assertEqual(row["input_sha256"], sha256(source).hexdigest())
                for sample in samples:
                    del sample["target_zone"]
                raw = json.dumps(samples, sort_keys=True, separators=(",", ":")).encode()
                self.assertEqual(row["motion_without_prompt_sha256"], sha256(raw).hexdigest())
                windows = [samples[i:i+25] for i in range(0, len(samples), 25)]
                active = sum(all(not s["paused"] for s in window) for window in windows)
                self.assertEqual(row["callbacks"], len(windows))
                self.assertEqual(row["all_running"], active)
                self.assertEqual(sum(row["matching_prompt_histogram"].values()), active)

    def test_order_sensitivity_mixed_windows_and_unavailable_score(self):
        source, result = pair()
        summary = live.compare_surfaces(result, source)
        self.assertEqual(summary["callbacks"], 4)
        self.assertEqual(summary["modal_prompt"], 4)
        self.assertEqual(summary["different_from_last_prompt"], 1)
        self.assertEqual(summary["all_running_windows"], 2)
        self.assertEqual(summary["mixed_pause_windows"], 1)
        self.assertEqual(summary["nearest_changed_on_reversal"], 1)
        self.assertEqual(summary["matching_prompt_histogram"], {"0": 1, "2": 1})
        self.assertEqual(summary["aligned_orientation_windows"], 4)
        self.assertEqual(summary["max_angle_error_degrees"], 0)
        self.assertIsNone(summary["guided"])
        self.assertEqual(summary["free"]["default_percent"], 0)
        first = result["updates"][0]
        self.assertCountEqual(first["angle_matches"], ["UpIncExt", "UpIncInt"])
        self.assertTrue(first["zone_correct"])
        self.assertFalse(first["prompt_credit"])

    def test_stop_comparing_angles_at_first_gap_even_if_indices_later_realign(self):
        source, result = pair()
        motion = json.loads(source)
        packet = motion["samples"][28]
        packet["raw_hex"] = "aaaa" + packet["raw_hex"][4:]
        source = json.dumps(motion).encode()
        result["motion_sha256"] = sha256(source).hexdigest()
        self.assertEqual(live.compare_surfaces(result, source)["aligned_orientation_windows"], 1)

    def test_reject_incomplete_or_misaligned_runs(self):
        for change in (
            lambda p: p["angles"].pop(),
            lambda p: p["angles"][0].update(sample_index=25),
            lambda p: p["angles"][0].update(nearest="unrecognized"),
            lambda p: p["fixed"].pop("LoIncExt"),
            lambda p: p["fixed"]["LoIncExt"].update(accepted_indices=[24, 24]),
            lambda p: p["fixed"]["LoIncExt"].update(accepted_indices=[99]),
            lambda p: p["free"].pop("LoIncInt"),
        ):
            source, result = pair()
            change(result["comparison"])
            with self.assertRaises(ValueError):
                live.compare_surfaces(result, source)

    def test_boundary_and_retargeted_change_only_the_prompts(self):
        def controls(name):
            motion = live.synthetic_motion(name)
            targets = [s.pop("target_zone") for s in motion["samples"]]
            return motion, targets
        moving, _ = controls("moving")
        retargeted, fixed = controls("retargeted")
        boundary, split = controls("boundary")
        self.assertEqual(moving, retargeted)
        self.assertEqual(moving, boundary)
        self.assertEqual(set(fixed), {"LoMolRiExt"})
        self.assertEqual(split[:50], (["UpIncInt"] * 13 + ["LoMolRiExt"] * 12
                                      + ["UpIncInt"] * 12 + ["LoMolRiExt"] * 13))

    def test_full_plan_controls_and_tilt_change(self):
        still, sweep = [live.validate_motion(live.synthetic_motion(name))
                        for name in ("still-guided", "tilt-sweep")]
        self.assertEqual(len(still), 6000)
        self.assertEqual([s["target_zone"] for s in still], [z for z in live.GUIDED_SEQUENCE for _ in range(375)])
        self.assertEqual(len({s["raw_hex"][4:] for s in still}), 1)
        self.assertGreater(len({s["raw_hex"][4:] for s in sweep}), 500)
        self.assertEqual([(s["elapsed_ms"], s["target_zone"], s["paused"]) for s in still],
                         [(s["elapsed_ms"], s["target_zone"], False) for s in sweep])

    def test_disallow_comparison_on_bluetooth_or_stored_replay(self):
        guest = live.AndroidReplay("adb", 5037, "emulator-5554")
        for mode in ({}, {"bluetooth": True}, {"guided": True, "live": True}):
            with self.assertRaisesRegex(ValueError, "offline live replay"):
                guest.replay(None, (), compare_surfaces=True, **mode)
