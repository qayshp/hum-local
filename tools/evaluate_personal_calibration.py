"""Compare the first one, two and three personal calibration sessions on the same later ROBAS sessions."""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import platform
import re
from statistics import mean

import numpy as np
import sklearn
from sklearn.ensemble import ExtraTreesClassifier

from evaluate_zone_baseline import MODEL_OPTIONS, ZONES
from evaluate_zone_transfer import robas_windows
from zone_feedback import accepts_vote, vote_margins
from zone_resolution import summarize


REVISION = "43b2cb1887bb605a527a460cc666b94b5385dbd5"
# SHA-256 of "relative-path SHA256(file-bytes)\n", metadata first, then selected paths sorted.
INPUT_SHA256 = "1b61120a86494835888ad2eb89fccb9e4b0c14778f1e0d715f2b8c6f04a75829"
CALIBRATION_COUNTS = (1, 2, 3)
MIN_SHARE, MIN_MARGIN = 0.65, 0.15


@dataclass
class Session:
    labels: np.ndarray
    features: np.ndarray


def load_sessions(root):
    with (root / "meta_data.csv").open(encoding="utf-8-sig", newline="") as stream:
        records = [row for row in csv.DictReader(stream) if row["Brush"].strip() == "Electronic"]
    by_day = defaultdict(dict)
    for row in records:
        person, name, session = (row[key].strip() for key in ("patient_id", "file_name", "session_id"))
        if (not re.fullmatch(r"P[0-9]+", person) or not session.isdecimal()
                or name != f"{person}Day{session}.csv" or int(session) in by_day[person]):
            raise ValueError("Expected one explicitly numbered recording per participant and study day.")
        by_day[person][int(session)] = "data_files/" + name

    paths = sorted(name for days in by_day.values() for name in days.values())
    manifest = hashlib.sha256()
    for name in ["meta_data.csv", *paths]:
        with (root / name).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest.update(f"{name} {digest}\n".encode("utf-8"))
    if manifest.hexdigest() != INPUT_SHA256:
        raise ValueError(f"Data differs from the verified metadata and electric CSV files at {REVISION}.")

    totals = Counter()
    sessions = {}
    for person, days in sorted(by_day.items()):
        group = []
        for _, name in sorted(days.items()):
            windows = list(robas_windows(root / name, totals))
            if windows:
                labels, features = zip(*windows)
                group.append(Session(np.array(labels), np.stack(features)))
        sessions[person] = group
    usable = sum(map(len, sessions.values()))
    return sessions, {
        "metadata_electric_sessions": len(records), "metadata_electric_people": len(by_day),
        "sessions_with_evaluable_windows": usable, "zero_window_sessions": len(records) - usable,
        "all_electric_window_extraction": dict(totals),
    }


def concatenate(sessions):
    return (np.concatenate([s.labels for s in sessions]), np.concatenate([s.features for s in sessions]))


def evaluate_model(folds):
    predictions = []
    training_sessions, training_windows, training_classes = [], [], []
    issued_fractions, issued_accuracies = [], []
    supported = issued = correct = 0
    for person, train, (actual, test_features) in folds:
        labels, features = concatenate(train)
        model = ExtraTreesClassifier(**MODEL_OPTIONS).fit(features, labels)
        votes = model.predict_proba(test_features)
        guesses = model.classes_[votes.argmax(axis=1)]
        predictions.extend({"subject": person, "actual": target, "predicted": guess}
                           for target, guess in zip(actual, guesses))
        training_sessions.append(len(train))
        training_windows.append(len(labels))
        training_classes.append(len(model.classes_))
        supported += int(np.isin(actual, model.classes_).sum())
        emit = np.array([accepts_vote(share, margin, MIN_SHARE, MIN_MARGIN)
                         for share, margin in zip(votes.max(axis=1), vote_margins(votes))])
        n_issued = int(emit.sum())
        n_correct = int((guesses[emit] == actual[emit]).sum())
        issued += n_issued
        correct += n_correct
        issued_fractions.append(n_issued / len(actual))
        if n_issued:
            issued_accuracies.append(n_correct / n_issued)
    scores = summarize(predictions)
    n = scores["windows"]
    return {
        "fits": scores["people"], "held_out_windows": n, "resolution": scores["resolution"],
        "training_sessions_per_fit_min_max": [min(training_sessions), max(training_sessions)],
        "training_windows_per_fit_min_max": [min(training_windows), max(training_windows)],
        "distinct_training_zones_per_fit_min_max": [min(training_classes), max(training_classes)],
        "held_out_windows_with_actual_zone_in_training": supported, "held_out_fraction_with_actual_zone_in_training": supported / n,
        "feedback": {"issued": issued, "abstained": n - issued, "correct_when_issued": correct,
                     "pooled_issued_fraction": issued / n, "pooled_accuracy_when_issued": correct / issued if issued else None,
                     "people_with_issued_feedback": len(issued_accuracies), "mean_person_issued_fraction": mean(issued_fractions),
                     "mean_person_accuracy_when_issued": mean(issued_accuracies) if issued_accuracies else None},
    }


