"""Combine local brush captures and app exports as a family timeline CSV."""

import argparse
from collections import Counter
from contextlib import closing, nullcontext
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from math import isfinite
from pathlib import Path
import re
import sqlite3
import sys

from .android_room import read_brushings
from .apple_health import read_health_export
from .checkups import read_checkups
from .history_archive import ARCHIVE_SCORE_SOURCE, archived_frames, archived_scored_frames
from .iphone_coach_history import read_history as read_coach_history
from .stored_file import UnsupportedStoredFile, decode_stored_file, summarize_activity
from .surfaces import default_checkup, surface_times
from .watch_history import WATCH_SOURCE, read_brushings as read_watch_brushings


FIELDS = ("profile", "start_utc", "active_seconds", "source", "status", "file")
UNRECOGNIZED_STORED = "stored file (unrecognized)"
ROOM_ORPHAN_SOURCE = "Android Room orphan brushing"
ROOM_FIELDS = ("source_line", "room_row_id", "room_profile_id", "app_duration_seconds",
               "room_locally_deleted", "room_fake_brushing", "coverage_status",
               "surfaces_with_times", "default_checkup_percent")
HEALTH_FIELDS = ("apple_health_end_utc", "apple_health_elapsed_seconds",
                 "apple_health_source_name", "apple_health_source_version", "apple_health_record",
                 "apple_health_metadata_count")
HEALTH_INPUT_FIELDS = {"start", "end", "duration_seconds", "source_name", "source_version"}
IOS_DATES = ("ios_created_by_user_at", "ios_assigned_date", "ios_end_date")
IOS_FIELDS = ("ios_realm_row", "ios_profile_object_id", *IOS_DATES, "ios_reported_timestamp",
              "ios_duration_ms", "ios_reported_duration", "ios_coverage_status",
              "ios_surfaces_with_times", "ios_reported_checkup_average", "ios_profile_object_id_type",
              "ios_activity_code")
WATCH_DATES = ("watch_created_by_user_at", "watch_date", "watch_assigned_date", "watch_end_date")
WATCH_VALUES = ("row_id", "model_version", "date", "created_by_user_at", "end_date", "assigned_date",
                "profile_local_id", "profile_remote_id", "account_remote_id", "healthkit_uuid",
                "reported_duration", "reported_goal_duration", "reported_timezone_offset", "saved_payload_bytes")
WATCH_FIELDS = (*(f"watch_{field}" for field in WATCH_VALUES), "watch_elapsed_seconds")
CHECKUP_FIELDS = ("checkup_row", "checkup_person", "checkup_recorded_at", "checkup_duration_seconds",
                  "checkup_coverage_percent", "checkup_image", "checkup_image_count")
COACH_OBSERVED = "iPhone coach observation"
COACH_RECORDING = "iPhone coach recording"
COACH_FIELDS = ("coach_record_id", "coach_person_id", "coach_brush_name", "coach_saved_at",
                "coach_pending_count", "coach_frame_suffix", "coach_brush_model_code")
STORED_ACTIVITY_FIELDS = ("stored_span_seconds", "stored_inactive_seconds", "stored_internal_pause_count",
                          "stored_internal_pause_seconds", "stored_active_bout_count",
                          "stored_longest_active_bout_seconds")
