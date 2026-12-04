"""Compare Hum Coach's recorded surface estimates with independent observer notes."""

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

from .iphone_motion import MAX_SAMPLES, read_iphone_capture
from .labels import intervals_from
from .legacy_history import ZONES


WINDOW_SAMPLES = 50
MAX_ARRIVAL_GAP_MS = 250
MAX_MODEL_BYTES = 8 * 1024 * 1024
MODEL_DIGEST = re.compile(r"[0-9a-f]{64}")
# The native importer allows a 1e-10 leaf tolerance. Averaging up to 128
# trees can add Double rounding error before the phone records the votes.
VOTE_SUM_TOLERANCE = 1.01e-10


def _fraction(value):
    return type(value) in (int, float) and 0 <= value <= 1


def _metadata(capture):
    evidence = capture.surface_estimates
    if evidence is None:
        raise ValueError("The capture has no recorded surface estimates. Record an experimental estimate trial in Hum Coach.")
    if (capture.version != 2 or not isinstance(evidence, dict) or type(evidence.get("version")) is not int
            or evidence["version"] != 1):
        raise ValueError("Expected version 1 surface estimate evidence in a guided iPhone capture.")
    digest = evidence.get("model_sha256")
    if not isinstance(digest, str) or MODEL_DIGEST.fullmatch(digest) is None:
        raise ValueError("The recorded model fingerprint must be a lowercase SHA-256 digest.")
    classes = evidence.get("classes")
    if (not isinstance(classes, list) or not 2 <= len(classes) <= len(ZONES)
            or any(not isinstance(zone, str) or zone not in ZONES for zone in classes)
            or classes != sorted(set(classes))):
        raise ValueError("Expected distinct known model surfaces in sorted class order.")
    min_share, min_margin = evidence.get("min_vote_share"), evidence.get("min_vote_margin")
    if not _fraction(min_share) or not _fraction(min_margin):
        raise ValueError("The recorded model vote thresholds must be between zero and one.")
    windows = evidence.get("windows")
    if not isinstance(windows, list) or len(windows) > MAX_SAMPLES // WINDOW_SAMPLES:
        raise ValueError("The recorded estimate window list is missing or exceeds the capture limit.")
    return digest, classes, min_share, min_margin, windows


def _match_model(path, digest, hand, classes, min_share, min_margin):
    with path.open("rb") as source:
        data = source.read(MAX_MODEL_BYTES + 1)
    if len(data) > MAX_MODEL_BYTES:
        raise ValueError("The supplied model is larger than Hum Coach's 8 MiB limit.")
    if sha256(data).hexdigest() != digest:
        raise ValueError("The supplied model's SHA-256 does not match the model recorded in the capture.")
    try:
        model = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("The supplied model is not a readable Hum Coach model JSON file.") from error
    if (not isinstance(model, dict) or model.get("format") != "hum-local-iphone-zone-model"
            or type(model.get("version")) is not int or model["version"] != 1 or model.get("brush_model") != "HE1"):
        raise ValueError("The supplied model is not a version 1 Hum Coach HE1 surface model.")
    model_share, model_margin = model.get("min_vote_share"), model.get("min_vote_margin")
    if (model.get("hand") != hand or model.get("classes") != classes or not _fraction(model_share)
            or not _fraction(model_margin) or model_share != min_share or model_margin != min_margin):
        raise ValueError("The supplied model's hand, classes or thresholds disagree with the capture.")


def _validated_window(samples, end_position, previous_end):
    start_position = end_position - WINDOW_SAMPLES + 1
    if start_position < 0:
        raise ValueError("fewer than 50 motion packets precede the referenced window end")
    if start_position <= previous_end:
        raise ValueError("estimate windows must be chronological and non-overlapping")
    motions = samples[start_position:end_position + 1]
    first = motions[0]
    if first.target_zone is None or any(motion.target_zone != first.target_zone for motion in motions):
        raise ValueError("estimate crosses a missing or changed surface prompt")
    if any(motion.paused or motion.motor_epoch != first.motor_epoch for motion in motions):
        raise ValueError("estimate includes a motor pause or motor state transition")
    for before, after in zip(motions, motions[1:]):
        if after.sample.tick != (before.sample.tick + 1) % 65536:
            raise ValueError("estimate spans a missing brush sensor tick")
        if after.arrival_ms - before.arrival_ms > MAX_ARRIVAL_GAP_MS:
            raise ValueError("estimate spans a phone packet arrival gap over 250 ms")
    return first, motions[-1]


def _decision(window, classes, min_share, min_margin):
    votes = window.get("votes")
    if (not isinstance(votes, list) or len(votes) != len(classes) or not all(map(_fraction, votes))
            or not math.isclose(math.fsum(votes), 1, rel_tol=0, abs_tol=VOTE_SUM_TOLERANCE)):
        raise ValueError("votes must be finite class shares that add to one")
    winner, runner_up = sorted(range(len(votes)), key=votes.__getitem__, reverse=True)[:2]
    share = votes[winner]
    margin = share - votes[runner_up]
    expected = classes[winner] if margin > 0 and share >= min_share and margin >= min_margin else None
    if "estimated_zone" not in window or window["estimated_zone"] != expected:
        raise ValueError("saved estimate disagrees with the recorded votes and thresholds")
    return expected, share, margin


