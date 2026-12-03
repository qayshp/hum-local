"""Train on Macquarie powered handles and evaluate on independent ROBAS powered handles."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import platform
from statistics import mean

import numpy as np
import sklearn
from sklearn.ensemble import ExtraTreesClassifier

from evaluate_zone_baseline import MODEL_OPTIONS, ZONES, load_public_data, window_features
from zone_feedback import DEFAULT_THRESHOLDS, accepts_vote, vote_margins
from zone_resolution import summarize


# The two ROBAS upstream constants files use the same 0..15 IDs for both studies.
ROBAS_ZONES = dict(
    ManRO="LoMolRiOcc", ManRB="LoMolRiExt", ManRL="LoMolRiInt",
    ManAB="LoIncExt", ManAL="LoIncInt",
    ManLO="LoMolLeOcc", ManLB="LoMolLeExt", ManLL="LoMolLeInt",
    MaxRO="UpMolRiOcc", MaxRB="UpMolRiExt", MaxRL="UpMolRiInt",
    MaxAB="UpIncExt", MaxAL="UpIncInt",
    MaxLO="UpMolLeOcc", MaxLB="UpMolLeExt", MaxLL="UpMolLeInt",
)
AXES = tuple(f"{sensor}cut_{i}" for sensor in ("acc", "gyr") for i in (1, 2, 3))
RATE = 25


def source_features(samples):
    """Average adjacent 20 ms means into 25 equally long observations."""
    return window_features(samples.reshape(RATE, 2, 6).mean(axis=1), rate_hz=RATE)


def robas_windows(path, counts, features_for_window=window_features):
    """Yield disjoint seconds within an uninterrupted active same-region, same-segment run."""
    current = None
    samples = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {*AXES, "activeBrushingcut", "regionLabels", "segNocut"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(f"Missing ROBAS sensor or annotation columns in {path.name}")
        for row in reader:
            counts["rows"] += 1
            flag = row["activeBrushingcut"]
            if flag not in ("0", "1"):
                raise ValueError(f"Invalid active-brushing flag in {path.name}")
            key = None
            if flag == "0":
                counts["inactive_rows"] += 1
            else:
                zone = ROBAS_ZONES.get(row["regionLabels"])
                segment = row["segNocut"].strip()
                values = [float(row[k] or "nan") for k in AXES]
                if zone is None or not segment.isdecimal() or int(segment) <= 0:
                    counts["missing_region_or_segment_rows"] += 1
                elif not all(np.isfinite(values)):
                    counts["missing_sensor_rows"] += 1
                else:
                    key = (segment, zone)
            if key != current:
                counts["partial_run_rows"] += len(samples)
                samples.clear()
                current = key
            if key is not None:
                samples.append(values)
                if len(samples) == RATE:
                    counts["windows"] += 1
                    yield key[1], features_for_window(np.asarray(samples, dtype=float), rate_hz=RATE)
                    samples.clear()
        counts["partial_run_rows"] += len(samples)


def training_majority(train_labels, predictions):
    tasks = {"whole_zone": lambda s: s, "jaw": lambda s: s[:2], "surface_type": lambda s: s[-3:]}
    metrics = {}
    for task, project in tasks.items():
        counts = Counter(project(label) for label in train_labels)
        chosen = min(counts, key=lambda label: (-counts[label], label))
        by_person = defaultdict(set)
        for row in predictions:
            by_person[row["subject"]].add(project(row["actual"]))
        scores = [float(chosen in labels) / len(labels) for labels in by_person.values()]
        metrics[task] = {"source_majority_class": chosen, "mean_person_macro_recall": mean(scores),
                         "uniform_target_class_guess_expected_macro_recall": 1 / len(counts)}
    return metrics


def evaluate(source_root, target_root, *, feedback=False):
    train, extraction = load_public_data(source_root, "electric", source_features)
    train_labels = [w.actual for w in train]
    if set(train_labels) != set(ZONES):
        raise ValueError("The powered source recordings must cover all 16 surfaces.")
    model = ExtraTreesClassifier(**MODEL_OPTIONS).fit(np.stack([w.features for w in train]), train_labels)
    with (target_root / "meta_data.csv").open(encoding="utf-8-sig", newline="") as stream:
        records = [r for r in csv.DictReader(stream) if r["Brush"].strip() == "Electronic"]
    sessions = set()
    subjects = set()
    predictions = []
    totals = Counter()
    vote_counts = [[0, 0] for _ in DEFAULT_THRESHOLDS]
    with_windows = 0
    for record in records:
        person, name = record["patient_id"].strip(), record["file_name"].strip()
        if not person or Path(name).name != name or name in sessions:
            raise ValueError(f"Invalid or duplicate target session {name!r}")
        sessions.add(name)
        subjects.add(person)
        windows = list(robas_windows(target_root / "data_files" / name, totals))
        if windows:
            with_windows += 1
            actual, features = zip(*windows)
            target_features = np.stack(features)
            if feedback:
                votes = model.predict_proba(target_features)
                guesses = model.classes_[votes.argmax(axis=1)]
                for label, guess, share, margin in zip(actual, guesses, votes.max(axis=1), vote_margins(votes)):
                    for (min_share, min_margin), counts in zip(DEFAULT_THRESHOLDS, vote_counts):
                        if accepts_vote(share, margin, min_share, min_margin):
                            counts[0] += 1
                            counts[1] += guess == label
            else:
                guesses = model.predict(target_features)
            predictions.extend({"subject": person, "actual": label, "predicted": guess}
                               for label, guess in zip(actual, guesses))
    result = summarize(predictions)
    report = {
        "train": {"source": "https://doi.org/10.5281/zenodo.4118900",
                  "sessions": extraction["selected_labeled_sessions"], "windows": len(train),
                  "people": len({w.subject for w in train}), "window_selection": extraction},
        "target": {"source": "https://github.com/ROBAS-UCLA/Toothbrushing-region-detection",
                   "reference_revision": "43b2cb1887bb605a527a460cc666b94b5385dbd5",
                   "selected_sessions": len(sessions), "selected_people": len(subjects),
                   "sessions_with_windows": with_windows, "people_with_windows": result["people"],
                   "counts": dict(totals)},
        "selection": "All explicitly Electronic target sessions. Consecutive 25-row windows start at each "
                     "active run. Each window uses a single label and segment ID. CSVs have no timestamps.",
        "features": "Both studies at nominal 25 Hz. Mean, population SD, p10 and p90 of each accel and "
                    "gyro axis. Source pairs of adjacent 20 ms means. Target axes 1,2,3 used as X,Y,Z "
                    "with original signs. Physical frame correspondence unverified. No target fitting.",
        "model": {"name": "ExtraTreesClassifier", **MODEL_OPTIONS},
        "target_resolution": result["resolution"], "baselines": training_majority(train_labels, predictions),
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "sklearn": sklearn.__version__},
    }
    if feedback:
        report["feedback_thresholds"] = [
            {"min_vote_share": share, "min_vote_margin": margin, "target_windows": len(predictions),
             "feedback": int(issued), "abstentions": len(predictions) - int(issued),
             "correct_feedback": int(correct), "accuracy_when_feedback_issued": float(correct / issued) if issued else None}
            for (share, margin), (issued, correct) in zip(DEFAULT_THRESHOLDS, vote_counts)
        ]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("macquarie", type=Path, help="source data directory with labeled session folders")
    parser.add_argument("robas", type=Path, help="target release with meta_data.csv and data_files/")
    parser.add_argument("--out", type=Path, required=True, help="aggregate-only output JSON")
    parser.add_argument("--feedback", action="store_true", help="also compare fixed vote thresholds on the external study")
    args = parser.parse_args()
    result = evaluate(args.macquarie, args.robas, feedback=args.feedback)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for task, scores in result["target_resolution"].items():
        print(f"{task}: {scores['mean_person_macro_recall']:.2%}")


if __name__ == "__main__":
    main()
