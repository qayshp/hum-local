"""Recover recorded brushing time for each of the 16 mouth surfaces."""

import argparse
import base64
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import sys

from .legacy_history import ZONES
from .stored_file import decode_stored_file


MAX_SCORE_REPORT_BYTES = 1024 * 1024


@dataclass(frozen=True)
class SurfaceTime:
    zone: str
    effective_ms: int | None
    expected_ms: int | None
    passes: int | None

    @property
    def surface(self) -> str:
        jaw = "Lower" if self.zone.startswith("Lo") else "Upper"
        area = "front teeth"
        if "Mol" in self.zone:
            area = ("left" if "Le" in self.zone else "right") + " molars"
        side = {"Occ": "chewing", "Ext": "outer", "Int": "inner"}[self.zone[-3:]]
        return f"{jaw} {area}, {side}"


@dataclass(frozen=True)
class SurfacePass:
    zone: str
    pass_index: int
    pass_datetime: int
    effective_ms: int


def _duration(value, field):
    if type(value) is not int or value < 0:
        raise ValueError(f"Expected a nonnegative integer for {field}.")
    return value


def _processed_payload(record, *, require_complete=False):
    if not isinstance(record, dict):
        raise ValueError("Expected one brushing session as a JSON object.")
    payload = record.get("processed_data", record)
    if isinstance(payload, str):
        payload = json.loads(payload)
    if not isinstance(payload, dict) or not set(ZONES).intersection(payload):
        raise ValueError("No supported 16-zone processed_data object in this session.")
    if "version" in payload and (type(payload["version"]) is not int or payload["version"] != 1):
        raise ValueError(f"Unsupported processed brushing version {payload['version']!r}.")
    if any(key.startswith(("Lo", "Up")) and key not in ZONES for key in payload):
        raise ValueError("The session contains an unsupported zone scheme.")
    if require_complete and (payload.get("version") != 1 or not all(zone in payload for zone in ZONES)):
        raise ValueError("Default check-up scoring requires a version 1 session with all 16 zones.")
    return payload


def _ios_processed_data(record):
    fields = record.get("fields")
    if record.get("table") != "KLBrushing" or not isinstance(fields, dict):
        raise ValueError("Expected one iOS Realm KLBrushing row with a fields object.")
    first_partial = None
    for name in ("kmlJson", "jsonData"):
        payload = fields.get(name)
        try:
            if isinstance(payload, dict) and payload.get("encoding") == "base64":
                data = payload.get("data")
                if isinstance(data, str):
                    payload = base64.b64decode(data, validate=True).decode("utf-8")
            if not isinstance(payload, str):
                continue
            parsed = _processed_payload({"processed_data": payload})
            if parsed.get("version") != 1:
                continue
            rows = _processed_rows(parsed)
        except ValueError:
            continue
        if all(row.effective_ms is not None for row in rows):
            return parsed, rows
        if first_partial is None:
            first_partial = parsed, rows
    if first_partial is not None:
        return first_partial
    raise ValueError("No supported version 1 surface data in iOS Realm kmlJson or jsonData.")


def surface_times(record: dict) -> list[SurfaceTime]:
    """Decode a legacy record, app-produced 16-zone session, or iOS Realm export row."""
    if not isinstance(record, dict):
        raise ValueError("Expected one brushing session as a JSON object.")

    if record.get("source") == "iOS Realm":
        return _ios_processed_data(record)[1]

    if "motor_on_primary_zone_ms" in record:
        measured = record["motor_on_primary_zone_ms"]
        if not isinstance(measured, dict) or set(measured).difference(ZONES):
            raise ValueError("Unexpected legacy zone map.")
        rows = [SurfaceTime(zone, _duration(measured.get(zone, 0), zone), None, None)
                for zone in ZONES]
        if sum(row.effective_ms for row in rows) > _duration(record.get("motor_on_ms"), "motor_on_ms"):
            raise ValueError("Zone time exceeds observed motor time.")
        return rows

    payload = _processed_payload(record)
    return _processed_rows(payload)


def _processed_zones(payload):
    for zone in ZONES:
        if zone not in payload:
            yield zone, None, ()
            continue
        data = payload[zone]
        if not isinstance(data, dict) or not isinstance(data.get("passes"), list):
            raise ValueError(f"Missing or invalid passes for {zone}.")
        expected = _duration(data.get("expected_time"), f"{zone}.expected_time")
        passes = []
        for item in data["passes"]:
            if not isinstance(item, dict) or type(item.get("pass_datetime")) is not int:
                raise ValueError(f"Invalid pass for {zone}.")
            duration = _duration(item.get("effective_time"), f"{zone}.effective_time")
            passes.append((item["pass_datetime"], duration * 100))
        yield zone, expected * 100, passes


