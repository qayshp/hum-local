"""Measure how often held-out 16-zone predictions recover jaw and surface type."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import mean


def summarize(rows):
    folds = defaultdict(list)
    for row in rows:
        folds[row["subject"]].append((row["actual"], row["predicted"]))
    if not folds:
        raise ValueError("No held-out predictions")
    result = {}
    for task, project in (("whole_zone", lambda z: z), ("jaw", lambda z: z[:2]),
                          ("surface_type", lambda z: z[-3:])):
        scores = []
        for pairs in folds.values():
            total, correct = Counter(), Counter()
            for observed, predicted in pairs:
                actual = project(observed)
                total[actual] += 1
                if actual == project(predicted):
                    correct[actual] += 1
            scores.append(mean(correct[zone] / count for zone, count in total.items()))
        result[task] = {"mean_person_macro_recall": mean(scores),
                        "lowest_person_macro_recall": min(scores),
                        "highest_person_macro_recall": max(scores)}
    errors = Counter((a, p) for pairs in folds.values() for a, p in pairs if a != p)
    return {"people": len(folds), "windows": sum(map(len, folds.values())), "resolution": result,
            "most_frequent_errors": [{"actual": a, "predicted": p, "windows": n}
                                     for (a, p), n in sorted(errors.items(),
                                         key=lambda item: (-item[1], item[0]))[:5]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path, help="held-out predictions CSV from evaluate_zone_baseline")
    args = parser.parse_args()
    with args.predictions.open(encoding="utf-8-sig", newline="") as stream:
        print(json.dumps(summarize(csv.DictReader(stream)), indent=2))


if __name__ == "__main__":
    main()
