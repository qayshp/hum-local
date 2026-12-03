"""Evaluate held-out people in the 2020 brush-attached IMU dataset (Zenodo 4118900)."""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import platform

import numpy as np
import sklearn
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import confusion_matrix


ZONE_MAP = {
    f"{side} {jaw} Jaw {face}": f"{jaw_id}Mol{side_id}{face_id}"
    for side, side_id in (("Left", "Le"), ("Right", "Ri"))
    for jaw, jaw_id in (("Lower", "Lo"), ("Upper", "Up"))
    for face, face_id in (("Front", "Ext"), ("Top", "Occ"), ("Back", "Int"))
}
ZONE_MAP.update({
    f"{jaw} Incisors {face}": f"{jaw_id}Inc{face_id}"
    for jaw, jaw_id in (("Lower", "Lo"), ("Upper", "Up"))
    for face, face_id in (("Front", "Ext"), ("Back", "Int"))
})
ZONES = tuple(sorted(ZONE_MAP.values()))
MODEL_OPTIONS = dict(n_estimators=96, max_features="sqrt", min_samples_leaf=3,
                     class_weight="balanced", random_state=21, n_jobs=1)


@dataclass
class Window:
    subject: str
    session: str
    brush: str
    index: int
    actual: str
    features: np.ndarray


def window_features(samples, *, rate_hz=50):
    """Summarize one second of aligned accel xyz (g), then gyro xyz (deg/s)."""
    values = np.asarray(samples, dtype=float)
    if values.shape != (rate_hz, 6) or not np.isfinite(values).all():
        raise ValueError(f"Expected {rate_hz} finite rows of six brush-IMU axes")
    percentiles = np.percentile(values, [10, 90], axis=0)
    return np.concatenate([values.mean(axis=0), values.std(axis=0), *percentiles])


def read_sensor(path, unit):
    with path.open(encoding="utf-8-sig") as stream:
        header = next(csv.reader([stream.readline()]))
        data_start = stream.tell()
        first = next(csv.reader([stream.readline()]))
        stream.seek(data_start)
        axes = [f"{axis}-axis ({unit})" for axis in "xyz"]
        if not header[1].startswith("timestamp (") or not header[1].endswith(")"):
            raise ValueError(f"Missing capture-clock UTC offset in {path.name}")
        offset = header[1][len("timestamp ("):-1]
        start = datetime.strptime(first[1] + offset, "%Y-%m-%dT%H.%M.%S.%f%z")
        columns = [header.index("elapsed (s)"), *(header.index(axis) for axis in axes)]
        try:
            rows = np.loadtxt(stream, delimiter=",", usecols=columns, ndmin=2)
        except ValueError:
            # One manual recording contains a blank axis cell. Keep its bin missing.
            stream.seek(data_start)
            rows = np.genfromtxt(stream, delimiter=",", usecols=columns, ndmin=2)
    if len(rows) < 2 or not np.isfinite(rows[:, 0]).all() or np.isinf(rows[:, 1:]).any():
        raise ValueError(f"Invalid samples in {path.name}")
    # Five source files have a constant, spreadsheet-rounded epoch column.
    # Capture time + elapsed retains milliseconds and bins by time, even for reordered rows.
    times = round(start.timestamp() * 1000) + np.rint((rows[:, 0] - rows[0, 0]) * 1000).astype(np.int64)
    if (np.diff(times) < 0).any():
        order = np.argsort(times, kind="stable")
        times, rows = times[order], rows[order]
    if times[-1] <= times[0]:
        raise ValueError(f"No recording time span in {path.name}")
    return times, rows[:, 1:]


def bin_means(times, axes, origin, bins):
    """Take mean observations in each 20 ms bin. An empty bin stays missing."""
    index = (times - origin) // 20
    valid = (index >= 0) & (index < bins)
    clipped = index[valid]
    counts = np.bincount(clipped, minlength=bins)
    totals = np.column_stack([np.bincount(clipped, weights=values[valid], minlength=bins)
                              for values in axes.T])
    means = np.full(totals.shape, np.nan)
    return np.divide(totals, counts[:, None], out=means, where=counts[:, None] > 0)


