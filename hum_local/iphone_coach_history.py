"""Read the local Hum Coach iPhone export with verified recordings and check-ups."""

from base64 import b64decode
from binascii import crc32
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import re
from uuid import UUID

from .surfaces import MAX_SCORE_REPORT_BYTES, validate_model_score
from .history_probe import save_frame


FORMAT = "hum-local-iphone-history"
MAX_EXPORT_BYTES = 128 * 1024**2
MAX_FRAME_BYTES = 6 + 10240 + 4
CHECKUP_ENGINE = "Colgate Connect Android 2.27.0 ARM64"
HE1_MODEL_CODE = 6


@dataclass(frozen=True, slots=True)
class CoachObservation:
    id: str
    brush_id: str
    brush_name: str
    observed_start_unix_s: float
    motor_seconds: float
    person_id: str | None


@dataclass(frozen=True, slots=True)
class CoachRecording:
    brush_id: str
    brush_name: str
    saved_at_unix_s: float
    pending_count: int
    sha256: str
    frame: bytes
    person_id: str | None
    checkup: dict | None = None
    brush_model_code: int | None = None

    @property
    def receipt_id(self) -> str:
        return f"{self.brush_id}-{self.sha256}"


@dataclass(frozen=True, slots=True)
class HistorySnapshot:
    source_path: Path | None
    people: dict[str, str]
    brush_assignments: dict[str, str]
    observations: tuple[CoachObservation, ...]
    recordings: tuple[CoachRecording, ...]
    warnings: tuple[str, ...]


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("Invalid non-finite JSON number.")


def _array(document, key):
    value = document.get(key)
    if not isinstance(value, list):
        raise ValueError(f"Expected an array for {key}.")
    return value


def _rows(document, key):
    for index, row in enumerate(_array(document, key), 1):
        location = f"{key} entry {index}"
        if not isinstance(row, dict):
            raise ValueError(f"{location} must be an object.")
        yield location, row


def _uuid(value, field):
    try:
        canonical = str(UUID(value)) if isinstance(value, str) else None
    except ValueError:
        canonical = None
    if canonical is None or canonical != value.lower():
        raise ValueError(f"{field} must be a hyphenated UUID.")
    return canonical


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be nonblank text.")
    # JSON can escape isolated UTF-16 surrogates, which native Swift strings cannot contain.
    try:
        value.encode("utf-8")
    except UnicodeError as error:
        raise ValueError(f"{field} contains invalid Unicode.") from error
    return value


def _number(value, field):
    if type(value) not in (int, float):
        raise ValueError(f"{field} must be a finite number.")
    try:
        result = float(value)
    except OverflowError:
        result = float("inf")
    if not isfinite(result):
        raise ValueError(f"{field} must be a finite number.")
    return result


def _unix_time(value, field):
    seconds = _number(value, field)
    # Match the native exporter: Gregorian year 1 through the last instant of year 9999.
    if not -62_135_596_800 <= seconds < 253_402_300_800:
        raise ValueError(f"{field} is outside the supported UTC date range.")
    return seconds


def _person_id(row, people, where, *, required=False):
    value = row.get("person_id")
    if value is None and not required:
        return None
    person = _uuid(value, f"{where}.person_id")
    if person not in people:
        raise ValueError(f"{where}.person_id does not refer to an exported person.")
    return person


def _original(row, where):
    digest = row.get("sha256")
    encoded = row.get("frame_base64")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
        raise ValueError(f"{where}.sha256 must contain 64 hexadecimal digits.")
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_FRAME_BYTES + 2) // 3):
        raise ValueError(f"{where}.frame_base64 is missing or too large.")
    try:
        frame = b64decode(encoded, validate=True)
    except ValueError as error:
        raise ValueError(f"{where}.frame_base64 contains invalid Base64.") from error
    if not 10 <= len(frame) <= MAX_FRAME_BYTES or int.from_bytes(frame[2:6], "little") != len(frame) - 10:
        raise ValueError(f"{where} has an invalid stored frame length.")
    if crc32(frame[:-4]) != int.from_bytes(frame[-4:], "little"):
        raise ValueError(f"{where} failed the stored frame CRC32 check.")
    digest = digest.lower()
    if sha256(frame).hexdigest() != digest:
        raise ValueError(f"{where} failed the SHA-256 check.")
    return digest, frame


