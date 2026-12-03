"""Evaluate and estimate time by surface from observer-labeled Classic brushings."""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

from evaluate_hum_zones import report_feedback
from evaluate_zone_baseline import MODEL_OPTIONS, Window, ZONES, evaluate
from hum_local.stored_file import StoredFile, decode_stored_file
from zone_feedback import accepts_vote, check_thresholds, vote_margins


@dataclass(frozen=True)
class Trial:
    name: str
    frame_digest: str
    motion_digest: str
    record: StoredFile
    labels: dict
    counts: Counter


def read_classic(frame):
    with frame.open("rb") as stream:
        data = stream.read(10251)
    record = decode_stored_file(data)
    if record.family != "Classic" or record.header_status != 0:
        raise ValueError(f"{frame.name} must be a supported Classic record with status zero.")
    # Omit the epoch and CRC so editing a date cannot turn one recording into two.
    return record, sha256(data).hexdigest(), sha256(data[10:-4]).hexdigest()


def read_labels(path, record, frame_digest):
    labels, counts = {}, Counter()
    with path.open(encoding="utf-8-sig") as stream:
        header = json.loads(stream.readline())
        if (header.get("event") != "stored_label_join"
                or header.get("frame_sha256") != frame_digest
                or header.get("period_ms") != record.sample_period_ms):
            raise ValueError(f"{path.name} does not describe that exact Classic frame.")
        for index, sample in enumerate(record.samples):
            row = json.loads(stream.readline())
            state = row.get("state")
            if (row.get("event") != "sample" or row.get("index") != index
                    or row.get("active") is not sample.active
                    or state not in ({"labeled", "ambiguous", "unobserved"} if sample.active else {"paused"})):
                raise ValueError(f"{path.name} has an inconsistent sample at index {index}.")
            counts[state] += 1
            if state == "labeled":
                actual, prompt = row.get("actual_zone"), row.get("prompted_zone")
                if actual not in ZONES or (prompt is not None and prompt not in ZONES):
                    raise ValueError(f"{path.name} has an invalid surface at index {index}.")
                labels[index] = actual, prompt
        summary = json.loads(stream.readline())
        if (summary.get("event") != "summary" or summary.get("frame_sha256") != frame_digest
                or any(summary.get("samples", {}).get(state) != counts[state]
                       for state in ("labeled", "ambiguous", "unobserved", "paused"))
                or any(line.strip() for line in stream)):
            raise ValueError(f"{path.name} has inconsistent label totals.")
    return labels, counts


def read_study(path):
    trials = []
    profiles, used_motion = set(), set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        if sorted(rows.fieldnames or []) != ["frame", "labels", "profile"]:
            raise ValueError("Expected manifest columns profile,frame,labels.")
        for row in rows:
            if None in row or not all(row[k] and row[k].strip() for k in rows.fieldnames):
                raise ValueError(f"Missing or extra field on manifest line {rows.line_num}.")
            profiles.add(row["profile"].strip())
            frame, label_file = (path.parent / row[k].strip() for k in ("frame", "labels"))
            record, frame_digest, motion_digest = read_classic(frame)
            if motion_digest in used_motion:
                raise ValueError("The same stored motion appears more than once in the calibration study.")
            used_motion.add(motion_digest)
            labels, counts = read_labels(label_file, record, frame_digest)
            trials.append(Trial(f"trial-{len(trials) + 1}", frame_digest, motion_digest, record, labels, counts))
    if len(profiles) != 1 or len(trials) < 2:
        raise ValueError("Provide at least two original brushings for one person and one handle alias.")
    surfaces = {value[0] for trial in trials for value in trial.labels.values()}
    if len(surfaces) < 2 or any({pair[0] for pair in trial.labels.values()} != surfaces for trial in trials):
        raise ValueError("Each study brushing needs confirmed samples for the same two or more surfaces.")
    return profiles.pop(), trials


def features(sample):
    angles = np.deg2rad(sample.angles_degrees)
    variability = np.asarray(sample.scaled_channels) / 1275
    return np.concatenate((np.sin(angles), np.cos(angles), variability))


