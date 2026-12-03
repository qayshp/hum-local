"""Test fixed sensor-frame strategies on the powered Macquarie and ROBAS studies."""

import argparse
from collections import Counter
import csv
from itertools import permutations, product
import json
from pathlib import Path
import platform

import numpy as np
import sklearn
from sklearn.ensemble import ExtraTreesClassifier

from evaluate_zone_baseline import MODEL_OPTIONS, ZONES, load_public_data
from evaluate_zone_transfer import RATE, robas_windows
from zone_feedback import vote_margins
from zone_resolution import summarize


VOTE_SHARE = 0.65
VOTE_MARGIN = 0.15


def source_samples(samples):
    """Match the original transfer experiment's nominal 25 Hz sampling."""
    return samples.reshape(RATE, 2, 6).mean(axis=1)


def target_windows(root):
    counts = Counter()
    participants, sessions, labels, samples = [], set(), [], []
    with (root / "meta_data.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["Brush"].strip() != "Electronic":
                continue
            name, person = row["file_name"].strip(), row["patient_id"].strip()
            if not person or not name or Path(name).name != name or name in sessions:
                raise ValueError("Invalid or duplicate ROBAS electronic session.")
            sessions.add(name)
            windows = list(robas_windows(root / "data_files" / name, counts, lambda values, **_: values))
            if windows:
                actual, values = zip(*windows)
                participants.extend([person] * len(actual))
                labels.extend(actual)
                samples.extend(values)
    return (np.asarray(samples, dtype=float), np.asarray(labels), np.asarray(participants),
            {"sessions": len(sessions), "window_selection": dict(counts)})


def summarize_channels(values):
    low, high = np.percentile(values, [10, 90], axis=1)
    return np.concatenate([values.mean(axis=1), values.std(axis=1), low, high], axis=1)


def invariant_features(samples):
    """Use magnitudes and signed components relative to the window's mean acceleration."""
    accel, gyro = np.split(samples, 2, axis=2)
    average = accel.mean(axis=1, keepdims=True)
    norm = np.linalg.norm(average, axis=2, keepdims=True)
    # A near-zero mean supplies no direction. The two parallel channels will be zero.
    axis = np.divide(average, norm, where=norm > 1e-6, out=np.zeros_like(average))
    channels = []
    for vector in (accel, gyro):
        parallel = np.sum(vector * axis, axis=2, keepdims=True)
        perpendicular = vector - parallel * axis
        channels.extend((np.linalg.norm(vector, axis=2, keepdims=True),
                         parallel, np.linalg.norm(perpendicular, axis=2, keepdims=True)))
    return summarize_channels(np.concatenate(channels, axis=2))


def proper_axis_rotations():
    """The 24 orientation-preserving signed permutations in three dimensions."""
    for order in permutations(range(3)):
        inversions = sum(a > b for i, a in enumerate(order) for b in order[i + 1:])
        parity = (-1) ** inversions
        for signs in product((-1, 1), repeat=3):
            if np.prod(signs) * parity == 1:
                yield order, signs


def rotated_channels(samples, order, signs):
    """Rotate accelerometer and gyroscope together, without changing sample order."""
    return (samples.reshape(*samples.shape[:2], 2, 3)[..., list(order)] * signs).reshape(samples.shape)


def votes_for(model, values):
    votes = model.predict_proba(values)
    guesses = model.classes_[votes.argmax(axis=1)]
    accepted = (votes.max(axis=1) >= VOTE_SHARE) & (vote_margins(votes) >= VOTE_MARGIN)
    return guesses, accepted


def report_predictions(labels, people, guesses, accepted):
    aggregate = summarize(
        dict(subject=subject, actual=actual, predicted=predicted)
        for subject, actual, predicted in zip(people, labels, guesses, strict=True)
    )
    issued = int(accepted.sum())
    correct = int(((guesses == labels) & accepted).sum())
    aggregate["fixed_vote_filter"] = {
        "minimum_vote_share": VOTE_SHARE,
        "minimum_lead": VOTE_MARGIN,
        "issued": issued,
        "correct_exact_zone": correct,
        "fraction_of_windows_issued": issued / len(labels),
        "pooled_accuracy_when_issued": correct / issued if issued else None,
    }
    return aggregate


def evaluate_variant(training, copies, source, target, source_labels, source_people, target_labels, target_people):
    training_labels = np.tile(source_labels, copies)
    training_people = np.tile(source_people, copies)
    held_guesses = np.empty_like(source_labels)
    held_accepted = np.zeros(len(source_labels), dtype=bool)
    for person in sorted(set(source_people)):
        test = source_people == person
        train = training_people != person
        model = ExtraTreesClassifier(**MODEL_OPTIONS).fit(training[train], training_labels[train])
        held_guesses[test], held_accepted[test] = votes_for(model, source[test])
    model = ExtraTreesClassifier(**MODEL_OPTIONS).fit(training, training_labels)
    guesses, accepted = votes_for(model, target)
    return {
        "source_training_copies_per_window": copies,
        "source_person_held_out": report_predictions(source_labels, source_people, held_guesses, held_accepted),
        "independent_robas": report_predictions(target_labels, target_people, guesses, accepted),
    }


def evaluate(macquarie, robas):
    source, source_filters = load_public_data(macquarie, "electric", source_samples)
    source_labels = np.asarray([window.actual for window in source])
    source_people = np.asarray([window.subject for window in source])
    source_values = np.stack([window.features for window in source])
    target_values, target_labels, target_people, target_filters = target_windows(robas)
    if set(source_labels) != set(ZONES) or set(target_labels) != set(ZONES):
        raise ValueError("Both powered datasets must contain all 16 annotated zones.")
    if len(set(source_people)) < 2 or len(set(target_people)) < 2:
        raise ValueError("Both powered datasets must contain multiple people.")
    source_axes, target_axes = summarize_channels(source_values), summarize_channels(target_values)
    # Authors' figures depict +X toward the handle end and opposite signs of +Y
    # toward the bristles. The resulting right-handed half-turn is a candidate.
    target_half_turn = summarize_channels(rotated_channels(target_values, (0, 1, 2), (1, -1, -1)))
    invariant_source, invariant_target = invariant_features(source_values), invariant_features(target_values)
    rotations = list(proper_axis_rotations())
    augmented = np.concatenate([
        summarize_channels(rotated_channels(source_values, order, signs)) for order, signs in rotations
    ])
    variants = {}
    for name, training, copies, source_features, target_features in (
        ("reported_axes", source_axes, 1, source_axes, target_axes),
        ("diagram_x_half_turn", source_axes, 1, source_axes, target_half_turn),
        ("rotation_invariant", invariant_source, 1, invariant_source, invariant_target),
        ("all_proper_axis_rotations", augmented, len(rotations), source_axes, target_axes),
    ):
        variants[name] = evaluate_variant(training, copies, source_features, target_features, source_labels,
                                          source_people, target_labels, target_people)
    return {
        "source": {"reference": "10.5281/zenodo.4118900",
                   "revision": "9bf87cec21ae2bb15baeb56366261b250dc28b74",
                   "people": len(set(source_people)), "windows": len(source), **source_filters},
        "target": {"reference": "ROBAS-UCLA/Toothbrushing-region-detection",
                   "revision": "43b2cb1887bb605a527a460cc666b94b5385dbd5",
                   "people": len(set(target_people)), "windows": len(target_values), **target_filters},
        "model": {"name": "ExtraTreesClassifier", **MODEL_OPTIONS},
        "protocol": "Fixed variants. Whole source participants held out, then fit all source windows and score "
                    "the independent electronic target set. Axis augmentation applies only to source training. "
                    "For the diagram candidate, the fixed target-to-source half-turn applies to both target sensors. "
                    "No target fitting, label-based sensor-frame selection, or vote tuning.",
        "diagram_x_half_turn": {
            "axis_signs": [1, -1, -1],
            "reason": "The handle-end X arrows agree; the figures depict Y on opposing sides of the brush.",
            "macquarie_figure": "https://research-management.mq.edu.au/ws/portalfiles/portal/169681504/169539067.pdf#page=3",
            "robas_figure": "https://raw.githubusercontent.com/gregorypottielab/gregorypottielab.github.io/4778965873eedceeabaad0fa874b649ae561232e/theses/Mahmoud_Essalat_Thesis.pdf#page=44",
        },
        "variants": variants,
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "sklearn": sklearn.__version__},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("macquarie", type=Path, help="source data directory with labeled session folders")
    parser.add_argument("robas", type=Path, help="target dataset with meta_data.csv and data_files/")
    parser.add_argument("--out", type=Path, required=True, help="new aggregate JSON file")
    args = parser.parse_args()
    report = evaluate(args.macquarie, args.robas)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    for name, scores in report["variants"].items():
        local = scores["source_person_held_out"]["resolution"]["whole_zone"]["mean_person_macro_recall"]
        transfer = scores["independent_robas"]["resolution"]["whole_zone"]["mean_person_macro_recall"]
        print(f"{name}: source held-out {local:.2%}, independent ROBAS {transfer:.2%}")


if __name__ == "__main__":
    main()
