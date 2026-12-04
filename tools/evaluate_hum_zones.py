"""Evaluate observed Hum trials with whole people or whole brushing sessions held out."""

import argparse
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np
from evaluate_zone_baseline import Window, ZONES, evaluate, window_features
from zone_feedback import DEFAULT_THRESHOLDS, accepts_vote


def read_capture(path, subject, model, personal):
    return _read_capture(path, subject, model, personal)[:-1]


def _read_capture(path, subject, model, personal):
    windows = []
    prompts = {}
    motion_hash = hashlib.sha256()
    samples = []
    previous = None
    previous_tick = None
    identity = None
    factors = None
    hand = None
    source_hash = None
    discarded = 0
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
                current_id = (row["profile"], row["session"])
                if not all(isinstance(s, str) and s.strip() for s in current_id):
                    raise ValueError("missing profile or brushing session")
                if identity is not None and current_id != identity:
                    raise ValueError("file mixes profiles or sessions")
                identity = current_id
                event = row["event"]
                if event == "sensor_scales":
                    if factors is not None or previous is not None:
                        raise ValueError("repeated or misplaced scale metadata")
                    factors = np.repeat([row["factors"]["accel"], row["factors"]["gyro"]], 3)
                    hand = row.get("hand")
                    if not np.isfinite(factors).all() or np.any(factors == 0):
                        raise ValueError("invalid sensor scale")
                    if "capture_sha256" in row:
                        source_hash = row["capture_sha256"]
                        if not isinstance(source_hash, str) or re.fullmatch(r"[0-9a-f]{64}", source_hash) is None:
                            raise ValueError("invalid original motion capture SHA-256")
                    continue
                if event == "interval_summary":
                    continue
                if event != "sample" or factors is None:
                    raise ValueError("expected labeled samples preceded by sensor scale metadata")
                actual, prompt = row["actual_zone"], row.get("prompted_zone")
                if actual not in ZONES or (prompt is not None and prompt not in ZONES):
                    raise ValueError("unknown mouth zone")
                key = (row["interval"], row["segment"], actual, prompt)
                tick = row["tick"]
                if type(tick) is not int or not 0 <= tick < 65536:
                    raise ValueError("invalid sensor tick")
                if key != previous or tick != (previous_tick + 1) % 65536:
                    discarded += len(samples)
                    samples.clear()
                previous, previous_tick = key, tick
                axes = np.asarray([row["accel"], row["gyro"]], dtype=float)
                if axes.shape != (2, 3) or not np.isfinite(axes).all():
                    raise ValueError("invalid sensor axes")
                # Re-annotating a capture can change its IDs, prompts and observer labels.
                # Hash the underlying selected motion stream before applying any scale.
                motion_hash.update(tick.to_bytes(2, "little"))
                motion_hash.update(axes.astype("<f8", copy=False).tobytes())
                samples.append(axes.reshape(6) * factors)
                if len(samples) == 50:
                    session = identity[1]
                    group = session if personal else subject
                    index = len(windows)
                    features = window_features(np.asarray(samples))
                    windows.append(Window(group, session, model, index, actual, features))
                    prompts[(group, session, index)] = prompt
                    samples.clear()
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"{path}, line {number}: {error}") from error
    if not windows:
        raise ValueError(f"{path}: no complete 50-sample labeled window")
    return windows, prompts, discarded + len(samples), motion_hash.digest(), hand, source_hash


@dataclass
class Study:
    windows: list[Window]
    prompts: dict
    model: str
    people: int
    sessions: int
    discarded: int
    hand: str | None


def read_manifest(manifest, personal=False, require_matching_hand=False):
    windows, prompts, people, models, sessions, paths = [], {}, set(), set(), set(), set()
    capture_hashes = set()
    source_hashes = set()
    hands = set()
    discarded = 0
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames is None or sorted(reader.fieldnames) != ["file", "model", "subject"]:
            raise ValueError("Expected manifest columns subject,model,file")
        for row in reader:
            if None in row or not all(row.get(k) and row[k].strip() for k in reader.fieldnames):
                raise ValueError(f"Manifest line {reader.line_num} has missing or extra fields")
            subject, model = row["subject"].strip(), row["model"].strip()
            path = (manifest.parent / row["file"].strip()).resolve()
            if path in paths:
                raise ValueError("The same labeled file appears twice in the study")
            paths.add(path)
            try:
                batch, labels, skipped, fingerprint, hand, source_hash = _read_capture(path, subject, model, personal)
            except (OSError, ValueError, OverflowError) as error:
                if require_matching_hand:
                    raise ValueError(f"Check labeled data and scale metadata for manifest row {reader.line_num}.") from error
                raise
            hands.add(hand if hand in ("left", "right") else None)
            if source_hash is not None:
                if source_hash in source_hashes:
                    raise ValueError("The same original motion capture appears twice in the study "
                                     f"(manifest row {reader.line_num})")
                source_hashes.add(source_hash)
            if fingerprint in capture_hashes:
                raise ValueError("Identical motion samples appear in two study captures")
            capture_hashes.add(fingerprint)
            session = (subject, batch[0].session)
            if session in sessions:
                raise ValueError(f"Duplicate brushing session at manifest row {reader.line_num}")
            sessions.add(session)
            people.add(subject)
            models.add(model)
            discarded += skipped
            windows.extend(batch)
            prompts.update(labels)
    if len(models) != 1 or (personal and len(people) != 1):
        raise ValueError("Use one brush model. Personal mode requires exactly one participant.")
    hand = next(iter(hands)) if len(hands) == 1 else None
    if require_matching_hand and hand is None:
        raise ValueError("Record and use the same brushing hand throughout calibration.")
    surfaces = {w.actual for w in windows}
    if len(surfaces) < 2:
        raise ValueError("The manifest needs complete windows for at least two observed surfaces")
    return Study(windows, prompts, models.pop(), len(people), len(sessions), discarded, hand)


