"""Preserve Colgate check-up screenshots and their manually entered values locally."""

from contextlib import closing, contextmanager
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from itertools import chain
from math import isfinite
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .history_probe import save_frame


APPLICATION_ID = int.from_bytes(b"HCHK", "big")
SCHEMA_VERSION = 1
SCREENSHOT_SUFFIXES = {".png", ".jpg", ".jpeg", ".heic", ".heif"}
MAX_SCREENSHOT_BYTES = 25 * 1024**2
MAX_CHECKUP_BYTES = 50 * 1024**2
ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
DECIMAL_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")


def _date_value(text):
    text = text.strip()
    if not text:
        return None
    try:
        if not ISO_DAY.fullmatch(text[:10]):
            raise ValueError
        if len(text) == 10:
            date.fromisoformat(text)
        elif text[10] in "T ":
            datetime.fromisoformat(text)
        else:
            raise ValueError
    except ValueError as error:
        raise ValueError("Enter the date as YYYY-MM-DD or an ISO date and time.") from error
    return text


def _duration_value(text):
    text = text.strip()
    if not text:
        return None
    clock = re.fullmatch(r"([0-9]+):([0-5][0-9])", text)
    if clock:
        seconds = float(clock[1]) * 60 + int(clock[2])
    elif DECIMAL_NUMBER.fullmatch(text):
        seconds = float(text)
    else:
        raise ValueError("Enter the duration as nonnegative seconds or m:ss.")
    if not isfinite(seconds):
        raise ValueError("The duration is too large.")
    return seconds


def _coverage_value(text):
    text = text.strip()
    if not text:
        return None
    number = text.removesuffix("%").rstrip()
    if not DECIMAL_NUMBER.fullmatch(number) or not 0 <= Decimal(number) <= 100:
        raise ValueError("Enter the coverage as a percentage from 0 to 100.")
    return float(number)


def _archive_schema(connection, *, initialize=False):
    app_id = connection.execute("PRAGMA application_id").fetchone()[0]
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if initialize and app_id == 0 and version == 0:
        existing = connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone()
        if existing is None:
            connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            connection.execute("""
                CREATE TABLE checkup (
                    id INTEGER PRIMARY KEY, person TEXT, recorded_at TEXT,
                    duration_seconds NUMERIC CHECK (duration_seconds >= 0),
                    coverage_percent NUMERIC CHECK (coverage_percent BETWEEN 0 AND 100)
                )
            """)
            connection.execute("""
                CREATE TABLE checkup_view (
                    checkup_id INTEGER NOT NULL REFERENCES checkup(id),
                    position INTEGER NOT NULL, name TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
                    image BLOB NOT NULL, PRIMARY KEY (checkup_id, position)
                )
            """)
            return
    if app_id != APPLICATION_ID or version != SCHEMA_VERSION:
        raise ValueError("The file is not a supported Hum Local check-up archive.")


