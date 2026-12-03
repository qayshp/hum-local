"""Estimate brush position with a private, locally fitted Hum motion model.

Use calibration and input from the same brush model, mounting and handedness.
Output is an experimental estimate among the observed training labels. It
provides no brushing credit or coverage measurement. Use
evaluate_hum_zones.py on separate sessions to measure generalization.
"""

import argparse
import asyncio
from contextlib import nullcontext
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
from zone_feedback import accepts_vote, check_thresholds, vote_margins
from hum_local import transport
from hum_local.labels import check_scales
from hum_local.live_capture import capture_live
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
    def __init__(self, forest, accel_scale, gyro_scale, thresholds=None):
        self.forest = forest
        self.factors = np.repeat([accel_scale, gyro_scale], 3)
        self.samples = []
        self.previous_elapsed = None
        self.previous_tick = None
        self.start_s = None
        self.estimates = 0
        self.discarded = 0
        self.unknown = 0
        self.abstained = 0
        self.thresholds = thresholds
        if thresholds is not None:
            check_thresholds(*thresholds)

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
        votes = self.forest.predict_proba(features.reshape(1, -1))
        winner = votes[0].argmax()
        share = float(votes[0, winner])
        margin = float(vote_margins(votes)[0])
        accepted = accepts_vote(share, margin, *(self.thresholds or (0.0, 0.0)))
        zone = str(self.forest.classes_[winner]) if accepted else None
        self.estimates += 1
        self.abstained += not accepted
        result = {"event": "experimental_zone_estimate", "start_s": self.start_s, "end_s": elapsed,
                  "estimated_zone": zone}
        if self.thresholds is not None:
            result.update(vote_share=share, vote_margin=margin)
        return result

    def summary(self):
        result = {"event": "experimental_estimate_summary", "windows": self.estimates,
                  "unused_partial_samples": self.discarded + len(self.samples), "unknown_packets": self.unknown}
        if self.thresholds is not None:
            result["abstained_windows"] = self.abstained
        return result


def motor_events(stream):
    previous = -1.0
    for number, line in enumerate(stream, 1):
        try:
            row = json.loads(line)
            if row["event"] != "motor":
                continue
            t, on = row["elapsed_s"], row["motor_on"]
            if (type(on) is not bool or type(t) not in (int, float)
                    or not math.isfinite(t) or not 0 <= t >= previous):
                raise ValueError("invalid motor state or timestamp")
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"Invalid motor event at line {number}.") from error
        previous = t
        yield t, on


def replay(path, forest, calibration_hand, limit, emit, *, thresholds=None, motor_path=None):
    gate = motor_path.open(encoding="utf-8-sig") if motor_path is not None else nullcontext(None)
    with gate as motor_stream, path.open(encoding="utf-8-sig") as source:
        hand, profile, factors = read_header(source)
        if hand != calibration_hand:
            raise ValueError("Replay handedness differs from calibration.")
        estimator = WindowEstimator(forest, factors["accel"], factors["gyro"], thresholds)
        events = motor_events(motor_stream) if motor_stream is not None else iter(())
        scheduled = next(events, None)
        motor_on = motor_stream is None
        previous = -1.0
        for number, line in enumerate(source, 2):
            try:
                row = json.loads(line)
                if not isinstance(row, dict) or row.get("profile") != profile or "event" in row:
                    raise ValueError("expected packets from one capture")
                elapsed = row["elapsed_s"]
                if (type(elapsed) not in (int, float) or not math.isfinite(elapsed)
                        or not 0 <= elapsed >= previous):
                    raise ValueError("invalid host elapsed time")
                previous = elapsed
                data = bytes.fromhex(row["hex"])
                while scheduled is not None and scheduled[0] <= elapsed:
                    _, new_state = scheduled
                    if motor_on != new_state:
                        estimator.reset_window()
                    motor_on = new_state
                    scheduled = next(events, None)
                if not motor_on:
                    continue
                estimate = estimator.feed(elapsed, data)
            except (KeyError, TypeError, ValueError, OverflowError) as error:
                raise ValueError(f"Invalid replay packet at line {number}.") from error
            if estimate is not None:
                emit(estimate)
                if estimator.estimates >= limit:
                    break
        return estimator.summary()


