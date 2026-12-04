"""Save and reopen a private list of the files displayed in Brushing history."""

import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile


CHECKUP_ARCHIVE = "check-up archive"
HUM_ARCHIVE = "Hum archive"
HEALTH_EXPORT = "Apple Health export"
ANDROID_ROOM = "Android Room history"
IPHONE_EXPORT = "iPhone export"
IPHONE_COACH = "iPhone coach backup"
WATCH_CORE = "Apple Watch database"
SOURCE_KINDS = {"report", "capture folder", CHECKUP_ARCHIVE, HUM_ARCHIVE, HEALTH_EXPORT, ANDROID_ROOM,
                IPHONE_EXPORT, IPHONE_COACH, WATCH_CORE}

FORMAT = "hum-local-history-collection"
MAX_BYTES = 1024 * 1024
MAX_SOURCES = 256


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("The source list repeats a JSON field.")
    return result


def _location(value, parent):
    if not isinstance(value, str) or not value or "\0" in value:
        raise ValueError("A source list path must be a nonempty filename or folder path.")
    path = Path(value)
    if not path.is_absolute() and (path.root or path.drive):
        raise ValueError("A source list path must be fully qualified or relative to the list.")
    try:
        return (parent / path).resolve()
    except RuntimeError as error:
        raise ValueError("A path in the source list could not be resolved.") from error


def _read_document(data, parent):
    try:
        document = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("Choose a readable Hum Local history source list.") from error
    if (not isinstance(document, dict) or set(document) - {"format", "version", "sources", "roster"}
            or document.get("format") != FORMAT or type(document.get("version")) is not int
            or document["version"] != 1):
        raise ValueError("Expected a version 1 Hum Local history source list.")

    entries = document.get("sources")
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_SOURCES:
        raise ValueError(f"A saved list needs between 1 and {MAX_SOURCES} sources.")
    sources = []
    for entry in entries:
        if (not isinstance(entry, dict) or set(entry) != {"kind", "path"}
                or not isinstance(entry["kind"], str) or entry["kind"] not in SOURCE_KINDS):
            raise ValueError("The list contains an unsupported brushing history source.")
        sources.append((_location(entry["path"], parent), entry["kind"]))
    if len(set(sources)) != len(sources):
        raise ValueError("The same brushing history source appears more than once.")
    roster = document.get("roster")
    return tuple(sources), _location(roster, parent) if roster is not None else None


def read_collection(path: Path) -> tuple[tuple[tuple[Path, str], ...], Path | None]:
    """Load source paths with the optional roster, relative to the list's directory."""
    path = path.absolute()
    with path.open("rb") as source:
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("The history source list is larger than 1 MiB.")
    sources, roster = _read_document(data, path.parent)
    destination = path.resolve()
    if roster == destination or any(source == destination for source, _ in sources):
        raise ValueError("A history source list cannot refer to itself as history or a roster.")
    return sources, roster


def _save_path(path, parent):
    path = path.resolve()
    if path.is_relative_to(parent):
        return path.relative_to(parent).as_posix()
    return path.as_posix()


def save_collection(path: Path, sources, roster: Path | None = None):
    """Write a list of local paths, replacing only an existing source list."""
    path = path.absolute()
    parent = path.parent.resolve()
    document = {"format": FORMAT, "version": 1,
                "sources": [{"kind": kind, "path": _save_path(source, parent)} for source, kind in sources],
                "roster": _save_path(roster, parent) if roster is not None else None}
    data = (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("The history source list would exceed 1 MiB.")
    checked, checked_roster = _read_document(data, parent)
    destination = path.resolve()
    if checked_roster == destination or any(source == destination for source, _ in checked):
        raise ValueError("Choose a path separate from the history sources and roster.")
    try:
        prior = path.lstat()
    except FileNotFoundError:
        prior = None
    if prior is not None:
        if not stat.S_ISREG(prior.st_mode):
            raise ValueError("Choose an ordinary file for the history source list.")
        try:
            read_collection(path)
        except ValueError as error:
            raise ValueError("Choose a new file or an existing Hum Local history source list.") from error

    temporary = NamedTemporaryFile(dir=parent, prefix=".hum-history-list-", delete=False)
    staged = Path(temporary.name)
    try:
        with temporary:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        if prior is not None:
            current = path.lstat()
            if (prior.st_dev, prior.st_ino, prior.st_size, prior.st_mtime_ns) != (
                    current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns):
                raise ValueError("The saved source list changed. Open it again before saving.")
            os.replace(staged, path)
        elif os.name == "nt":
            staged.rename(path)
        else:
            os.link(staged, path)
    finally:
        staged.unlink(missing_ok=True)
