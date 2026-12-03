"""Read the observed motor transitions from a saved hardware trial."""

from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
from uuid import UUID

from .motor import decode_motor_status
from .protocol import characteristic


MOTOR_UUID = UUID(characteristic(4, 2))
COACH_EDGES = {"started", "paused", "resumed", "ended"}


@dataclass(frozen=True)
class TrialMotorEvents:
    start_s: Decimal
    end_s: Decimal
    final_motor_off_s: Decimal
    pause_edges: tuple[tuple[str, Decimal], ...]


def _motor_status(row):
    uuid = row.get("uuid")
    if not isinstance(uuid, str):
        raise ValueError("Expected a characteristic UUID on the packet.")
    if UUID(uuid) != MOTOR_UUID:
        return None
    value = row.get("hex")
    if not isinstance(value, str):
        raise ValueError("Expected hexadecimal motor-channel packet bytes.")
    packet = bytes.fromhex(value)
    status = decode_motor_status(packet)
    if status is not None:
        return status
    # The same characteristic reports battery values under a different opcode.
    if packet[:1] == b"\x22" and len(packet) >= 5:
        return None
    raise ValueError("Unrecognized motor-channel packet.")


def read_trial_motor_events(path: Path) -> TrialMotorEvents:
    """Require one complete session and use host packet arrival times for its edges."""
    ready = False
    last_elapsed = None
    start = end = final_off = paused_at = None
    pause_edges = []
    raw_edges = []
    coach_edges = 0

    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            try:
                row = json.loads(line, parse_float=Decimal, parse_int=Decimal)
                if not isinstance(row, dict) or not isinstance(row.get("event"), str):
                    raise ValueError("Expected a JSON object with an event.")
                elapsed = row.get("elapsed_s")
                if not isinstance(elapsed, Decimal) or not elapsed.is_finite() or elapsed < 0:
                    raise ValueError("Expected finite, nonnegative numeric elapsed_s.")

                event = row["event"]
                # Paired capture may log first-packet telemetry stamped after the packet.
                if event != "capture_status":
                    if last_elapsed is not None and elapsed < last_elapsed:
                        raise ValueError("Motor log times must be nondecreasing.")
                    last_elapsed = elapsed

                if event == "begin":
                    if ready:
                        raise ValueError("More than one readiness event was logged.")
                    ready = True
                elif event == "packet":
                    status = _motor_status(row)
                    if status is None:
                        continue
                    if not status.session_active:
                        if status.motor_on:
                            raise ValueError("The motor is on while the session is inactive.")
                        if start is not None and end is None:
                            end = elapsed
                            final_off = elapsed if paused_at is None else paused_at
                            raw_edges.append("ended")
                        continue
                    if not ready:
                        raise ValueError("Motor session was already active before readiness.")
                    if end is not None:
                        raise ValueError("Another motor session followed completion.")
                    if not status.motor_on:
                        if start is None:
                            raise ValueError("An active, paused session preceded the first motor start.")
                        if paused_at is None:
                            paused_at = elapsed
                            raw_edges.append("paused")
                    elif start is None:
                        start = elapsed
                        raw_edges.append("started")
                    elif paused_at is not None:
                        pause_edges.extend((("pause", paused_at), ("resume", elapsed)))
                        paused_at = None
                        raw_edges.append("resumed")
                elif event == "coach":
                    kind = row.get("kind")
                    if not isinstance(kind, str):
                        raise ValueError("Expected a coach event kind.")
                    if kind == "interrupted":
                        raise ValueError("The coach reported an interrupted motor session.")
                    if kind in COACH_EDGES:
                        if coach_edges >= len(raw_edges) or kind != raw_edges[coach_edges]:
                            raise ValueError("Coach transitions do not match the raw motor packets.")
                        coach_edges += 1
                    elif kind not in {"prompt", "target_reached"}:
                        raise ValueError("Unrecognized coach event.")
                elif event == "capture_status":
                    if (row.get("channel") == "capture" and row.get("state") in ("disconnected", "ended")
                            and end is None):
                        raise ValueError("Capture ended before a complete motor session was observed.")
                elif event == "end":
                    if end is None:
                        raise ValueError("Capture ended before a complete motor session was observed.")
                else:
                    raise ValueError("Unrecognized motor log event.")
            except ValueError as error:
                raise ValueError(f"Motor log line {number}. {error}") from error

    if start is None or end is None or final_off is None:
        raise ValueError("Expected one complete motor start and session end after readiness.")
    if final_off <= start:
        raise ValueError("The final motor stop must follow the first motor start.")
    if coach_edges and coach_edges != len(raw_edges):
        raise ValueError("Coach transitions do not match the raw motor packets.")
    return TrialMotorEvents(start, end, final_off, tuple(pause_edges))