def seconds_by_surface(counts, surface_names, period_ms):
    return {name: counts[name] * period_ms / 1000 for name in surface_names}


def evaluate_study(trials, thresholds):
    windows, prompts = [], {}
    for trial in trials:
        for index, (actual, prompt) in trial.labels.items():
            windows.append(Window(trial.name, trial.name, "Classic v2", index,
                                  actual, features(trial.record.samples[index])))
            prompts[(trial.name, trial.name, index)] = prompt
    metrics, predictions = evaluate(windows, include_vote_margin=True, feature_count=11)
    period = trials[0].record.sample_period_ms
    folds = []
    for trial in trials:
        active = [row for row in predictions if row["subject"] == trial.name]
        truth = Counter(row["actual"] for row in active)
        guessed = Counter(row["predicted"] for row in active if accepts_vote(
            row["confidence"], row["vote_margin"], *thresholds))
        folds.append({
            "held_out_brushing": trial.name, "frame_sha256": trial.frame_digest,
            "labeled_s": trial.counts["labeled"] * period / 1000,
            "ambiguous_s": trial.counts["ambiguous"] * period / 1000,
            "unobserved_s": trial.counts["unobserved"] * period / 1000,
            "paused_s": trial.counts["paused"] * period / 1000,
            "observed_surface_s": seconds_by_surface(truth, metrics["classes"], period),
            "estimated_surface_s_on_labeled_samples": seconds_by_surface(guessed, metrics["classes"], period),
            "withheld_s_on_labeled_samples": (len(active) - guessed.total()) * period / 1000,
        })
    return windows, {
        "samples": len(windows), "held_out_brushings": folds,
        "balanced_accuracy_before_vote_filter": metrics["mean_person_balanced_accuracy"],
        "majority_balanced_accuracy": metrics["mean_person_majority_balanced_accuracy"],
        "feedback": report_feedback(predictions, prompts, [thresholds])[0],
    }


def estimate_session(path, trials, windows, thresholds):
    record, digest, motion_digest = read_classic(path)
    if any(motion_digest == t.motion_digest for t in trials):
        raise ValueError("Use a new brushing that did not contribute any calibration motion.")
    model = ExtraTreesClassifier(**MODEL_OPTIONS)
    model.fit(np.stack([window.features for window in windows]), [window.actual for window in windows])
    samples = [sample for sample in record.samples if sample.active]
    counts = Counter()
    if samples:
        votes = model.predict_proba(np.stack([features(sample) for sample in samples]))
        for winner, share, margin in zip(votes.argmax(axis=1), votes.max(axis=1), vote_margins(votes)):
            if accepts_vote(share, margin, *thresholds):
                counts[str(model.classes_[winner])] += 1
    period = record.sample_period_ms
    return {
        "frame_sha256": digest,
        "timestamp_utc_from_brush": datetime.fromtimestamp(record.timestamp_seconds, timezone.utc).isoformat(),
        "recorded_active_s": record.active_time_ms / 1000,
        "recorded_pause_s": (record.sample_span_ms - record.active_time_ms) / 1000,
        "withheld_active_s": (len(samples) - counts.total()) * period / 1000,
        "experimental_estimated_s": seconds_by_surface(counts, model.classes_, period),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="private CSV with profile,frame,labels")
    parser.add_argument("--estimate", type=Path, help="also estimate one independently recorded Classic file")
    parser.add_argument("--min-vote-share", type=float, default=0.65)
    parser.add_argument("--min-vote-margin", type=float, default=0.15)
    args = parser.parse_args(argv)
    thresholds = args.min_vote_share, args.min_vote_margin
    try:
        check_thresholds(*thresholds)
        profile, trials = read_study(args.manifest)
        windows, report = evaluate_study(trials, thresholds)
        result = {"profile": profile, "sample_period_ms": 500, "held_out_evaluation": report}
        if args.estimate is not None:
            result["estimate"] = estimate_session(args.estimate, trials, windows, thresholds)
    except (OSError, ValueError, TypeError, AttributeError, csv.Error) as error:
        parser.exit(1, f"Could not evaluate Classic coverage. {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
