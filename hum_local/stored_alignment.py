"""Compare internal pauses in a saved Classic brushing and its live motor log."""

import argparse
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path

from .pause_alignment import compare_pause_edges
from .stored_file import decode_stored_file, summarize_activity
from .trial_motor_events import read_trial_motor_events


def seconds(text):
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise argparse.ArgumentTypeError("Specify a finite number of seconds.") from error
    if not value.is_finite():
        raise argparse.ArgumentTypeError("Specify a finite number of seconds.")
    return value


def compare_trial(frame: Path, motor_log: Path, *, max_host_delay_s: Decimal,
                  stored_edge_uncertainty_s: Decimal, search_bounds=None):
    """Report which origins are compatible if both streams marked the same internal pauses."""
    with frame.open("rb") as stream:
        data = stream.read(10251)
    record = decode_stored_file(data)
    if record.family != "Classic" or record.header_status != 0:
        raise ValueError("Use a successfully decoded Classic recording from the same trial.")
    activity = summarize_activity(record)
    active_bouts = [interval for interval in activity.intervals if interval.active]
    if not active_bouts:
        raise ValueError("The Classic recording contains no active samples to compare.")
    stored_edges = tuple(
        edge for left, right in zip(active_bouts, active_bouts[1:])
        for edge in (("pause", Decimal(left.end_ms).scaleb(-3)),
                     ("resume", Decimal(right.start_ms).scaleb(-3)))
    )
    live = read_trial_motor_events(motor_log)
    result = compare_pause_edges(live.pause_edges, stored_edges, max_host_delay_s=max_host_delay_s,
                                 stored_edge_uncertainty_s=stored_edge_uncertainty_s, search_bounds=search_bounds)
    paused = sum(resumed[1] - stopped[1] for stopped, resumed in zip(live.pause_edges[::2], live.pause_edges[1::2]))
    result.update(
        frame_sha256=sha256(data).hexdigest(),
        stored_sample_period_s=str(Decimal(record.sample_period_ms).scaleb(-3)),
        stored_active_s=str(Decimal(record.active_time_ms).scaleb(-3)),
        stored_sample_count=record.sample_count,
        observed_motor_start_s=str(live.start_s),
        observed_final_motor_off_s=str(live.final_motor_off_s),
        observed_session_end_s=str(live.end_s),
        observed_motor_on_s=str(live.final_motor_off_s - live.start_s - paused),
        max_host_delay_s=str(max_host_delay_s),
        stored_edge_uncertainty_s=str(stored_edge_uncertainty_s),
        prior_offset_bounds_s=[str(bound) for bound in search_bounds] if search_bounds is not None else None,
        live_pause_edges=[{"kind": kind, "time_s": str(when)} for kind, when in live.pause_edges],
        stored_pause_edges=[{"kind": kind, "time_s": str(when)} for kind, when in stored_edges],
    )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path, help="the verified Classic file from the paired trial")
    parser.add_argument("motor_log", type=Path, help="the completed motor.jsonl from the same brushing")
    parser.add_argument("--max-host-delay", type=seconds, required=True,
                        help="assumed upper bound on delay from motor transition to host notification, in seconds")
    parser.add_argument("--stored-edge-uncertainty", type=seconds, required=True,
                        help="assumed uncertainty on either side of each Classic sample boundary, in seconds")
    parser.add_argument("--origin-window", nargs=2, type=seconds, metavar=("MIN", "MAX"),
                        help="optional independent bounds in host elapsed seconds for the first stored interval")
    args = parser.parse_args(argv)
    try:
        result = compare_trial(args.frame, args.motor_log, max_host_delay_s=args.max_host_delay,
                               stored_edge_uncertainty_s=args.stored_edge_uncertainty,
                               search_bounds=tuple(args.origin_window) if args.origin_window else None)
    except (OSError, ArithmeticError, ValueError) as error:
        parser.exit(1, f"Could not compare the live and stored timings. {error}\n")
    print(json.dumps(result, indent=2))
    return int(result["state"] != "compatible")


if __name__ == "__main__":
    raise SystemExit(main())