ARCHIVE_SCORE_FIELDS = ("archive_default_checkup_percent", "archive_score_source", "archive_model_duration_ms")
UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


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
    people, owners, room_people, ios_people, watch_people = set(), {}, {}, {}, {}
    archive_people = {}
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
        archives = person.get("archives", [])
        if not isinstance(archives, list):
            raise ValueError("Expected an archives list.")
        for entry in archives:
            if not isinstance(entry, dict) or not all(
                isinstance(entry.get(key), str) and entry[key].strip() for key in ("file", "handle_id")
            ):
                raise ValueError("Each archive mapping requires a file and handle_id.")
            archive = (path.parent / entry["file"]).resolve()
            if archive in archive_people:
                raise ValueError(f"Duplicate archive mapping for {archive.name!r}.")
            archive_people[archive] = (entry["handle_id"], person_id)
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
        ios_profiles = person.get("ios_realm", [])
        if not isinstance(ios_profiles, list):
            raise ValueError(f"Roster person {person_id!r} needs an ios_realm list.")
        for entry in ios_profiles:
            export = entry.get("file") if isinstance(entry, dict) else None
            profile_id = entry.get("profile_object_id") if isinstance(entry, dict) else None
            kind = entry.get("profile_object_id_type") if isinstance(entry, dict) else None
            profile_key = _ios_profile_key(profile_id, kind)
            if not isinstance(export, str) or not export.strip() or profile_key is None:
                raise ValueError("Each ios_realm mapping requires a file path and a text or integer profile_object_id.")
            key = ((path.parent / export).resolve(), *profile_key)
            if key in ios_people:
                raise ValueError(f"Duplicate iOS Realm profile {profile_id!r} for {export!r}.")
            ios_people[key] = person_id
        watch_profiles = person.get("watch_coredata", [])
        if not isinstance(watch_profiles, list):
            raise ValueError(f"Roster person {person_id!r} needs a watch_coredata list.")
        for entry in watch_profiles:
            store = entry.get("file") if isinstance(entry, dict) else None
            remote_id = entry.get("profile_remote_id") if isinstance(entry, dict) else None
            if not isinstance(store, str) or not store.strip() or type(remote_id) is not int:
                raise ValueError("Each watch_coredata mapping requires a file path and integer profile_remote_id.")
            key = ((path.parent / store).resolve(), remote_id)
            if key in watch_people:
                raise ValueError(f"Duplicate Apple Watch remote profile {remote_id} for {store!r}.")
            watch_people[key] = person_id
    return owners, room_people, ios_people, watch_people, people, archive_people


def roster_handles(path):
    return _roster(path)[0]


def _coverage(record):
    if record["processed_data"] is None:
        return ("absent", None, None), None
    try:
        times = surface_times(record)
    except ValueError:
        return ("unsupported", None, None), None
    try:
        percent = default_checkup(record)["coverage_percent"]
    except ValueError:
        percent = None
    measured = sum(surface.effective_ms is not None for surface in times)
    return ("decoded", measured, percent), times