def epoch_ms(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError(f"Annotation time lacks a UTC offset: {value}")
    return round(parsed.timestamp() * 1_000_000) / 1000


def load_session(folder, parts, features_for_window=window_features):
    # The directory encodes both placements as AW. The chosen files encode A for brush-attached.
    prefix = parts.copy()
    prefix[4] = "A"
    prefix = "-".join(prefix[:-1])
    at, accel = read_sensor(folder / f"{prefix}-A.csv", "g")
    gt, gyro = read_sensor(folder / f"{prefix}-G.csv", "deg/s")
    annotations = json.loads((folder / "labels.json").read_text(encoding="utf-8-sig"))
    spans = []
    for label, (start, end) in annotations.items():
        left, right = epoch_ms(start), epoch_ms(end)
        if right <= left or label not in ZONE_MAP:
            raise ValueError(f"Invalid label or time interval in {folder.name}: {label}")
        spans.append((left, right, ZONE_MAP[label]))
    origin = max(at[0], gt[0])
    n_windows = int((min(at[-1], gt[-1]) - origin) // 1000)
    if n_windows <= 0:
        raise ValueError(f"No aligned complete second in {folder.name}")
    samples = np.column_stack([bin_means(at, accel, origin, n_windows * 50),
                               bin_means(gt, gyro, origin, n_windows * 50)])
    windows = []
    dropped = Counter()
    for index in range(n_windows):
        left = origin + index * 1000
        right = left + 1000
        overlapping = [(a, b, zone) for a, b, zone in spans if a < right and b > left]
        if len(overlapping) != 1 or overlapping[0][0] > left or overlapping[0][1] < right:
            dropped["unlabeled_boundary_or_ambiguous"] += 1
            continue
        segment = samples[index * 50:(index + 1) * 50]
        if not np.isfinite(segment).all():
            dropped["missing_sensor_bin"] += 1
            continue
        brush = "electric" if parts[6] == "E" else "manual"
        windows.append(Window(parts[0], "-".join(parts[:2]), brush, index,
                              overlapping[0][2], features_for_window(segment)))
    rates = tuple(float(1000 * (len(t) - 1) / (t[-1] - t[0])) for t in (at, gt))
    return windows, dropped, rates


def load_public_data(root, brush, features_for_window=window_features):
    windows = []
    rates = []
    dropped = Counter()
    labeled_sessions = 0
    for folder in sorted(root.iterdir()):
        if folder.name == "sample" or not folder.is_dir() or not (folder / "labels.json").is_file():
            continue
        parts = folder.name.split("-")
        if len(parts) != 9 or parts[4] != "AW" or parts[6] not in {"E", "M"} or parts[8] != "AG":
            raise ValueError(f"Unexpected labeled folder name: {folder.name}")
        if brush != "all" and parts[6] != {"electric": "E", "manual": "M"}[brush]:
            continue
        rows, discarded, frequency = load_session(folder, parts, features_for_window)
        windows.extend(rows)
        dropped.update(discarded)
        rates.append(frequency)
        labeled_sessions += 1
    if not windows:
        raise ValueError("No usable labeled sessions. Supply the folder containing S1-S1-… subfolders.")
    return windows, {
        "selected_labeled_sessions": labeled_sessions,
        "discarded_whole_seconds": dict(dropped),
        "recording_mean_rate_hz_range": {
            name: [float(min(values)), float(max(values))]
            for name, values in zip(("accel", "gyro"), zip(*rates))
        },
    }


def evaluate(windows, *, include_vote_margin=False, feature_count=24):
    """Return per-person balanced metrics and held-out window predictions. No model is saved."""
    participants = np.array([w.subject for w in windows])
    labels = np.array([w.actual for w in windows])
    study_zones = tuple(sorted(set(labels)))
    if len(set(participants)) < 2 or len(study_zones) < 2 or not set(study_zones).issubset(ZONES):
        raise ValueError("Evaluation needs at least two participants and two or more known surface labels")
    features = np.stack([w.features for w in windows])
    if features.shape != (len(windows), feature_count) or not np.isfinite(features).all():
        raise ValueError(f"Each window must contain {feature_count} finite features")

    results, predictions = [], []
    for person in sorted(set(participants)):
        test = participants == person
        model = ExtraTreesClassifier(**MODEL_OPTIONS)
        model.fit(features[~test], labels[~test])
        probabilities = model.predict_proba(features[test])
        predicted = model.classes_[probabilities.argmax(axis=1)]
        counts = Counter(labels[~test])
        majority = min(counts, key=lambda k: (-counts[k], k))
        actual = labels[test]
        matrix = confusion_matrix(actual, predicted, labels=study_zones)
        present = matrix.sum(axis=1) > 0
        recalls = matrix.diagonal()[present] / matrix.sum(axis=1)[present]
        results.append({
            "subject": str(person), "test_windows": len(actual), "test_zones": int(present.sum()),
            "balanced_accuracy": float(recalls.mean()), "accuracy": float(np.mean(predicted == actual)),
            "majority_class": str(majority),
            "majority_balanced_accuracy": float((majority in actual) / present.sum()),
            "majority_accuracy": float(np.mean(actual == majority)),
        })
        margins = None
        if include_vote_margin:
            from zone_feedback import vote_margins
            margins = vote_margins(probabilities)
        for index, (point, guess, confidence) in enumerate(
            zip(np.flatnonzero(test), predicted, probabilities.max(axis=1))
        ):
            w = windows[point]
            row = dict(subject=w.subject, session=w.session, brush=w.brush,
                       window_index=w.index, actual=w.actual, predicted=str(guess),
                       confidence=float(confidence), baseline=str(majority))
            if margins is not None:
                row["vote_margin"] = float(margins[index])
            predictions.append(row)

    summary = {
        "subjects": len(results), "sessions": len({(w.subject, w.session) for w in windows}),
        "windows": len(windows), "classes": list(study_zones), "folds": results,
        "mean_person_balanced_accuracy": float(np.mean([r["balanced_accuracy"] for r in results])),
        "mean_person_majority_balanced_accuracy": float(np.mean([r["majority_balanced_accuracy"] for r in results])),
        "uniform_guess_expected_balanced_accuracy": 1 / len(study_zones),
        "model": {"name": "ExtraTreesClassifier", **MODEL_OPTIONS},
    }
    return summary, predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="directory containing labeled session folders")
    parser.add_argument("--brush", choices=("electric", "manual", "all"), default="electric")
    parser.add_argument("--out", type=Path, required=True, help="aggregate evaluation JSON")
    parser.add_argument("--predictions", type=Path, help="optional private window predictions CSV")
    args = parser.parse_args()
    if args.predictions and args.predictions.resolve() == args.out.resolve():
        parser.error("Use distinct paths for metrics and predictions")
    windows, extraction = load_public_data(args.data, args.brush)
    metrics, predictions = evaluate(windows)
    metrics.update(dataset="https://doi.org/10.5281/zenodo.4118900", brush=args.brush,
                   extraction=extraction, feature_order="mean, population SD, percentile 10, percentile 90 per axis",
                   window="One wholly labeled second, non-overlapping; 20 ms means for each axis",
                   validation="Leave one participant out; balanced accuracy averages recall of zones represented in that participant",
                   python=platform.python_version(), numpy=np.__version__, sklearn=sklearn.__version__)
    args.out.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    if args.predictions:
        with args.predictions.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(predictions[0]))
            writer.writeheader()
            writer.writerows(predictions)
    print(f"{args.brush}: {metrics['subjects']} people, {metrics['sessions']} sessions, "
          f"{metrics['windows']} windows; mean held-out balanced accuracy "
          f"{metrics['mean_person_balanced_accuracy']:.1%}")


if __name__ == "__main__":
    main()