def _processed_rows(payload):
    return [SurfaceTime(zone, None, None, None) if expected is None else
            SurfaceTime(zone, sum(duration for _, duration in passes), expected, len(passes))
            for zone, expected, passes in _processed_zones(payload)]


def surface_passes(record: dict) -> list[SurfacePass]:
    """Read per-zone passes in their saved order and preserve pass_datetime verbatim."""
    if isinstance(record, dict) and record.get("source") == "iOS Realm":
        payload, _ = _ios_processed_data(record)
    else:
        payload = _processed_payload(record)
    return [SurfacePass(zone, index, saved_time, duration)
            for zone, _, passes in _processed_zones(payload)
            for index, (saved_time, duration) in enumerate(passes, 1)]


def default_checkup(record: dict) -> dict:
    """Reproduce the stock Android native default score for a complete v1 session."""
    if isinstance(record, dict) and record.get("source") == "iOS Realm":
        _, rows = _ios_processed_data(record)
        if any(row.effective_ms is None for row in rows):
            raise ValueError("Default check-up scoring requires a version 1 session with all 16 zones.")
    else:
        rows = _processed_rows(_processed_payload(record, require_complete=True))
    return checkup_from_times({row.zone: row.effective_ms for row in rows})


def checkup_from_times(times):
    """Apply the same default model to a complete set of effective milliseconds."""
    if not isinstance(times, dict) or times.keys() != set(ZONES):
        raise ValueError("Expected effective times for all 16 zones.")
    goal_ms = 5000
    per_zone = {}
    for zone in ZONES:
        percent = (_duration(times[zone], zone) * 100 + goal_ms // 2) // goal_ms
        per_zone[zone] = min(100, percent)
    total = (sum(per_zone.values()) + len(ZONES) // 2) // len(ZONES)
    return {"zone_goal_ms": goal_ms, "coverage_percent": total, "zone_percent": per_zone}


def validate_model_score(report, frame, digest):
    """Check an HE1 replay report against a previously verified Classic frame and its digest."""
    if not isinstance(report, dict) or report.get("brush_model") != "HE1":
        raise ValueError("Expected an offline HE1 replay report.")
    if report.get("frame_sha256") != digest:
        raise ValueError("The replay SHA-256 differs from the selected archive receipt.")
    decoded = decode_stored_file(frame)
    if decoded.family != "Classic" or decoded.header_status or not decoded.samples:
        raise ValueError("Scoring requires a successful Classic v2 recording with motion samples.")
    for field, expected in (("timestamp_seconds", decoded.timestamp_seconds), ("motor_on_ms", decoded.active_time_ms)):
        if type(report.get(field)) is not int or report[field] != expected:
            raise ValueError(f"The replay {field} differs from the original recording.")
    duration = report.get("duration_ms")
    if type(duration) is not int or duration < 0:
        raise ValueError("The replay duration_ms must be a nonnegative integer.")
    coverage = report.get("coverage_percent")
    if type(coverage) is not int or not 0 <= coverage <= 100:
        raise ValueError("The replay coverage_percent must be an integer from 0 to 100.")
    if not isinstance(report.get("processed_data"), dict):
        raise ValueError("The replay must contain a processed_data object for all 16 surfaces.")
    if coverage != default_checkup({"processed_data": report["processed_data"]})["coverage_percent"]:
        raise ValueError("The replay coverage_percent disagrees with the saved surface passes.")
    return coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path, help="one processed brushing, .legacy.json, or iOS Realm export row")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--checkup", action="store_true",
                        help="print the native default check-up percentages for a complete v1 session as JSON")
    output.add_argument("--passes", action="store_true", help="print original passes and their saved timing fields")
    args = parser.parse_args()
    try:
        with args.session.open(encoding="utf-8-sig") as stream:
            record = json.load(stream)
        if args.checkup:
            print(json.dumps(default_checkup(record), indent=2))
            return
        rows = surface_passes(record) if args.passes else surface_times(record)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not read recorded surfaces: {error}\n")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    if args.passes:
        writer.writerow(("zone", "pass_index", "pass_datetime", "effective_ms"))
        writer.writerows((row.zone, row.pass_index, row.pass_datetime, row.effective_ms) for row in rows)
        return
    writer.writerow(("zone", "surface", "recorded_seconds", "expected_seconds", "passes"))
    for row in rows:
        writer.writerow((row.zone, row.surface,
                         row.effective_ms / 1000 if row.effective_ms is not None else None,
                         row.expected_ms / 1000 if row.expected_ms is not None else None, row.passes))


if __name__ == "__main__":
    main()
