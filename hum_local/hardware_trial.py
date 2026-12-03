"""Record one disposable brushing and verify repeatable Classic retrieval."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from bleak.exc import BleakError

from . import transport
from .cli import observe, seconds
from .device_info import read_versions
from .hardware_motion import observe_with_motion
from .history import records_count
from .history_probe import probe
from .protocol import characteristic
from .stored_file import decode_stored_file


class TrialSession:
    def __init__(self, emit):
        self.emit = emit
        self.stop = asyncio.Event()
        self.ready = False
        self.start = None
        self.end = None
        self.prompts = []
        self.pauses = 0
        self.problem = None

    def check_motor_state(self, status):
        if self.start is None and status.session_active and not status.motor_on:
            self.problem = "The brush reported an active, paused session before a fresh start was observed."
            self.stop.set()

    def __call__(self, row):
        if row["event"] == "begin":
            if self.problem is None:
                self.ready = True
                self.emit("Ready. Start the brush by hand, run it for about 35 seconds, then stop it once.")
            return
        if row["event"] != "coach":
            return
        kind = row["kind"]
        if kind == "started":
            if self.problem is not None or not self.ready or self.start is not None:
                self.problem = self.problem or "The trial saw a start before readiness or more than one session start."
                self.stop.set()
            else:
                self.start = row["utc"]
                self.emit("Motor started.")
        elif kind == "prompt" and self.start is not None:
            self.prompts.append({"area": row["prompt"], "observed_motor_s": row["elapsed_seconds"]})
            self.emit(f"Timed prompt at {row['elapsed_seconds']:.1f} seconds. {row['prompt']}.")
        elif kind == "paused" and self.start is not None:
            self.pauses += 1
            self.emit("Motor stopped. Waiting for the session to finish.")
        elif kind == "ended" and self.start is not None:
            self.end = row
            self.stop.set()
        elif kind == "interrupted" and self.start is not None:
            self.problem = self.problem or "Motor start was observed, but the session did not send a completion event."

    def result(self):
        return {
            "ready": self.ready, "start_utc": self.start,
            "end_utc": self.end["utc"] if self.end else None,
            "observed_motor_s": round(self.end["elapsed_seconds"], 3) if self.end else None,
            "timed_prompts": self.prompts, "pause_events": self.pauses,
            "problem": self.problem,
        }


async def pending_after_session(identifier, connect, wait, report, *, interval=1.0):
    try:
        async with asyncio.timeout(wait):
            while True:
                try:
                    async with connect(identifier) as client:
                        count = await records_count(client)
                except (BleakError, OSError, ValueError) as error:
                    report["last_queue_read_error"] = str(error) or type(error).__name__
                else:
                    report["post_session_counts"].append(count)
                    if count:
                        return count
                await asyncio.sleep(interval)
    except TimeoutError:
        return None


def stored_timing(path, motor):
    with path.open("rb") as stream:
        file = decode_stored_file(stream.read(10251))
    if file.family != "Classic" or file.header_status != 0:
        raise ValueError("The new file is not a successfully decoded Classic brushing.")
    saved_time = datetime.fromtimestamp(file.timestamp_seconds, timezone.utc)
    host_start = datetime.fromisoformat(motor["start_utc"])
    active = file.active_time_ms / 1000
    return {
        "family": file.family, "format_version": file.version, "samples": file.sample_count,
        "device_timestamp_utc": saved_time.isoformat(), "stored_active_s": active,
        "device_timestamp_minus_host_start_s": (saved_time - host_start).total_seconds(),
        "stored_active_minus_observed_motor_s": round(active - motor["observed_motor_s"], 3),
    }


async def run_trial(identifier, directory, *, observe_seconds=180, queue_wait=30,
                    emit=print, connect=None, queue_interval=1.0, motion_hand=None):
    """Check the live stream and retained queue head on one initially empty handle."""
    if not identifier.strip():
        raise ValueError("Supply the identifier of one disposable test handle.")
    if motion_hand is not None and motion_hand not in {"left", "right"}:
        raise ValueError("Specify left or right for a paired motion capture.")
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    connect = transport.connect if connect is None else connect
    report = {"state": "incomplete", "stage": "preflight", "post_session_counts": []}
    session = TrialSession(emit)
    try:
        async with connect(identifier) as client:
            if client.services.get_characteristic(characteristic(6, 1)) is None:
                raise ValueError("This trial needs the Classic file service.")
            try:
                async with asyncio.timeout(8):
                    report["versions"] = await read_versions(client)
            except (BleakError, OSError, ValueError) as error:
                report["versions_unavailable"] = str(error) or type(error).__name__
            report["initial_count"] = await records_count(client)
            if report["initial_count"] != 0:
                report["error"] = "The trial needs an empty queue before starting the disposable brushing."
                return report
            report["stage"] = "observe"
            if motion_hand is None:
                args = SimpleNamespace(out=directory / "motor.jsonl", seconds=observe_seconds, profile="trial")
                await observe(client, args, on_event=session, stop_event=session.stop,
                              on_motor=session.check_motor_state)
            else:
                report["motion"] = dict(hand=motion_hand, valid_samples=0, motor_on_samples=0, unknown_packets=0,
                                        motor_on_discontinuities=0, cleanup_errors=[], stream_disable="unconfirmed")
                await observe_with_motion(client, directory, motion_hand, observe_seconds, session, report["motion"])
        report["motor"] = session.result()
        if session.end is None or session.problem is not None:
            report["error"] = session.problem or "No complete brushing followed the ready message."
            return report
        emit("Motor session finished. Checking for exactly one newly stored recording.")
        report["stage"] = "wait_for_file"
        count = await pending_after_session(identifier, connect, queue_wait, report, interval=queue_interval)
        if count is None:
            report["error"] = ("All completed queue reads returned zero before the wait ended."
                               if report["post_session_counts"] else
                               "No queue count could be read before the wait ended.")
            return report
        if count != 1:
            report["error"] = f"The brush reports {count} pending files. No file was selected."
            return report
        report["stage"] = "repeat_file"
        result = await probe(identifier, directory / "history", connect=connect)
        report["history"] = result
        if result["copies"]:
            report["stored"] = stored_timing(Path(result["copies"][0]["path"]), report["motor"])
        if result["status"] == "repeatable":
            motion = report.get("motion")
            if motion is not None and (not motion["motor_on_samples"] or motion["cleanup_errors"]
                                       or motion["stream_disable"] == "unconfirmed"):
                if motion["cleanup_errors"] or motion["stream_disable"] == "unconfirmed":
                    error = "The motion stream cleanup could not be confirmed."
                else:
                    error = "No valid raw IMU sample arrived during an observed motor-on interval."
                report.update(state="motion_incomplete", stage="complete", error=error)
            else:
                report.update(state="observed_and_repeatable", stage="complete")
        else:
            report["error"] = result.get("error", f"History check returned {result['status']}.")
    except (BleakError, OSError, ValueError) as error:
        report["error"] = str(error) or type(error).__name__
    except asyncio.CancelledError:
        report["state"] = "cancelled"
        raise
    finally:
        if report.get("stage") != "preflight":
            report["motor"] = session.result()
        with (directory / "report.json").open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identifier", help="one known handle with an initially empty queue")
    parser.add_argument("--out-dir", type=Path, required=True, help="new private trial directory")
    parser.add_argument("--observe-seconds", type=seconds, default=180)
    parser.add_argument("--queue-wait", type=seconds, default=30)
    parser.add_argument("--motion-hand", choices=("left", "right"),
                        help="also capture live raw IMU with the specified handedness setting")
    args = parser.parse_args(argv)
    try:
        result = asyncio.run(run_trial(args.identifier, args.out_dir, observe_seconds=args.observe_seconds,
                                       queue_wait=args.queue_wait, motion_hand=args.motion_hand,
                                       emit=lambda line: print(line, file=sys.stderr, flush=True)))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not start the hardware trial. {error}\n")
    except KeyboardInterrupt:
        return 130
    print(json.dumps(result, indent=2))
    return 0 if result["state"] == "observed_and_repeatable" else 1


if __name__ == "__main__":
    raise SystemExit(main())