async def live(identifier, hand, seconds, forest, limit, emit, *, thresholds=None, motor_only=False):
    async with transport.connect(identifier) as client:
        scales = await read_scale_factors(client)
        estimator = WindowEstimator(forest, scales.accel, scales.gyro, thresholds)
        started = monotonic()
        finished = asyncio.get_running_loop().create_future()
        motor_on = not motor_only

        def estimate(elapsed, data):
            if finished.done() or not motor_on:
                return
            try:
                result = estimator.feed(elapsed, data)
                if result is not None:
                    emit(result)
                    if estimator.estimates >= limit:
                        finished.set_result(None)
            except Exception as error:
                finished.set_exception(error)

        def motor(_elapsed, status, _data):
            nonlocal motor_on
            if motor_on != status.motor_on:
                estimator.reset_window()
                motor_on = status.motor_on

        def status(_elapsed, channel, state, detail):
            if state == "unavailable" and not finished.done():
                finished.set_exception(ValueError(f"{channel} notifications unavailable. {detail}"))
            if channel == "capture" and state == "disconnected" and not finished.done():
                finished.set_exception(ConnectionError("Brush disconnected during the live trial."))

        if motor_only:
            capture = capture_live(client, seconds=seconds, right_handed=hand == "right", origin=started,
                                   on_motor=motor, on_imu=lambda elapsed, _, data: estimate(elapsed, data),
                                   on_status=status)
        else:
            capture = stream_raw(client, seconds, hand == "right",
                                 lambda _, data: estimate(monotonic() - started, data))
        task = asyncio.create_task(capture)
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
    parser.add_argument("--min-vote-share", type=float, help="minimum winner vote fraction, from zero to one")
    parser.add_argument("--min-vote-margin", type=float, help="minimum gap over the runner-up, from zero to one")
    parser.add_argument("--motor-only", action="store_true", help="estimate only while live motor state is on")
    parser.add_argument("--motor-events", type=Path, help="filter replay using the matching calibration events.jsonl")
    args = parser.parse_args(argv)
    if not 1 <= args.max_estimates <= 600:
        parser.error("--max-estimates must be between 1 and 600")
    if args.identifier is not None:
        if not args.identifier.strip() or not args.hand or args.seconds is None or not 0 < args.seconds <= 300:
            parser.error("live mode requires a nonblank --identifier, --hand and --seconds within (0, 300]")
    elif args.hand or args.seconds is not None:
        parser.error("--hand and --seconds apply only to --identifier")
    if (args.motor_only and args.identifier is None) or (args.motor_events and args.replay is None):
        parser.error("--motor-only applies to live trials and --motor-events applies to replay")
    thresholds = None
    if args.min_vote_share is not None or args.min_vote_margin is not None:
        thresholds = (args.min_vote_share if args.min_vote_share is not None else 0.0,
                      args.min_vote_margin if args.min_vote_margin is not None else 0.0)
        try:
            check_thresholds(*thresholds)
        except ValueError as error:
            parser.error(str(error))

    def emit(row):
        print(json.dumps(row, separators=(",", ":")), flush=True)

    try:
        forest, calibration_hand = fit_calibration(args.manifest, args.personal)
        if args.replay is not None:
            result = replay(args.replay, forest, calibration_hand, args.max_estimates, emit,
                            thresholds=thresholds, motor_path=args.motor_events)
        else:
            if args.hand != calibration_hand:
                raise ValueError("Requested live handedness differs from calibration.")
            result = asyncio.run(live(args.identifier, args.hand, args.seconds, forest, args.max_estimates,
                                      emit, thresholds=thresholds, motor_only=args.motor_only))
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