def _report_summary(rows):
    labeled = [row for row in rows if row["actual_zone"] is not None]
    issued = [row for row in labeled if row["estimated_zone"] is not None]
    within_model = [row for row in labeled if row["actual_in_model"]]
    within_model_issued = [row for row in issued if row["actual_in_model"]]
    prompt_matched = [row for row in labeled if row["prompted_zone"] == row["actual_zone"]]
    correct = sum(row["estimated_zone"] == row["actual_zone"] for row in issued)
    estimates = sum(row["estimated_zone"] is not None for row in rows)
    return {
        "total_windows": len(rows), "issued_estimates": estimates, "withheld_estimates": len(rows) - estimates,
        "labeled_windows": len(labeled), "unlabeled_windows": len(rows) - len(labeled),
        "labeled_issued": len(issued), "labeled_withheld": len(labeled) - len(issued),
        "correct_estimates": correct, "incorrect_estimates": len(issued) - correct,
        "observer_actual_in_model_windows": len(within_model), "observer_actual_in_model_issued": len(within_model_issued),
        "observer_actual_in_model_correct": correct,
        "observer_actual_outside_model_windows": len(labeled) - len(within_model),
        "observer_actual_outside_model_issued": len(issued) - len(within_model_issued),
        "prompt_matched_windows": len(prompt_matched), "prompt_mismatched_windows": len(labeled) - len(prompt_matched),
        "prompt_mismatched_issued": sum(row["prompted_zone"] != row["actual_zone"] for row in issued),
        "correct_prompt_credits": sum(row["estimated_zone"] == row["prompted_zone"] for row in prompt_matched),
        "false_prompt_credits": sum(row["estimated_zone"] == row["prompted_zone"] != row["actual_zone"]
                                    for row in issued),
    }


def audit(capture_path, labels_path, *, model_path=None):
    """Audit recorded decisions. Optionally verify the exact model file's fingerprint."""
    capture = read_iphone_capture(capture_path)
    digest, classes, min_share, min_margin, windows = _metadata(capture)
    if model_path is not None:
        _match_model(model_path, digest, capture.hand, classes, min_share, min_margin)
    intervals = intervals_from(labels_path)
    samples = capture.samples
    sample_positions = {sample.event_index: position for position, sample in enumerate(samples)}
    rows = []
    previous_end = -1
    interval_index = 0
    for number, window in enumerate(windows, 1):
        try:
            end_event = window.get("end_event_index") if isinstance(window, dict) else None
            if type(end_event) is not int or end_event not in sample_positions:
                raise ValueError("window end must reference a motion event in the original capture")
            end_position = sample_positions[end_event]
            first, last = _validated_window(samples, end_position, previous_end)
            estimate, share, margin = _decision(window, classes, min_share, min_margin)
            start_s, end_s = first.arrival_ms / 1000, last.arrival_ms / 1000
            while interval_index < len(intervals) and start_s >= intervals[interval_index].end_s:
                interval_index += 1
            observation = None
            if interval_index < len(intervals):
                candidate = intervals[interval_index]
                if candidate.start_s <= start_s and end_s < candidate.end_s:
                    observation = candidate
                    if observation.prompted_zone is not None and observation.prompted_zone != first.target_zone:
                        raise ValueError(f"observer interval {interval_index + 1} contradicts the recorded surface prompt")
        except ValueError as error:
            raise ValueError(f"Estimate window {number}: {error}.") from error

        actual = observation.actual_zone if observation else None
        rows.append({
            "start_event_index": first.event_index, "end_event_index": last.event_index,
            "start_arrival_ms": first.arrival_ms, "end_arrival_ms": last.arrival_ms,
            "start_sensor_elapsed_ms": first.sensor_elapsed_ms, "end_sensor_elapsed_ms": last.sensor_elapsed_ms,
            "start_sensor_tick": first.sample.tick, "end_sensor_tick": last.sample.tick,
            "prompted_zone": first.target_zone, "estimated_zone": estimate,
            "observer_interval": interval_index + 1 if observation else None,
            "actual_zone": actual, "actual_in_model": actual in classes if actual is not None else None,
            "votes": window["votes"], "vote_share": share, "vote_margin": margin,
        })
        previous_end = end_position
    return {
        "format": "hum-local-iphone-feedback-audit", "version": 1,
        "capture_sha256": capture.capture_sha256, "model_sha256": digest,
        "model_file_verified": model_path is not None, "capture_stop_confirmed": capture.stop_confirmed,
        "hand": capture.hand, "classes": classes, "min_vote_share": min_share, "min_vote_margin": min_margin,
        "summary": _report_summary(rows), "windows": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="original Hum Coach experimental estimate recording")
    parser.add_argument("observer", type=Path, help="observer interval CSV on the phone capture clock")
    parser.add_argument("--model", type=Path, help="verify the fingerprint of the original exported model")
    args = parser.parse_args(argv)
    try:
        report = audit(args.capture, args.observer, model_path=args.model)
    except (OSError, ValueError, csv.Error, OverflowError) as error:
        print(f"Could not audit iPhone surface estimates. {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