def report_feedback(predictions, prompts, thresholds=DEFAULT_THRESHOLDS):
    """Apply fixed vote rules to out-of-fold predictions and count refused feedback."""
    results = []
    for min_share, min_margin in thresholds:
        # Keep raw denominators per held-out group so a short session cannot
        # disappear into the summary of a much longer one.
        folds = {}
        for row in predictions:
            group = row["subject"]
            counts = folds.setdefault(group, dict(windows=0, feedback=0, correct_feedback=0,
                                                  followed=0, followed_and_credited=0,
                                                  deliberately_different=0, different_but_credited=0))
            counts["windows"] += 1
            accepts = accepts_vote(row["confidence"], row["vote_margin"], min_share, min_margin)
            actual, guess = row["actual"], row["predicted"]
            prompt = prompts[(group, row["session"], row["window_index"])]
            counts["feedback"] += accepts
            counts["correct_feedback"] += accepts and guess == actual
            if prompt is None:
                continue
            if prompt == actual:
                counts["followed"] += 1
                counts["followed_and_credited"] += accepts and guess == prompt
            else:
                counts["deliberately_different"] += 1
                counts["different_but_credited"] += accepts and guess == prompt
        total = {key: sum(counts[key] for counts in folds.values()) for key in next(iter(folds.values()))}
        results.append({
            "min_vote_share": min_share, "min_vote_margin": min_margin,
            **total, "abstentions": total["windows"] - total["feedback"],
            "accuracy_when_feedback_issued": (total["correct_feedback"] / total["feedback"]
                                               if total["feedback"] else None),
            "per_held_out_group": [dict(held_out_group=group, **folds[group]) for group in sorted(folds)],
        })
    return results


def run_manifest(manifest, personal=False, *, feedback=False):
    study = read_manifest(manifest, personal, require_matching_hand=feedback)
    windows = study.windows
    groups = {w.subject for w in windows}
    if len(groups) < 2:
        raise ValueError("A held-out comparison requires at least two groups.")
    surfaces = {w.actual for w in windows}
    for group in groups:
        if {w.actual for w in windows if w.subject == group} != surfaces:
            raise ValueError("Each held-out group must supply all surfaces included in this study")
    metrics, predictions = evaluate(windows, include_vote_margin=feedback)
    counts = {"followed": 0, "followed_and_credited": 0, "deliberately_different": 0,
              "different_but_credited": 0}
    for row in predictions:
        prompt = study.prompts[(row["subject"], row["session"], row["window_index"])]
        if prompt is None:
            continue
        if prompt == row["actual"]:
            counts["followed"] += 1
            counts["followed_and_credited"] += row["predicted"] == prompt
        else:
            counts["deliberately_different"] += 1
            counts["different_but_credited"] += row["predicted"] == prompt
    result = {
        "model": study.model, "held_out": "session" if personal else "person",
        "participants": study.people, "sessions": study.sessions, "windows": len(windows),
        "surfaces": sorted(surfaces), "discarded_partial_window_samples": study.discarded,
        "mean_group_balanced_accuracy": metrics["mean_person_balanced_accuracy"],
        "mean_group_majority_balanced_accuracy": metrics["mean_person_majority_balanced_accuracy"],
        "equal_guess_balanced_accuracy": 1 / len(surfaces),
        "folds": [{"held_out_group": f["subject"], "windows": f["test_windows"],
                   "balanced_accuracy": f["balanced_accuracy"]} for f in metrics["folds"]],
        "prompt_windows": counts,
    }
    if feedback:
        result["hand"] = study.hand
        result["feedback_thresholds"] = report_feedback(predictions, study.prompts)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="CSV with subject,model,file columns")
    parser.add_argument("--personal", action="store_true",
                        help="test one person's consistency across separate brushing sessions")
    parser.add_argument("--feedback", action="store_true",
                        help="also compare fixed feedback thresholds on held-out trials")
    args = parser.parse_args()
    try:
        print(json.dumps(run_manifest(args.manifest, args.personal, feedback=args.feedback), indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Could not evaluate Hum trials: {error}\n")


if __name__ == "__main__":
    main()