def _room_records(path):
    with path.open("rb") as stream:
        is_database = stream.read(16) == b"SQLite format 3\x00"
    if is_database:
        try:
            with closing(read_brushings(path)) as records:
                for record in records:
                    yield None, record
        except (sqlite3.Error, ValueError, OSError) as error:
            raise ValueError(f"{path}: {error}") from error
        return
    with path.open(encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                yield line_number, json.loads(line)
            except ValueError as error:
                raise ValueError(f"{path}:{line_number}: {error}") from error


def _room_rows(path, people, with_person):
    resolved = path.resolve()
    for line_number, record in _room_records(path):
        try:
            if not isinstance(record, dict):
                raise ValueError("Expected an Android Room record object.")
            table = record.get("room_table", "brushing")
            if table not in ("brushing", "orphan_brushing"):
                raise ValueError("Expected Android Room brushing or orphan_brushing table.")
            orphan = table == "orphan_brushing"
            row_id, timestamp, duration = (record[field] for field in ("id", "timestamp", "duration"))
            profile_id = (record.get("assigned_profile_id") if orphan
                          else record.get("profile_id", record.get("profileid")))
            if any(type(value) is not int for value in (row_id, timestamp, duration)):
                raise ValueError("Expected integer Room row ID, timestamp and duration.")
            if type(profile_id) is not int and not (orphan and profile_id is None):
                raise ValueError("Expected an integer Room profile ID, or null for an unassigned orphan brushing.")
            if duration < 0:
                raise ValueError("Expected a nonnegative duration in seconds.")
            start = datetime.fromtimestamp(timestamp, timezone.utc).isoformat()
            flags = (record.get("is_deleted_locally"), None if orphan else record.get("is_fake_brushing"))
            if any(flag is not None and (type(flag) is not int or flag not in (0, 1)) for flag in flags):
                raise ValueError("Expected Android Room flags of 0, 1 or null.")
            coverage, times = _coverage(record)
        except (KeyError, TypeError, ValueError, OverflowError, OSError) as error:
            row_identity = record.get("id", "unknown") if isinstance(record, dict) else "unknown"
            location = line_number if line_number is not None else f"Room row {row_identity}"
            raise ValueError(f"{path}:{location}: {error}") from error
        source = ROOM_ORPHAN_SOURCE if orphan else "Android Room"
        row = (None, start, None, source, "cached", str(path))
        if with_person:
            row = (*row, people.get((resolved, profile_id)))
        yield (*row, line_number, row_id, profile_id, duration, *flags, *coverage), times


def _health_records(path):
    suffix = path.suffix.casefold()
    if suffix in {".xml", ".zip"}:
        for ordinal, record in read_health_export(path):
            yield None, ordinal, record
        return
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if suffix == ".jsonl":
            for line_number, line in enumerate(stream, 1):
                try:
                    record = json.loads(line)
                except ValueError as error:
                    raise ValueError(f"{path}:{line_number}: {error}") from error
                yield line_number, None, record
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
                    yield line_number, None, dict(zip(fields, values))
                line_number = reader.line_num + 1
        except csv.Error as error:
            raise ValueError(f"{path}:{reader.line_num}: {error}") from error


def _health_rows(profile, path, owners, people):
    for line_number, ordinal, record in _health_records(path):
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
            location = line_number if ordinal is None else f"toothbrushing record {ordinal}"
            raise ValueError(f"{path}:{location}: {error}") from error
        row = (profile, start.isoformat(), None, "Apple Health", "exported", str(path))
        if owners is not None:
            person = profile if profile in people else owners.get(profile)
            row = (*row, person)
        metadata = record.get("metadata_entries")
        metadata_count = len(metadata) if isinstance(metadata, list) else None
        yield (*row, line_number, end.isoformat(), duration, name, version, ordinal, metadata_count)


def _ios_profile_key(value, kind):
    if kind is not None:
        if kind not in ("objectId", "uuid") or not isinstance(value, str) or not value.strip():
            raise ValueError("Expected a text profile ID for profile_object_id_type objectId or uuid.")
        return kind, value
    if type(value) is int or (isinstance(value, str) and value.strip()):
        return None, value
    return None


def _ios_scalar(value):
    if isinstance(value, str) or type(value) is int or (type(value) is float and isfinite(value)):
        return value
    return None


def validate_ios_activity_code(value):
    """Keep unknown codes verbatim, without normalizing them to known activities."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+._-]{0,39}", value):
        raise ValueError("Expected a valid iOS activity code of up to 40 characters.")


def _ios_coverage(record):
    if all(record["fields"].get(field) is None for field in ("kmlJson", "jsonData")):
        return ("absent", None), None
    try:
        times = surface_times(record)
    except ValueError:
        return ("unsupported", None), None
    return ("decoded", sum(surface.effective_ms is not None for surface in times)), times


def _ios_rows(path, people, with_person, *, stream=None):
    resolved = path.resolve()
    with (path.open(encoding="utf-8-sig") if stream is None else nullcontext(stream)) as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                record = json.loads(line)
                if (not isinstance(record, dict) or record.get("source") != "iOS Realm" or
                        record.get("table") != "KLBrushing" or not isinstance(record.get("fields"), dict)):
                    raise ValueError("Expected an iOS Realm KLBrushing export row.")
                ordinal = record.get("row")
                if type(ordinal) is not int or ordinal < 1:
                    raise ValueError("Expected a positive integer Realm row number.")
                fields = record["fields"]
                kind = record.get("profile_object_id_type")
                profile_key = _ios_profile_key(fields.get("profileObjectId"), kind)
                activity_code = fields.get("game")
                if activity_code is not None:
                    validate_ios_activity_code(activity_code)
            except ValueError as error:
                raise ValueError(f"{path}:{line_number}: {error}") from error

            profile = profile_key[1] if profile_key is not None else None
            dates = tuple(_ios_scalar(fields.get(field)) for field in ("createdByUserAt", "assignedDate", "endDate"))
            timestamp = _ios_scalar(fields.get("timestamp"))
            duration_ms = _ios_scalar(fields.get("durationMs"))
            if type(duration_ms) not in (int, float) or duration_ms < 0:
                duration_ms = None
            reported_duration = _ios_scalar(fields.get("duration"))
            coverage, times = _ios_coverage(record)
            average = _ios_scalar(fields.get("checkupAverage"))
            row = (None, None, None, "iOS Realm", "cached", str(path))
            if with_person:
                row = (*row, people.get((resolved, *profile_key)) if profile_key is not None else None)
            yield (*row, line_number, ordinal, profile, *dates, timestamp, duration_ms, reported_duration,
                   *coverage, average, kind, activity_code), times


def _checkup_rows(path, with_person):
    for entry in read_checkups(path):
        person = entry["person"]
        row = (None, None, None, "Colgate check-up", "transcribed", str(path))
        if with_person:
            row = (*row, person)
        yield (*row, entry["id"], person, entry["recorded_at"], entry["duration_seconds"],
               entry["coverage_percent"], entry["screenshot_name"], entry["screenshot_count"])


def _watch_rows(path, people, with_person):
    resolved = path.resolve()
    try:
        with closing(read_watch_brushings(path)) as records:
            for record in records:
                row = (None, None, None, WATCH_SOURCE, "cached", str(path))
                if with_person:
                    row = (*row, people.get((resolved, record["profile_remote_id"])))
                created, ended = record["created_by_user_at"], record["end_date"]
                elapsed = None
                if created is not None and ended is not None:
                    seconds = (datetime.fromisoformat(ended) - datetime.fromisoformat(created)).total_seconds()
                    if seconds >= 0:
                        elapsed = seconds
                yield (*row, *(record[field] for field in WATCH_VALUES), elapsed)
    except sqlite3.Error as error:
        raise ValueError(f"{path}: {error}") from error


def _app_columns(room, health, ios, checkups, watch, coach):
    if not (room or health or ios or checkups or watch or coach):
        return ()
    return (*(ROOM_FIELDS if room else ("source_line",)),
            *(HEALTH_FIELDS if health else ()), *(IOS_FIELDS if ios else ()),
            *(CHECKUP_FIELDS if checkups else ()), *(WATCH_FIELDS if watch else ()),
            *(COACH_FIELDS if coach else ()))


def report_columns(*, roster=False, android_room=False, apple_health=False, ios_realm=False, checkups=False,
                   watch_coredata=False, iphone_coach=False, include_surfaces=False, include_activity=False,
                   include_archive_scores=False):
    """Return the exported column order for the sources present in a report."""
    return (*FIELDS, *(("person",) if roster or iphone_coach else ()),
            *_app_columns(android_room, apple_health, ios_realm, checkups, watch_coredata, iphone_coach),
            *(STORED_ACTIVITY_FIELDS if include_activity else ()),
            *(ARCHIVE_SCORE_FIELDS if include_archive_scores else ()),
            *(("surface_times",) if include_surfaces else ()))


def _chronological_date(row, saved_date_indexes):
    if row[1] is not None:
        date = datetime.fromisoformat(row[1])
        if date.utcoffset() is None:
            raise ValueError("Combined timelines require timestamps with an explicit time zone.")
        return date
    for index in saved_date_indexes:
        value = row[index]
        if isinstance(value, str):
            try:
                date = datetime.fromisoformat(value)
            except ValueError:
                continue
            if date.utcoffset() is not None:
                return date
    return datetime.max.replace(tzinfo=timezone.utc)


def _stored_row(profile, frame, file, include_activity):
    try:
        record = decode_stored_file(frame)
    except UnsupportedStoredFile as error:
        return (profile, None, None, UNRECOGNIZED_STORED, str(error), file), None
    start = datetime.fromtimestamp(record.timestamp_seconds, timezone.utc).isoformat()
    active_seconds = record.active_time_ms / 1000 if record.active_time_ms is not None else None
    row = (profile, start, active_seconds, "stored " + record.family,
           f"device status {record.header_status}", file)
    summary = summarize_activity(record) if include_activity else None
    if summary is None:
        return row, None
    return row, (record.sample_span_ms / 1000, summary.inactive_time_ms / 1000,
                 summary.internal_pause_count, summary.internal_pause_time_ms / 1000,
                 summary.active_bout_count, summary.longest_active_bout_ms / 1000)


def _model_score_details(score, include_surfaces):
    if score is None:
        return None, None
    times = surface_times({"processed_data": score["processed_data"]}) if include_surfaces else None
    return times, (score["coverage_percent"], ARCHIVE_SCORE_SOURCE, score["duration_ms"])


def _coach_rows(path, snapshot, include_activity, include_surfaces, include_archive_scores):
    names = Counter(name.casefold() for name in snapshot.people.values())
    prefixes = Counter((name.casefold(), key[:8]) for key, name in snapshot.people.items())
    people = {}
    for key, name in snapshot.people.items():
        short = key[:8] if prefixes[name.casefold(), key[:8]] == 1 else key
        people[key] = f"{name} ({short})" if names[name.casefold()] > 1 else name
    file = str(path)
    for record in snapshot.observations:
        start = (UNIX_EPOCH + timedelta(seconds=record.observed_start_unix_s)).isoformat()
        row = (record.brush_id, start, record.motor_seconds, COACH_OBSERVED, "ended", file,
               people.get(record.person_id), record.id, record.person_id, record.brush_name, None, None, None, None)
        yield row, None, None, None
    for record in snapshot.recordings:
        try:
            stored, activity = _stored_row(record.brush_id, record.frame, file, include_activity)
            _, start, active, source, status, _ = stored
        except ValueError as error:
            start, active, source, status = None, None, UNRECOGNIZED_STORED, str(error)
            activity = None
        suffix = ".bin" if source == UNRECOGNIZED_STORED else ".brush"
        saved = (UNIX_EPOCH + timedelta(seconds=record.saved_at_unix_s)).isoformat()
        row = (record.brush_id, start, active, COACH_RECORDING, status, file,
               people.get(record.person_id), record.receipt_id, record.person_id, record.brush_name,
               saved, record.pending_count, suffix, record.brush_model_code)
        score = record.checkup if include_surfaces or include_archive_scores else None
        times, score_values = _model_score_details(score, include_surfaces)
        yield row, times, activity, score_values


def timeline(root, roster=None, *, archives=(), android_room=(), apple_health=(), ios_realm=(), checkups=(),
             watch_coredata=(), iphone_coach=None, include_surfaces=False, include_activity=False,
             include_archive_scores=False, on_coach_warning=None):
    """Build a report with optional stored activity, verified archive scores and surface times."""
    if root is not None and not root.is_dir():
        raise ValueError(f"Missing archive directory: {root}")
    rows = []
    seen = set()
    stored_indexes = {}
    owners, room_people, ios_people, watch_people, people, archive_people = (
        _roster(roster) if roster is not None else (None, {}, {}, {}, set(), {})
    )
    archive_inputs = list(archives)
    room_inputs = list(android_room)
    health_inputs = list(apple_health)
    ios_inputs = list(ios_realm)
    checkup_inputs = list(checkups)
    watch_inputs = list(watch_coredata)
    if root is None and not (archive_inputs or room_inputs or health_inputs or ios_inputs
                             or checkup_inputs or watch_inputs or iphone_coach):
        raise ValueError("Supply a capture directory, a Hum archive, a check-up archive, or an app export.")
    room_paths = {path.resolve() for path in room_inputs}
    if len(room_paths) != len(room_inputs):
        raise ValueError("An Android Room input was supplied more than once.")
    if any(profile is not None and (not isinstance(profile, str) or not profile.strip())
           for profile, _ in health_inputs):
        raise ValueError("When supplied, an Apple Health profile alias must be nonempty.")
    health_paths = {path.resolve() for _, path in health_inputs}
    if len(health_paths) != len(health_inputs) or health_paths & room_paths:
        raise ValueError("An Apple Health export was supplied more than once.")
    ios_paths = {path.resolve() for path in ios_inputs}
    if len(ios_paths) != len(ios_inputs) or ios_paths & (room_paths | health_paths):
        raise ValueError("An iOS Realm export was supplied more than once.")
    archive_paths = {path.resolve() for path in archive_inputs}
    imported_paths = room_paths | health_paths | ios_paths
    if len(archive_paths) != len(archive_inputs) or archive_paths & imported_paths:
        raise ValueError("A Hum archive was supplied more than once.")
    imported_paths |= archive_paths
    checkup_paths = {path.resolve() for path in checkup_inputs}
    if len(checkup_paths) != len(checkup_inputs) or checkup_paths & imported_paths:
        raise ValueError("A check-up archive was supplied more than once.")
    imported_paths |= checkup_paths
    watch_paths = {path.resolve() for path in watch_inputs}
    if len(watch_paths) != len(watch_inputs) or watch_paths & imported_paths:
        raise ValueError("An Apple Watch database was supplied more than once.")
    imported_paths |= watch_paths
    coach_rows = ()
    if iphone_coach is not None:
        coach_path = iphone_coach.resolve()
        if coach_path in imported_paths:
            raise ValueError("The iPhone coach backup was supplied more than once.")
        imported_paths.add(coach_path)
        snapshot = read_coach_history(iphone_coach)
        if on_coach_warning is not None:
            for warning in snapshot.warnings:
                on_coach_warning(warning)
        coach_rows = _coach_rows(iphone_coach, snapshot, include_activity, include_surfaces, include_archive_scores)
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
            digest = (profile, path.suffix.lower(), content_hash, (owners or {}).get(profile))
            if digest in seen:
                continue
            seen.add(digest)
            if legacy:
                times = None
                if include_surfaces and "motor_on_primary_zone_ms" in record:
                    try:
                        times = surface_times(record)
                    except ValueError:
                        pass  # Older captures can still provide a start time and duration.
                rows.append(((profile, record["timestamp_utc"], record["motor_on_ms"] / 1000,
                              "stored legacy", "verified queue head", path.name), times, None, None))
                continue
            if path.suffix.lower() == ".jsonl":
                rows.extend((row, None, None, None) for row in observed(path, profile))
                continue
            with path.open("rb") as stream:
                row, activity = _stored_row(profile, stream.read(10251), path.name, include_activity)
                stored_indexes[digest] = len(rows)
                rows.append((row, None, activity, None))
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
    with_person = owners is not None or iphone_coach is not None
    health_owners = (owners or {}) if with_person else None
    if with_person:
        rows = [((*row, (owners or {}).get(row[0])), times, activity, score)
                for row, times, activity, score in rows]
    for path in archive_inputs:
        mapping = archive_people.get(path.resolve())
        frames = (archived_scored_frames(path) if include_archive_scores
                  else ((*entry, None) for entry in archived_frames(path)))
        for profile, receipt_id, content_hash, frame, score in frames:
            if mapping and mapping[0] != profile:
                raise ValueError(f"Archive handle_id does not match {path.name!r}.")
            person = mapping[1] if mapping else None
            # Equal bytes cannot transfer a person's assignment between sources.
            digest = (profile, ".brush", content_hash, person)
            previous = stored_indexes.get(digest)
            if previous is not None and (score is None or rows[previous][3] is not None):
                continue
            file = f"{path} (receipt {receipt_id})"
            try:
                row, activity = _stored_row(profile, frame, file, include_activity)
                times, score_values = _model_score_details(score, include_surfaces)
            except (ValueError, OSError) as exc:
                raise ValueError(f"{file}: {exc}") from exc
            if with_person:
                row = (*row, person)
            entry = (row, times, activity, score_values)
            if previous is None:
                stored_indexes[digest] = len(rows)
                rows.append(entry)
            else:
                rows[previous] = entry
    app_fields = _app_columns(room_inputs, health_inputs, ios_inputs, checkup_inputs, watch_inputs, iphone_coach)
    if app_fields:
        source_index = len(FIELDS) + int(with_person)
        app_padding = (None,) * len(app_fields)
        rows = [((*row, *app_padding), times, activity, score) for row, times, activity, score in rows]
        incoming = (
            (ROOM_FIELDS, ((row, times, None, None) for path in room_inputs
                           for row, times in _room_rows(path, room_people, with_person))),
            (("source_line", *HEALTH_FIELDS), ((row, None, None, None) for profile, path in health_inputs
                                               for row in _health_rows(profile, path, health_owners, people))),
            (("source_line", *IOS_FIELDS), ((row, times, None, None) for path in ios_inputs
                                            for row, times in _ios_rows(path, ios_people, with_person))),
            (CHECKUP_FIELDS, ((row, None, None, None) for path in checkup_inputs
                              for row in _checkup_rows(path, with_person))),
            (WATCH_FIELDS, ((row, None, None, None) for path in watch_inputs
                            for row in _watch_rows(path, watch_people, with_person))),
            (COACH_FIELDS, coach_rows),
        )
        for fields, source_rows in incoming:
            for row, times, activity, score in source_rows:
                app_values = dict(zip(fields, row[source_index:], strict=True))
                report_row = (*row[:source_index], *(app_values.get(field) for field in app_fields))
                rows.append((report_row, times, activity, score))
        saved_dates = (*IOS_DATES, "checkup_recorded_at", *WATCH_DATES, "coach_saved_at")
        saved_date_indexes = tuple(source_index + app_fields.index(field) for field in saved_dates if field in app_fields)
        def report_order(pair):
            row = pair[0]
            return _chronological_date(row, saved_date_indexes), row[3], row[5], row[source_index] or 0

        rows.sort(key=report_order)
    else:
        def capture_order(pair):
            profile, start, _, source, *_ = pair[0]
            return profile, start is None, datetime.fromisoformat(start) if start is not None else datetime.min, source

        rows.sort(key=capture_order)
    report = []
    blank_activity = (None,) * len(STORED_ACTIVITY_FIELDS)
    blank_score = (None,) * len(ARCHIVE_SCORE_FIELDS)
    for row, times, activity, score in rows:
        if include_activity:
            row = (*row, *(activity if activity is not None else blank_activity))
        if include_archive_scores:
            row = (*row, *(score if score is not None else blank_score))
        if include_surfaces:
            row = (*row, times)
        report.append(row)
    return report


def _hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", help="directory containing one subfolder per local alias")
    parser.add_argument("--roster", type=Path, help="JSON mapping handle aliases to people; adds a person CSV column")
    parser.add_argument("--archive", type=Path, action="append", default=[],
                        help="Hum Local brushing archive database (repeat to add more)")
    parser.add_argument("--android-room", type=Path, action="append", default=[],
                        help="saved Android Room database or extracted JSON Lines (repeat to add more)")
    parser.add_argument("--apple-health", nargs=2, metavar=("PROFILE", "FILE"), action="append", default=[],
                        help="profile alias and Apple Health ZIP, XML, or extracted CSV/JSONL (repeat to add more)")
    parser.add_argument("--ios-realm", type=Path, action="append", default=[],
                        help="JSON Lines export from tools/ios-realm/read.mjs (repeat to add more)")
    parser.add_argument("--checkups", type=Path, action="append", default=[],
                        help="check-up screenshot archive (repeat to add more)")
    parser.add_argument("--watch-coredata", type=Path, action="append", default=[],
                        help="saved Apple Watch Core Data SQLite database (repeat to add more)")
    parser.add_argument("--iphone-coach", type=Path, help="history backup JSON from Hum Coach for iPhone")
    parser.add_argument("--stored-activity", action="store_true",
                        help="include sample span, inactivity, pauses and active bouts for stored Classic/Glimmer files")
    parser.add_argument("--archive-scores", action="store_true",
                        help="include verified model score columns, including scores in iPhone backups")
    parser.add_argument("--output", type=Path, help="write UTF-8 CSV to a new file without shell redirection")
    args = parser.parse_args(argv)
    include_archive_scores = bool(args.archive) or args.archive_scores
    try:
        health_inputs = [(profile, Path(path)) for profile, path in args.apple_health]
        rows = timeline(args.root, args.roster, archives=args.archive, android_room=args.android_room,
                        apple_health=health_inputs, ios_realm=args.ios_realm, checkups=args.checkups,
                        watch_coredata=args.watch_coredata, iphone_coach=args.iphone_coach,
                        include_activity=args.stored_activity, include_archive_scores=include_archive_scores,
                        on_coach_warning=lambda warning: print(warning, file=sys.stderr))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Could not build history: {exc}\n")
    try:
        destination = (args.output.open("x", encoding="utf-8", newline="")
                       if args.output else nullcontext(sys.stdout))
        with destination as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(report_columns(roster=args.roster is not None, android_room=args.android_room,
                                           apple_health=args.apple_health, ios_realm=args.ios_realm, checkups=args.checkups,
                                           watch_coredata=args.watch_coredata, iphone_coach=args.iphone_coach,
                                           include_activity=args.stored_activity, include_archive_scores=include_archive_scores))
            writer.writerows(rows)
    except (OSError, UnicodeError) as exc:
        parser.exit(1, f"Could not write history: {exc}\n")


if __name__ == "__main__":
    if sys.stdout is not None and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    main()
