"""Combine local brush captures and app exports as a family timeline CSV."""

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sys

from .stored_file import decode_stored_file
from .surfaces import default_checkup, surface_times


FIELDS = ("profile", "start_utc", "active_seconds", "source", "status", "file")
ROOM_FIELDS = ("source_line", "room_row_id", "room_profile_id", "app_duration_seconds",
               "room_locally_deleted", "room_fake_brushing", "coverage_status",
               "surfaces_with_times", "default_checkup_percent")
HEALTH_FIELDS = ("apple_health_end_utc", "apple_health_elapsed_seconds",
                 "apple_health_source_name", "apple_health_source_version")
HEALTH_INPUT_FIELDS = {"start", "end", "duration_seconds", "source_name", "source_version"}


def observed(path, profile):
    start = None
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            if item.get("event") != "coach":
                continue
            if item["profile"] != profile:
                raise ValueError(f"folder alias {profile!r} differs from capture alias {item['profile']!r}")
            if item["kind"] == "started":
                start = item["utc"]
            elif start is not None and item["kind"] in ("ended", "interrupted"):
                yield (profile, start, round(item["elapsed_seconds"], 3), "observed motor",
                       item["kind"], path.name)
                start = None
    if start is not None:
        yield (profile, start, None, "observed motor", "capture ended without a stop", path.name)


def _roster(path):
    with path.open(encoding="utf-8-sig") as stream:
        roster = json.load(stream)
    if not isinstance(roster, dict) or not isinstance(roster.get("people"), list):
        raise ValueError("The roster must contain a people list.")
    people, owners, room_people = set(), {}, {}
    for person in roster["people"]:
        person_id = person.get("id") if isinstance(person, dict) else None
        if not isinstance(person_id, str) or not person_id.strip():
            raise ValueError("Each roster person needs a nonempty string id.")
        if person_id in people:
            raise ValueError(f"Duplicate roster person id {person_id!r}.")
        people.add(person_id)
        if not isinstance(person.get("handles"), list):
            raise ValueError(f"Roster person {person_id!r} needs a handles list (it can be empty).")
        for handle in person["handles"]:
            alias = handle.get("id") if isinstance(handle, dict) else None
            if not isinstance(alias, str) or not alias.strip():
                raise ValueError(f"Each handle for roster person {person_id!r} needs a nonempty string id.")
            if alias in owners:
                raise ValueError(f"Duplicate roster handle id {alias!r}. List each capture folder under one person.")
            owners[alias] = person_id
        room_profiles = person.get("android_room", [])
        if not isinstance(room_profiles, list):
            raise ValueError(f"Roster person {person_id!r} needs an android_room list.")
        for entry in room_profiles:
            export = entry.get("file") if isinstance(entry, dict) else None
            profile_id = entry.get("profile_id") if isinstance(entry, dict) else None
            if not isinstance(export, str) or not export.strip() or type(profile_id) is not int:
                raise ValueError("Each android_room mapping requires a file path and integer profile_id.")
            key = ((path.parent / export).resolve(), profile_id)
            if key in room_people:
                raise ValueError(f"Duplicate Android Room profile {profile_id} for {export!r}.")
            room_people[key] = person_id
    return owners, room_people, people


def roster_handles(path):
    return _roster(path)[0]


def _coverage(record):
    if record["processed_data"] is None:
        return "absent", None, None
    try:
        measured = sum(surface.effective_ms is not None for surface in surface_times(record))
    except ValueError:
        return "unsupported", None, None
    try:
        percent = default_checkup(record)["coverage_percent"]
    except ValueError:
        percent = None
    return "decoded", measured, percent