def evaluate(root):
    groups, cohort = load_sessions(root)
    cutoff = max(CALIBRATION_COUNTS)
    targets = {p: concatenate(sessions[cutoff:]) for p, sessions in groups.items() if len(sessions) > cutoff}
    if not targets:
        raise ValueError("No participant has three usable calibration sessions and a later test session.")
    support, people_per_zone = Counter(), Counter()
    for labels, _ in targets.values():
        support.update(labels)
        people_per_zone.update(set(labels))
    cohort.update(eligible_people=len(targets), excluded_people_fewer_than_four_usable_sessions=len(groups) - len(targets),
                  shared_test_sessions=sum(len(groups[p]) - cutoff for p in targets),
                  shared_test_windows=sum(support.values()),
                  shared_test_zone_support={z: {"windows": support[z], "people": people_per_zone[z]} for z in ZONES})

    results = {}
    for k in CALIBRATION_COUNTS:
        results[f"personal_{k}_sessions"] = evaluate_model((p, groups[p][:k], test) for p, test in targets.items())
    results["other_people_only"] = evaluate_model(
        (p, [s for other, sessions in groups.items() if other != p for s in sessions], test) for p, test in targets.items())
    return {
        "source": {"name": "ROBAS electric", "revision": REVISION,
                   "url": f"https://github.com/ROBAS-UCLA/Toothbrushing-region-detection/tree/{REVISION}",
                   "metadata_and_electric_csv_manifest_sha256": INPUT_SHA256},
        "protocol": {
            "order": "Numeric publisher session_id within patient_id, verified against the recording filename's Day number. "
                     "The release supplies study-day indices rather than calendar timestamps.",
            "unit": "Whole recording sessions, each with at least one evaluable window. No requirement to visit all 16 zones. "
                    "Disjoint one-second windows of 25 finite six-axis samples, all active and in the same labeled segment.",
            "split": "For each person with at least four usable sessions, fit on their earliest 1, 2 or 3. "
                     "All three models test only on session 4 onward, with identical test windows. The comparison fits on "
                     "all usable electric sessions of all other participants, including later study days of those other people.",
            "features": "Per-axis mean, population SD, p10 and p90 of acceleration and gyro in the publisher's axis order. "
                        "The 24 feature values and fixed estimator options are shared across all fits.",
            "scoring": "Predict one of 16 zones. Project the prediction to jaw and surface type. At each resolution, average "
                       "recall across labels present in that person's holdout, then average people equally. Unseen training "
                       "labels still contribute to test scoring. Feedback accuracy counts exact-zone matches among issued votes.",
            "feedback_min_share": MIN_SHARE, "feedback_min_margin": MIN_MARGIN,
        },
        "cohort": cohort, "model": {"name": "ExtraTreesClassifier", **MODEL_OPTIONS},
        "results": results,
        "limits": [
            "Retrospective public electric-brush recordings with activity and zone boundaries supplied by annotators. "
            "The evaluation does not measure performance on transitions, arbitrary continuous windows or non-brushing activity.",
            "The personal models require whole labeled calibration sessions. This study does not establish how many labels "
            "a family can collect reliably, nor performance on Colgate Hum handles or children.",
            "The confidence rule was fixed before fitting. A model trained on fewer zone classes can issue high votes for a "
            "wrong class. Coverage and accuracy among issued votes have separate denominators.",
        ],
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "sklearn": sklearn.__version__},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("robas", type=Path, help="pinned ROBAS release with meta_data.csv and data_files/")
    parser.add_argument("--out", type=Path, required=True, help="aggregate-only JSON report")
    args = parser.parse_args()
    report = evaluate(args.robas)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for name, fit in report["results"].items():
        scores = fit["resolution"]
        print(name, *(f"{key}={value['mean_person_macro_recall']:.1%}" for key, value in scores.items()))


if __name__ == "__main__":
    main()
