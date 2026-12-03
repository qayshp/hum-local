"""Estimate brush position with a private, locally fitted Hum motion model.

Use calibration and input from the same brush model, mounting and handedness.
Output is an experimental estimate among the observed training labels. It
provides no brushing credit or coverage measurement. Use
evaluate_hum_zones.py on separate sessions to measure generalization.
"""

import argparse
import asyncio
import csv
import json
import math
from pathlib import Path
import sys
from time import monotonic

from bleak.exc import BleakError
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

from evaluate_hum_zones import read_manifest
from evaluate_zone_baseline import MODEL_OPTIONS, window_features
from hum_local import transport
from hum_local.labels import check_scales
from hum_local.sensors import decode_raw, read_scale_factors, stream_raw


def read_header(stream):
    try:
        header = json.loads(stream.readline())
        if not isinstance(header, dict) or header.get("event") != "sensor_scales":
            raise ValueError("missing scale header")
        factors = check_scales(header)
        profile = header.get("profile")
        if not isinstance(profile, str) or not profile.strip():
            raise ValueError("missing profile")
    except (ValueError, OverflowError) as error:
        raise ValueError("Expected an imu --with-scales header with valid scale factors and handedness.") from error
    return header["hand"], profile, factors


def fit_calibration(manifest, personal=False):
    study = read_manifest(manifest, personal, require_matching_hand=True)
    forest = ExtraTreesClassifier(**MODEL_OPTIONS)
    forest.fit(np.stack([w.features for w in study.windows]), [w.actual for w in study.windows])
    if all(tree.tree_.node_count == 1 for tree in forest.estimators_):
        raise ValueError("Calibration could not separate any windows. Collect more varied labeled trials.")
    return forest, study.hand


class WindowEstimator:
    def __init__(self, forest, accel_scale, gyro_scale):
        self.forest = forest
        self.factors = np.repeat([accel_scale, gyro_scale], 3)
        self.samples = []
        self.previous_elapsed = None
        self.previous_tick = None
        self.start_s = None
        self.estimates = 0
        self.discarded = 0
        self.unknown = 0

    def reset_window(self):
        self.discarded += len(self.samples)
        self.samples.clear()
        self.previous_tick = None

    def feed(self, elapsed, data):
        if (type(elapsed) not in (float, int) or not math.isfinite(elapsed) or elapsed < 0
                or (self.previous_elapsed is not None and elapsed < self.previous_elapsed)):
            raise ValueError("Invalid host elapsed time in sensor input.")
        host_gap = self.previous_elapsed is not None and elapsed - self.previous_elapsed > 0.25
        self.previous_elapsed = elapsed
        if len(data) != 20:
            self.unknown += 1
            self.reset_window()
            return None
        sample = decode_raw(data)
        if host_gap or (self.previous_tick is not None and sample.tick != (self.previous_tick + 1) % 65536):
            self.reset_window()
        if not self.samples:
            self.start_s = elapsed
        self.previous_tick = sample.tick
        self.samples.append(sample.accel + sample.gyro)
        if len(self.samples) < 50:
            return None
        features = window_features(np.asarray(self.samples) * self.factors)
        self.samples.clear()
        weights = self.forest.predict_proba(features.reshape(1, -1))[0]
        winners = np.flatnonzero(weights == weights.max())
        zone = str(self.forest.classes_[winners[0]]) if len(winners) == 1 else None
        self.estimates += 1
        return {"event": "experimental_zone_estimate", "start_s": self.start_s, "end_s": elapsed,
                "estimated_zone": zone}

    def summary(self):
        return {"event": "experimental_estimate_summary", "windows": self.estimates,
                "unused_partial_samples": self.discarded + len(self.samples), "unknown_packets": self.unknown}


def replay(path, forest, calibration_hand, limit, emit):
    with path.open(encoding="utf-8-sig") as source:
        hand, profile, factors = read_header(source)
        if hand != calibration_hand:
            raise ValueError("Replay handedness differs from calibration.")
        estimator = WindowEstimator(forest, factors["accel"], factors["gyro"])
        for number, line in enumerate(source, 2):
            try:
                row = json.loads(line)
                if not isinstance(row, dict) or row.get("profile") != profile or "event" in row:
                    raise ValueError("expected packets from one capture")
                estimate = estimator.feed(row["elapsed_s"], bytes.fromhex(row["hex"]))
            except (KeyError, TypeError, ValueError, OverflowError) as error:
                raise ValueError(f"Invalid replay packet at line {number}.") from error
            if estimate is not None:
                emit(estimate)
                if estimator.estimates >= limit:
                    break
        return estimator.summary()


async def live(identifier, hand, seconds, forest, limit, emit):
    async with transport.connect(identifier) as client:
        scales = await read_scale_factors(client)
        estimator = WindowEstimator(forest, scales.accel, scales.gyro)
        started = monotonic()
        finished = asyncio.get_running_loop().create_future()

        def receive(_, data):
            if finished.done():
                return
            try:
                estimate = estimator.feed(monotonic() - started, data)
                if estimate is not None:
                    emit(estimate)
                    if estimator.estimates >= limit:
                        finished.set_result(None)
            except Exception as error:
                finished.set_exception(error)

        task = asyncio.create_task(stream_raw(client, seconds, hand == "right", receive))
        try:
            await asyncio.wait([task, finished], return_when=asyncio.FIRST_COMPLETED)
            if finished.done():
                finished.result()
        finally:
            if not finished.done():
                finished.cancel()
            if not task.done():
                task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        return estimator.summary()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="private CSV with subject,model,file columns")
    parser.add_argument("--personal", action="store_true", help="require one calibration participant")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--replay", type=Path, help="original imu --with-scales JSONL capture")
    source.add_argument("--identifier", help="specific known brush identifier for a live trial")
    parser.add_argument("--hand", choices=("left", "right"), help="required for a live trial")
    parser.add_argument("--seconds", type=float, help="live trial duration (up to 300 seconds)")
    parser.add_argument("--max-estimates", type=int, default=120, help="maximum windows to report (1–600)")
    args = parser.parse_args(argv)
    if not 1 <= args.max_estimates <= 600:
        parser.error("--max-estimates must be between 1 and 600")
    if args.identifier is not None:
        if not args.identifier.strip() or not args.hand or args.seconds is None or not 0 < args.seconds <= 300:
            parser.error("live mode requires a nonblank --identifier, --hand and --seconds within (0, 300]")
    elif args.hand or args.seconds is not None:
        parser.error("--hand and --seconds apply only to --identifier")

    def emit(row):
        print(json.dumps(row, separators=(",", ":")), flush=True)

    try:
        forest, calibration_hand = fit_calibration(args.manifest, args.personal)
        if args.replay is not None:
            result = replay(args.replay, forest, calibration_hand, args.max_estimates, emit)
        else:
            if args.hand != calibration_hand:
                raise ValueError("Requested live handedness differs from calibration.")
            result = asyncio.run(live(args.identifier, args.hand, args.seconds, forest, args.max_estimates, emit))
        emit(result)
        if result["windows"] == 0:
            print("No complete 50-sample motion window received.", file=sys.stderr)
            return 1
    except KeyboardInterrupt:
        return 130
    except (BleakError, OSError) as error:
        print(f"Calibration input or brush connection failed ({type(error).__name__}).", file=sys.stderr)
        return 1
    except (ValueError, csv.Error) as error:
        print(f"Zone trial failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