def _checkup(row, where, frame, digest, brush_model_code):
    checkup = row.get("checkup")
    if checkup is None:
        return None
    if brush_model_code is not None and brush_model_code != HE1_MODEL_CODE:
        raise ValueError(f"{where}.brush_model_code does not match an HE1 check-up.")
    encoded = checkup.get("report") if isinstance(checkup, dict) else None
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_SCORE_REPORT_BYTES + 2) // 3):
        raise ValueError(f"{where}.checkup.report is missing or too large.")
    try:
        data = b64decode(encoded, validate=True)
        if len(data) > MAX_SCORE_REPORT_BYTES:
            raise ValueError("The replay report exceeds the input limit.")
        report = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
        if not isinstance(report, dict) or report.get("engine") != CHECKUP_ENGINE:
            raise ValueError("Expected a Colgate Connect Android 2.27.0 ARM64 report.")
        validate_model_score(report, frame, digest)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{where}.checkup.report: {error}") from error
    return report


def validate_history(document: dict, *, source_path: Path | None = None) -> HistorySnapshot:
    """Check a decoded v1 backup, including every reference, frame and score."""
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise ValueError("Expected a Hum Coach iPhone history export.")
    if type(document.get("version")) is not int or document["version"] != 1:
        raise ValueError("Expected iPhone history export version 1.")

    people, assignments = {}, {}
    for where, row in _rows(document, "people"):
        person = _uuid(row.get("id"), f"{where}.id")
        if person in people:
            raise ValueError(f"{where} duplicates a person ID.")
        people[person] = _text(row.get("name"), f"{where}.name")
    for where, row in _rows(document, "brush_assignments"):
        brush = _uuid(row.get("brush_id"), f"{where}.brush_id")
        if brush in assignments:
            raise ValueError(f"{where} duplicates a brush assignment.")
        assignments[brush] = _person_id(row, people, where, required=True)

    observations = {}
    for where, row in _rows(document, "observations"):
        identity = _uuid(row.get("id"), f"{where}.id")
        if identity in observations:
            raise ValueError(f"{where} duplicates an observation ID.")
        duration = _number(row.get("motor_seconds"), f"{where}.motor_seconds")
        if duration < 0:
            raise ValueError(f"{where}.motor_seconds must be nonnegative.")
        observations[identity] = CoachObservation(
            identity, _uuid(row.get("brush_id"), f"{where}.brush_id"),
            _text(row.get("brush_name"), f"{where}.brush_name"),
            _unix_time(row.get("observed_start_unix_s"), f"{where}.observed_start_unix_s"),
            duration, _person_id(row, people, where))

    recordings = {}
    for where, row in _rows(document, "recordings"):
        count = row.get("pending_count")
        if type(count) is not int or not 1 <= count <= 32767:
            raise ValueError(f"{where}.pending_count must be an integer from 1 to 32767.")
        brush_model_code = row.get("brush_model_code")
        if brush_model_code is not None and (type(brush_model_code) is not int or not 0 <= brush_model_code <= 255):
            raise ValueError(f"{where}.brush_model_code must be an integer from 0 to 255.")
        digest, frame = _original(row, where)
        recording = CoachRecording(
            _uuid(row.get("brush_id"), f"{where}.brush_id"),
            _text(row.get("brush_name"), f"{where}.brush_name"),
            _unix_time(row.get("saved_at_unix_s"), f"{where}.saved_at_unix_s"),
            count, digest, frame, _person_id(row, people, where),
            _checkup(row, where, frame, digest, brush_model_code), brush_model_code)
        if recording.receipt_id in recordings:
            raise ValueError(f"{where} duplicates a saved recording for this brush.")
        recordings[recording.receipt_id] = recording

    warnings = tuple(_text(value, "warning") for value in _array(document, "warnings"))
    return HistorySnapshot(source_path, people, assignments, tuple(observations.values()),
                           tuple(recordings.values()), warnings)


def read_history(path: Path) -> HistorySnapshot:
    """Validate a version-1 document and every recording before returning its contents."""
    path = Path(path)
    try:
        if not path.is_file():
            raise ValueError("Select an existing, regular iPhone history export file.")
        with path.open("rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            if size > MAX_EXPORT_BYTES:
                raise ValueError("The iPhone history export exceeds the 128 MiB input limit.")
            data = stream.read(size + 1)
        if len(data) != size:
            raise ValueError("The iPhone history export changed while it was being read.")
        document = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
        return validate_history(document, source_path=path.resolve())
    except (ValueError, OSError, RecursionError) as error:
        raise ValueError(f"{path}: {error}") from error


def export_record(path: Path, receipt_id: str, output: Path) -> dict:
    """Save one original frame from a fully validated export to a new file."""
    snapshot = read_history(path)
    canonical = receipt_id.lower() if isinstance(receipt_id, str) else None
    for recording in snapshot.recordings:
        if recording.receipt_id == canonical:
            return save_frame(Path(output), recording.frame, retryable=True)
    raise ValueError(f"{path}: No saved iPhone recording with that receipt ID.")