def _room_rows(path, people, with_person):
    resolved = path.resolve()
    with path.open(encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                record = json.loads(line)
                row_id, timestamp, duration = (record[field] for field in ("id", "timestamp", "duration"))
                profile_id = record.get("profile_id", record.get("profileid"))
                if any(type(value) is not int for value in (row_id, profile_id, timestamp, duration)):
                    raise ValueError("Expected integer Room row ID, profile ID, timestamp and duration.")
                if duration < 0:
                    raise ValueError("Expected a nonnegative duration in seconds.")
                start = datetime.fromtimestamp(timestamp, timezone.utc).isoformat()
                flags = tuple(record.get(field) for field in ("is_deleted_locally", "is_fake_brushing"))
                if any(flag is not None and (type(flag) is not int or flag not in (0, 1)) for flag in flags):
                    raise ValueError("Expected Android Room flags of 0, 1 or null.")
                coverage = _coverage(record)
            except (KeyError, TypeError, ValueError, OverflowError, OSError) as error:
                raise ValueError(f"{path}:{line_number}: {error}") from error
            row = (None, start, None, "Android Room", "cached", str(path))
            if with_person:
                row = (*row, people.get((resolved, profile_id)))
            yield (*row, line_number, row_id, profile_id, duration, *flags, *coverage)


def _health_records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if path.suffix.casefold() == ".jsonl":
            for line_number, line in enumerate(stream, 1):
                try:
                    record = json.loads(line)
                except ValueError as error:
                    raise ValueError(f"{path}:{line_number}: {error}") from error
                yield line_number, record
            return
        reader = csv.reader(stream, strict=True)
        try:
            fields = next(reader, ())
            if not HEALTH_INPUT_FIELDS.issubset(fields) or len(fields) != len(set(fields)):
                raise ValueError(f"{path}:1: Expected Apple Health export columns: "
                                 f"{', '.join(sorted(HEALTH_INPUT_FIELDS))}.")
            line_number = reader.line_num + 1
            for values in reader:
                if values:
                    if len(values) != len(fields):
                        raise ValueError(f"{path}:{line_number}: CSV values do not match the header.")
                    yield line_number, dict(zip(fields, values))
                line_number = reader.line_num + 1
        except csv.Error as error:
            raise ValueError(f"{path}:{reader.line_num}: {error}") from error


def _health_rows(profile, path, owners, people, room_padding):
    for line_number, record in _health_records(path):
        try:
            if not isinstance(record, dict) or not HEALTH_INPUT_FIELDS.issubset(record):
                raise ValueError("Expected an Apple Health brushing record with the export fields.")
            start, end = (datetime.fromisoformat(record[key]) for key in ("start", "end"))
            if start.utcoffset() is None or end.utcoffset() is None:
                raise ValueError("Expected a valid timestamp range with explicit time zones.")
            start, end = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
            if end < start:
                raise ValueError("Expected a valid timestamp range with explicit time zones.")
            duration = str(record["duration_seconds"])
            try:
                elapsed = Decimal(duration)
            except InvalidOperation as error:
                raise ValueError("Expected a numeric duration_seconds value.") from error
            delta = end - start
            seconds = Decimal(delta.days * 86400 + delta.seconds) + Decimal(delta.microseconds).scaleb(-6)
            if not elapsed.is_finite() or elapsed != seconds:
                raise ValueError("Expected duration_seconds to match the elapsed timestamp interval.")
            name, version = record["source_name"], record["source_version"]
            if not isinstance(name, str) or not isinstance(version, str):
                raise ValueError("Expected text source_name and source_version.")
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"{path}:{line_number}: {error}") from error
        row = (profile, start.isoformat(), None, "Apple Health", "exported", str(path))
        if owners is not None:
            person = profile if profile in people else owners.get(profile)
            row = (*row, person)
        yield (*row, line_number, *room_padding, end.isoformat(), duration, name, version)