@contextmanager
def _database(path, *, writing=False):
    source = path.resolve().as_uri() + ("?mode=rwc" if writing else "?mode=ro")
    try:
        with closing(sqlite3.connect(source, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            if not writing:
                _archive_schema(connection)
            yield connection
    except sqlite3.Error as error:
        raise ValueError(f"Could not open or update the check-up archive: {error}.") from error


def _originals(paths):
    if not paths:
        raise ValueError("Choose at least one check-up screenshot.")
    originals = []
    seen = set()
    total = 0
    for path in paths:
        if path.suffix.lower() not in SCREENSHOT_SUFFIXES or not path.is_file():
            raise ValueError(f"Choose an existing PNG, JPEG, HEIC or HEIF screenshot: {path.name}")
        with path.open("rb") as file:
            image = file.read(MAX_SCREENSHOT_BYTES + 1)
        if not image:
            raise ValueError(f"The screenshot is empty: {path.name}")
        if len(image) > MAX_SCREENSHOT_BYTES:
            raise ValueError(f"The screenshot exceeds {MAX_SCREENSHOT_BYTES // 1024**2} MiB: {path.name}")
        total += len(image)
        if total > MAX_CHECKUP_BYTES:
            raise ValueError(f"A check-up's screenshots can total at most {MAX_CHECKUP_BYTES // 1024**2} MiB.")
        digest = sha256(image).hexdigest()
        if digest in seen:
            raise ValueError("The same screenshot was selected more than once.")
        seen.add(digest)
        originals.append((path.name, digest, image))
    return originals


def add_checkup(path: Path, *, person: str = "", recorded_at: str = "", duration: str = "", coverage: str = "",
                screenshot: Path | None = None, screenshots: tuple[Path, ...] = ()) -> int:
    """Save one check-up. The optional first screenshot precedes the additional views."""
    metadata = person.strip() or None, _date_value(recorded_at), _duration_value(duration), _coverage_value(coverage)
    paths = tuple(screenshots) if screenshot is None else (screenshot, *screenshots)
    originals = _originals(paths)
    with _database(path, writing=True) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        _archive_schema(connection, initialize=True)
        checkup = connection.execute("""
            INSERT INTO checkup (person, recorded_at, duration_seconds, coverage_percent) VALUES (?, ?, ?, ?)
        """, metadata).lastrowid
        saved = connection.executemany("""
            INSERT INTO checkup_view (checkup_id, position, name, sha256, image) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (sha256) DO NOTHING
        """, ((checkup, position, *original) for position, original in enumerate(originals, start=1)))
        if saved.rowcount != len(originals):
            raise ValueError("One of these screenshots is already in this archive.")
    return checkup


def read_checkups(path: Path) -> list[dict]:
    """List transcribed metadata and view counts without reading original images."""
    with _database(path) as connection:
        rows = connection.execute("""
            SELECT c.id, c.person, c.recorded_at, c.duration_seconds, c.coverage_percent,
                   first_view.name AS screenshot_name,
                   (SELECT count(*) FROM checkup_view WHERE checkup_id = c.id) AS screenshot_count
            FROM checkup AS c
            JOIN checkup_view AS first_view ON first_view.checkup_id = c.id AND first_view.position = 1
            ORDER BY c.id
        """)
        return [dict(row) for row in rows]


def _verified_screenshots(path, row_id, *, first_only=False):
    if type(row_id) is not int or not 1 <= row_id <= 2**63 - 1:
        raise ValueError("Enter a positive check-up ID.")
    with _database(path) as connection:
        query = """
            SELECT position, name, sha256,
                   CASE WHEN length(image) BETWEEN 1 AND ? THEN image END AS image
            FROM checkup_view WHERE checkup_id = ? ORDER BY position
        """
        rows = connection.execute(query + (" LIMIT 1" if first_only else ""), (MAX_SCREENSHOT_BYTES, row_id))
        first = rows.fetchone()
        if first is None:
            raise ValueError(f"Check-up {row_id} has no saved screenshots.")
        total = 0
        for row in chain((first,), rows):
            image = row["image"]
            if not isinstance(image, bytes) or sha256(image).hexdigest() != row["sha256"]:
                raise ValueError(f"Check-up {row_id}, view {row['position']} failed screenshot verification.")
            total += len(image)
            if total > MAX_CHECKUP_BYTES:
                raise ValueError(f"Check-up {row_id} exceeds the screenshot size limit.")
            yield row["position"], row["name"], image


def save_screenshot(path: Path, row_id: int, output: Path):
    """Write the verified original first view to a new file."""
    with closing(_verified_screenshots(path, row_id, first_only=True)) as screenshots:
        _, _, image = next(screenshots)
        save_frame(output, image, retryable=True)


def save_screenshots_zip(path: Path, row_id: int, output: Path):
    """Write all verified original views to a new ZIP in their selected order."""
    with BytesIO() as contents:
        with ZipFile(contents, "w") as archive, closing(_verified_screenshots(path, row_id)) as screenshots:
            for position, original, image in screenshots:
                name = Path(original)
                stem = re.sub(r"[^a-zA-Z0-9_.-]+", "_", name.stem)[:120].strip(".") or "screenshot"
                suffix = name.suffix.lower()
                if suffix not in SCREENSHOT_SUFFIXES:
                    raise ValueError(f"Check-up {row_id}, view {position} has an invalid screenshot name.")
                archive.writestr(f"{position:02d}-{stem}{suffix}", image)
        with contents.getbuffer() as buffer:
            save_frame(output, buffer, retryable=True)
