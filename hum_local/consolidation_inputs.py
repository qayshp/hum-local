"""Validate one immutable source before adding it to a local collection."""

from base64 import b64decode, b64encode
import json
import re
from unicodedata import category

from . import ios_history_report as recovered
from . import iphone_coach_history as coach
from .legacy_history import ZONES
from .shared_manifest import _check_value
from .stored_file import UnsupportedStoredFile, decode_stored_file
from .timeline import validate_ios_activity_code


_INT64_MAX = 2**63 - 1


def frame_omission(raw: bytes) -> str | None:
    """Explain an opaque original. A broken length, CRC or known layout still raises."""
    try:
        frame = decode_stored_file(raw)
    except UnsupportedStoredFile as error:
        return str(error)
    if frame.header_status:
        return f"Unsuccessful recording, header status {frame.header_status}"
    return None


def _fields(row, required, optional=""):
    keys = set(required.split())
    if not isinstance(row, dict) or not keys <= row.keys() <= keys.union(optional.split()):
        raise ValueError(f"Missing or unexpected fields. Required fields: {required}.")


def _score(report):
    # The desktop reader already checked the digest, engine, motor time, device
    # time, surface passes and recomputed percentage. Both mobile readers also
    # require times to fit signed 64-bit integers after conversion from ticks.
    _fields(report, "engine brush_model frame_sha256 timestamp_seconds motor_on_ms "
                    "duration_ms coverage_percent processed_data")
    _check_value(report)
    if report["duration_ms"] > _INT64_MAX:
        raise ValueError("Model duration exceeds the mobile range.")
    for zone in ZONES:
        surface = report["processed_data"][zone]
        passes = surface["passes"]
        if (surface["expected_time"] * 100 > _INT64_MAX
                or sum(p["effective_time"] for p in passes) * 100 > _INT64_MAX
                or any(not -2**63 <= p["pass_datetime"] <= _INT64_MAX for p in passes)):
            raise ValueError("Score surface time exceeds the mobile range.")


def _coach(document):
    # Match PortableBackupScorer's v1 fields. The existing desktop reader also
    # validates optional/null values and resolves IDs without changing the input.
    snapshot = coach.validate_history(document)
    _fields(document, "format version people brush_assignments observations recordings warnings")
    for person in document["people"]:
        _fields(person, "id name")
    for assignment in document["brush_assignments"]:
        _fields(assignment, "brush_id person_id")
    for observation in document["observations"]:
        _fields(observation, "id brush_id brush_name observed_start_unix_s motor_seconds", "person_id")
    for row, recording in zip(document["recordings"], snapshot.recordings, strict=True):
        _fields(row, "brush_id brush_name saved_at_unix_s pending_count sha256 frame_base64",
                "brush_model_code person_id checkup")
        if b64encode(recording.frame).decode("ascii") != row["frame_base64"]:
            raise ValueError("Expected canonical Base64 for the original frame.")
        if recording.checkup is not None:
            _fields(row["checkup"], "report")
            encoded = row["checkup"]["report"]
            if b64encode(b64decode(encoded)).decode("ascii") != encoded:
                raise ValueError("Expected canonical Base64 for the score report.")
            _score(recording.checkup)
        frame_omission(recording.frame)


def _profile(profile):
    _fields(profile, "type value")
    kind = profile["type"]
    value = coach._text(profile["value"], "profile.value")
    if kind == "integer":
        if not re.fullmatch("-?[0-9]+", value):
            raise ValueError("Invalid integer profile ID.")
    elif kind == "objectId":
        if not re.fullmatch("[a-fA-F0-9]{24}", value):
            raise ValueError("Invalid BSON ObjectId.")
    elif kind == "uuid":
        coach._uuid(value, "profile.value")
    elif kind != "string":
        raise ValueError("Unknown profile ID type.")


def _milliseconds(row, field):
    value = row.get(field)
    if value is not None and coach._number(value, field) < 0:
        raise ValueError(f"{field} must be nonnegative.")


def _surfaces(row):
    status, surfaces = row["coverage_status"], row["surfaces"]
    if (status not in ("decoded", "unsupported", "absent") or not isinstance(surfaces, list)
            or (status != "decoded" and surfaces)):
        raise ValueError("Invalid recovered coverage status or surface list.")
    seen = set()
    for surface in surfaces:
        _fields(surface, "zone", "effective_ms expected_ms pass_count")
        zone = surface["zone"]
        if zone not in ZONES or zone in seen:
            raise ValueError("Unknown or duplicate recovered surface.")
        seen.add(zone)
        _milliseconds(surface, "effective_ms")
        _milliseconds(surface, "expected_ms")
        count = surface.get("pass_count")
        if count is not None and (type(count) is not int or not 0 <= count <= _INT64_MAX):
            raise ValueError("Invalid recovered pass count.")


def _recovered(document):
    # source_sha256 describes the original Realm JSON Lines export. A report
    # alone lets us check its syntax, not re-hash the unavailable source.
    _fields(document, "format version source_file source_sha256 records")
    if (document["format"] != recovered.REPORT_FORMAT
            or type(document["version"]) is not int or document["version"] != 1):
        raise ValueError("Expected a version 1 recovered Colgate history report.")
    name = coach._text(document["source_file"], "source_file")
    if name in (".", "..") or any(c in "/\\" or category(c) in ("Cc", "Cf") for c in name):
        raise ValueError("Invalid recovered source filename.")
    if not re.fullmatch("[0-9a-f]{64}", coach._text(document["source_sha256"], "source_sha256")):
        raise ValueError("Invalid recovered source SHA-256.")
    records = document["records"]
    if not isinstance(records, list) or not 1 <= len(records) <= recovered.MAX_RECORDS:
        raise ValueError("Expected 1 to 25,000 recovered records.")
    identifiers = {"realm_row": set(), "source_line": set()}
    for row in records:
        _fields(row, "realm_row source_line coverage_status surfaces",
                "person profile duration_ms activity_code " + " ".join(recovered.SCALAR_FIELDS))
        for field, seen in identifiers.items():
            key = row[field]
            if type(key) is not int or not 1 <= key <= recovered.MAX_REALM_ROW or key in seen:
                raise ValueError(f"Invalid or duplicate recovered {field}.")
            seen.add(key)
        if row.get("profile") is not None:
            _profile(row["profile"])
        if row.get("person") is not None:
            coach._text(row["person"], "person")
        if "activity_code" in row:
            validate_ios_activity_code(row["activity_code"])
        for field in recovered.SCALAR_FIELDS:
            if row.get(field) is not None:
                if not isinstance(row[field], str):
                    raise ValueError(f"Expected recovered {field} as text.")
                row[field].encode("utf-8")
        _milliseconds(row, "duration_ms")
        _surfaces(row)


def parse_input(raw: bytes, kind: str) -> dict:
    """Return the unmodified JSON document, or {} for a verified standalone frame."""
    if type(raw) is not bytes:
        raise ValueError("Expected immutable input bytes.")
    if kind == "frame":
        frame_omission(raw)
        return {}
    if kind not in ("coach", "recovered"):
        raise ValueError("Expected a coach backup, recovered report or original frame.")
    limit = coach.MAX_EXPORT_BYTES if kind == "coach" else recovered.MAX_REPORT_BYTES
    if len(raw) > limit:
        raise ValueError(f"The {kind} input exceeds its {limit // 1024**2} MiB limit.")
    try:
        document = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=coach._unique_keys,
                              parse_constant=coach._reject_constant)
        if kind == "coach":
            _coach(document)
        else:
            _recovered(document)
    except RecursionError as error:
        raise ValueError("Input nesting too deep.") from error
    return document