def timeline(root, roster=None, *, android_room=(), apple_health=()):
    if root is not None and not root.is_dir():
        raise ValueError(f"Missing archive directory: {root}")
    rows = []
    seen = set()
    owners, room_people, people = _roster(roster) if roster is not None else (None, {}, set())
    room_inputs = list(android_room)
    health_inputs = list(apple_health)
    if root is None and not room_inputs and not health_inputs:
        raise ValueError("Supply a capture directory or at least one app export.")
    room_paths = {path.resolve() for path in room_inputs}
    if len(room_paths) != len(room_inputs):
        raise ValueError("An Android Room export was supplied more than once.")
    if any(not isinstance(profile, str) or not profile.strip() for profile, _ in health_inputs):
        raise ValueError("Each Apple Health export needs a nonempty profile alias.")
    health_paths = {path.resolve() for _, path in health_inputs}
    if len(health_paths) != len(health_inputs) or health_paths & room_paths:
        raise ValueError("An Apple Health export was supplied more than once.")
    imported_paths = room_paths | health_paths
    capture_paths = sorted(root.glob("*/*")) if root is not None else ()
    for path in capture_paths:
        legacy = path.name.lower().endswith(".legacy.json")
        if not path.is_file() or not (legacy or path.suffix.lower() in {".brush", ".jsonl"}):
            continue
        if imported_paths and path.resolve() in imported_paths:
            continue
        profile = path.parent.name
        if owners is not None and profile not in owners:
            raise ValueError(f"Capture folder {profile!r} has no roster entry. Add this handle id to its person's handles list.")
        try:
            if legacy:
                record = json.loads(path.read_text(encoding="utf-8"))
                if record.pop("pending_count_before") != record.pop("pending_count_after"):
                    raise ValueError("Legacy count changed during acquisition.")
                canonical = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
                content_hash = hashlib.sha256(canonical).digest()
            else:
                content_hash = _hash(path)
            digest = (profile, path.suffix.lower(), content_hash)
            if digest in seen:
                continue
            seen.add(digest)
            if legacy:
                rows.append((profile, record["timestamp_utc"], record["motor_on_ms"] / 1000,
                             "stored legacy", "verified queue head", path.name))
                continue
            if path.suffix.lower() == ".jsonl":
                rows.extend(observed(path, profile))
                continue
            with path.open("rb") as stream:
                record = decode_stored_file(stream.read(10251))
            start = datetime.fromtimestamp(record.timestamp_seconds, timezone.utc).isoformat()
            active = record.active_time_ms
            rows.append((profile, start, active / 1000 if active is not None else None,
                         "stored " + record.family, f"device status {record.header_status}", path.name))
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
    if owners is not None:
        rows = [(*row, owners[row[0]]) for row in rows]
    if room_inputs or health_inputs:
        source_index = len(FIELDS) + int(owners is not None)
        room_padding = (None,) * (len(ROOM_FIELDS) - 1) if room_inputs else ()
        health_padding = (None,) * len(HEALTH_FIELDS) if health_inputs else ()
        rows = [(*row, None, *room_padding, *health_padding) for row in rows]
        for path in room_inputs:
            rows.extend((*row, *health_padding) for row in _room_rows(path, room_people, owners is not None))
        for profile, path in health_inputs:
            rows.extend(_health_rows(profile, path, owners, people, room_padding))
        if any(datetime.fromisoformat(row[1]).utcoffset() is None for row in rows):
            raise ValueError("Combined timelines require timestamps with an explicit time zone.")
        rows.sort(key=lambda row: (datetime.fromisoformat(row[1]), row[3], row[5], row[source_index] or 0))
    else:
        rows.sort(key=lambda row: (row[0], datetime.fromisoformat(row[1]), row[3]))
    return rows


def _hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", help="directory containing one subfolder per local alias")
    parser.add_argument("--roster", type=Path, help="JSON mapping handle aliases to people; adds a person CSV column")
    parser.add_argument("--android-room", type=Path, action="append", default=[],
                        help="JSON Lines export from hum_local.android_room (repeat to add more)")
    parser.add_argument("--apple-health", nargs=2, metavar=("PROFILE", "FILE"), action="append", default=[],
                        help="profile alias and CSV or JSONL from tools/apple_health_brushings.py (repeat to add more)")
    args = parser.parse_args(argv)
    try:
        health_inputs = [(profile, Path(path)) for profile, path in args.apple_health]
        rows = timeline(args.root, args.roster, android_room=args.android_room, apple_health=health_inputs)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Could not build history: {exc}\n")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    base_fields = (*FIELDS, "person") if args.roster is not None else FIELDS
    app_fields = ROOM_FIELDS if args.android_room else ("source_line",) if args.apple_health else ()
    if args.apple_health:
        app_fields = (*app_fields, *HEALTH_FIELDS)
    writer.writerow((*base_fields, *app_fields))
    writer.writerows(rows)


if __name__ == "__main__":
    main()
