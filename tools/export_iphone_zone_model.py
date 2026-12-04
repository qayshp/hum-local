"""Export one person's observer-trained Hum Electric surface model to Hum Coach."""

import argparse
import csv
import json
import math
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

from evaluate_hum_zones import read_manifest
from evaluate_zone_baseline import MODEL_OPTIONS, ZONES
from zone_feedback import check_thresholds


FORMAT = "hum-local-iphone-zone-model"
MAX_BYTES = 8 * 1024 * 1024
MAX_TREES = 128
MAX_NODES = 65_536
FEATURES = 24


def fit_personal_forest(manifest):
    study = read_manifest(manifest, personal=True, require_matching_hand=True)
    if study.model != "HE1":
        raise ValueError("The iPhone surface trial uses a Hum Electric HE1 calibration.")
    if study.sessions < 2:
        raise ValueError("Supply at least two independently recorded brushing sessions.")
    sessions_by_surface = {}
    for window in study.windows:
        sessions_by_surface.setdefault(window.actual, set()).add(window.session)
    insufficient = sorted(zone for zone, sessions in sessions_by_surface.items() if len(sessions) < 2)
    if insufficient:
        raise ValueError("Each surface needs a complete window in two sessions for holdout. Missing repeats for "
                         + ", ".join(insufficient) + ".")
    forest = ExtraTreesClassifier(**MODEL_OPTIONS)
    forest.fit(np.stack([window.features for window in study.windows]), [window.actual for window in study.windows])
    return forest, study.hand


def export_payload(forest, hand, min_vote_share, min_vote_margin):
    """Serialize fitted nodes in the same traversal order as sklearn."""
    check_thresholds(min_vote_share, min_vote_margin)
    if hand not in ("left", "right"):
        raise ValueError("Calibration needs a consistent left or right brushing hand.")
    classes = [str(zone) for zone in forest.classes_]
    if not 2 <= len(classes) <= len(ZONES) or classes != sorted(set(classes)) or not set(classes).issubset(ZONES):
        raise ValueError("The model needs at least two distinct known surface classes in sklearn order.")
    if forest.n_features_in_ != FEATURES:
        raise ValueError("The model must use the 24 Hum motion features.")
    trees = [estimator.tree_ for estimator in forest.estimators_]
    if not 1 <= len(trees) <= MAX_TREES or sum(tree.node_count for tree in trees) > MAX_NODES:
        raise ValueError("The model exceeds the iPhone forest or node count limit.")
    if all(tree.node_count == 1 for tree in trees):
        raise ValueError("Calibration could not separate any windows. Collect more varied labeled trials.")
    return {
        "format": FORMAT, "version": 1, "brush_model": "HE1", "hand": hand, "classes": classes,
        "min_vote_share": min_vote_share, "min_vote_margin": min_vote_margin,
        "trees": [[_export_node(tree, index) for index in range(tree.node_count)] for tree in trees],
    }


def _export_node(tree, index):
    left, right = int(tree.children_left[index]), int(tree.children_right[index])
    if left != -1:
        return {"feature": int(tree.feature[index]), "threshold": float(tree.threshold[index]),
                "left": left, "right": right}
    votes = tree.value[index, 0]
    total = float(votes.sum())
    if not total > 0 or not math.isfinite(total):
        raise ValueError("The model contains an unusable leaf.")
    # Current sklearn stores normalized probabilities. Keep their precise values;
    # older releases may store weighted sample counts instead.
    if not math.isclose(total, 1.0, rel_tol=0, abs_tol=1e-12):
        votes = votes / total
    return {"votes": votes.tolist()}


def export(manifest, destination, *, min_vote_share=0.65, min_vote_margin=0.15):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Choose a new model file. The output path already exists.")
    check_thresholds(min_vote_share, min_vote_margin)
    forest, hand = fit_personal_forest(manifest)
    model = export_payload(forest, hand, min_vote_share, min_vote_margin)
    data = (json.dumps(model, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("The model exceeds the iPhone's 8 MiB limit.")
    temporary = NamedTemporaryFile(dir=destination.parent, prefix=".hum-zone-model-", delete=False)
    staged = Path(temporary.name)
    try:
        with temporary:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        if os.name == "nt":
            staged.rename(destination)
        else:
            os.link(staged, destination)
    finally:
        staged.unlink(missing_ok=True)
    return {"classes": model["classes"], "hand": hand, "trees": len(model["trees"]), "bytes": len(data)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="private CSV with subject,model,file columns")
    parser.add_argument("output", type=Path, help="new model JSON file for Hum Coach")
    parser.add_argument("--min-vote-share", type=float, default=0.65, help="minimum winner vote share (default 0.65)")
    parser.add_argument("--min-vote-margin", type=float, default=0.15, help="minimum gap over the runner-up (default 0.15)")
    args = parser.parse_args(argv)
    try:
        result = export(args.manifest, args.output, min_vote_share=args.min_vote_share, min_vote_margin=args.min_vote_margin)
    except (OSError, ValueError, OverflowError, csv.Error) as error:
        print(f"Could not export the iPhone surface model. {error}", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
