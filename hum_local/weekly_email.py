"""Recover aggregate brushing figures from saved English Colgate weekly recap messages."""

import argparse
from contextlib import closing
import csv
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
from email import policy
from email.parser import BytesHeaderParser, BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import mailbox
from math import isfinite
from pathlib import Path
import re
import sys
import unicodedata


@dataclass(frozen=True)
class WeeklyRecap:
    week_start: str
    week_end: str
    average_coverage_percent: float
    average_duration_seconds: int
    average_frequency_per_day: float
    smile_points: int
    offline_brushings: int
    brushing_activities: int
    message_id: str = ""
    message_date: str = ""


FIELDS = tuple(WeeklyRecap.__dataclass_fields__)
_PROVENANCE = {"message_id", "message_date"}
_DATE = r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}"
_DECIMAL = r"[0-9]+(?:\.[0-9]+)?"
_INTEGER = r"[0-9]+"
_WEEK = re.compile(rf"\bweek\s+of\s+({_DATE})\s*[-–—]\s*({_DATE})\b", re.I)
_METRICS = re.compile(
    rf"(?:\s*\.)*\s*({_DECIMAL})\s*%\s*average\s+coverage\s+"
    rf"({_INTEGER})\s*:\s*([0-5][0-9])\s+average\s+duration\s*\(\s*mins\s*\)\s+"
    rf"({_INTEGER})\s+smile\s+points\s+earned\s+"
    rf"({_DECIMAL})\s+average\s+frequency\s*\(\s*per\s+day\s*\)\s+"
    rf"({_INTEGER})\s+offline\s+brushings\s+({_INTEGER})\s+brushing\s+activities\b", re.I)
_SUBJECT = re.compile(r"(?:(?:fw|fwd|re)\s*:\s*)*your results are in[!.]?\s+let['’]s see how you did[!.]?", re.I)


class _HTMLText(HTMLParser):
    """Extract text nodes only. Linked images, styles, attributes and scripts are never loaded."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in ("head", "style", "script", "template"):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def _visible(text, html):
    if html:
        parser = _HTMLText()
        parser.feed(text)
        parser.close()
        text = " ".join(parser.parts)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return " ".join(text.split())


def _day(text, *, iso):
    if iso:
        result = date.fromisoformat(text)
        if result.isoformat() != text:
            raise ValueError("Expected a YYYY-MM-DD recap date.")
    else:
        month, day, year = map(int, text.split("/"))
        result = date(year, month, day)
    return result.isoformat()


def _decimal(value, label):
    if not re.fullmatch(_DECIMAL, value) or not isfinite(number := float(value)):
        raise ValueError(f"Invalid nonnegative {label}.")
    return number


def _integer(value, label):
    if not re.fullmatch(_INTEGER, value):
        raise ValueError(f"Invalid nonnegative integer for {label}.")
    return int(value)


def _recap(start, end, coverage, duration, frequency, points, offline, activities, message_id, message_date):
    if end < start:
        raise ValueError("The end of the reported week precedes its start.")
    percentage = _decimal(coverage, "coverage")
    if percentage > 100:
        raise ValueError("Average coverage must be in the range 0–100.")
    return WeeklyRecap(start, end, percentage, _integer(duration, "duration"), _decimal(frequency, "frequency"),
                       _integer(points, "smile points"), _integer(offline, "offline brushings"),
                       _integer(activities, "brushing activities"), message_id, message_date)


def _provenance(message):
    # Leave missing or malformed optional headers blank; never substitute sender or recipient names.
    identity = str(message.get("Message-ID", "")).strip()
    if not re.fullmatch(r"<[^<>\s\x00-\x1f\x7f]+>", identity):
        identity = ""
    try:
        timestamp = parsedate_to_datetime(str(message.get("Date", ""))).isoformat()
    except (ValueError, TypeError, OverflowError):
        timestamp = ""
    return identity, timestamp


def _parse_message(message):
    identity, timestamp = _provenance(message)
    recaps = set()
    for kind in ("html", "plain"):
        part = message.get_body(preferencelist=(kind,))
        if part is None:
            continue
        text = _visible(part.get_content(), html=kind == "html")
        for week in _WEEK.finditer(text):
            match = _METRICS.match(text, week.end())
            if match is None:
                continue
            coverage, minutes, seconds, points, frequency, offline, activities = match.groups()
            duration = str(60 * int(minutes) + int(seconds))
            recaps.add(_recap(_day(week[1], iso=False), _day(week[2], iso=False), coverage, duration,
                              frequency, points, offline, activities, identity, timestamp))
    if len(recaps) != 1:
        raise ValueError("Expected one consistent weekly date range and all six labeled recap metrics in the email body.")
    return recaps.pop()


def _read_message(stream):
    # Read headers before a potentially large unrelated message body in a full-mailbox export.
    header = bytearray()
    while len(header) <= 1024 * 1024:
        line = stream.readline(1024 * 1024 + 1)
        header.extend(line)
        if line in (b"\n", b"\r\n", b""):
            break
    if len(header) > 1024 * 1024:
        raise ValueError("Email headers exceed 1 MiB.")
    subject = BytesHeaderParser(policy=policy.default).parsebytes(bytes(header)).get("Subject", "")
    if not _SUBJECT.fullmatch(" ".join(str(subject).split())):
        return None
    body = stream.read(64 * 1024**2 + 1)
    if len(body) > 64 * 1024**2:
        raise ValueError("Recap message body exceeds 64 MiB.")
    return _parse_message(BytesParser(policy=policy.default).parsebytes(header + body))


def read_recaps(path: Path) -> list[WeeklyRecap]:
    """Read one EML or matching MBOX messages in source order. Retain overlapping weeks."""
    path = Path(path)
    where = path.name
    try:
        if path.suffix.lower() == ".eml":
            with path.open("rb") as stream:
                recap = _read_message(stream)
            if recap is None:
                raise ValueError("The selected message does not have the English Colgate weekly recap subject.")
            return [recap]
        if path.suffix.lower() != ".mbox":
            raise ValueError("Select a saved .eml message or .mbox mailbox.")
        recaps = []
        with closing(mailbox.mbox(path, create=False)) as box:
            for number, key in enumerate(box.iterkeys(), 1):
                where = f"{path.name}, message {number}"
                with box.get_file(key) as stream:
                    recap = _read_message(stream)
                if recap is not None:
                    recaps.append(recap)
        return recaps
    except (ValueError, OSError, LookupError, mailbox.Error) as error:
        raise ValueError(f"{where}: {error}") from error


def write_recaps_csv(recaps, stream):
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    for recap in recaps:
        row = asdict(recap)
        for field in ("average_coverage_percent", "average_frequency_per_day"):
            row[field] = format(Decimal(str(row[field])), "f")
        writer.writerow(row)


def read_recaps_csv(path: Path) -> list[WeeklyRecap]:
    """Read the aggregate export schema. The two mail-provenance columns are optional."""
    path = Path(path)
    where = path.name
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            header = reader.fieldnames or []
            columns = set(header)
            if len(header) != len(columns) or set(FIELDS) - _PROVENANCE - columns or columns - set(FIELDS):
                raise ValueError("Expected the Colgate weekly recap CSV columns.")
            result = []
            for row in reader:
                where = f"{path.name}, CSV line {reader.line_num}"
                if None in row or None in row.values():
                    raise ValueError("CSV row has the wrong number of columns.")
                identity, timestamp = row.get("message_id", ""), row.get("message_date", "")
                if identity and not re.fullmatch(r"<[^<>\s\x00-\x1f\x7f]+>", identity):
                    raise ValueError("Invalid Message-ID in recap CSV.")
                if timestamp:
                    if "T" not in timestamp:
                        raise ValueError("Invalid message date in recap CSV.")
                    datetime.fromisoformat(timestamp)
                result.append(_recap(_day(row["week_start"], iso=True), _day(row["week_end"], iso=True),
                                     row["average_coverage_percent"], row["average_duration_seconds"],
                                     row["average_frequency_per_day"], row["smile_points"], row["offline_brushings"],
                                     row["brushing_activities"], identity, timestamp))
            return result
    except (ValueError, OSError, csv.Error) as error:
        raise ValueError(f"{where}: {error}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="saved .eml or .mbox (English Colgate recap)")
    parser.add_argument("--out", type=Path, help="new CSV file; default is standard output")
    args = parser.parse_args()
    try:
        recaps = read_recaps(args.file)
        if args.out is None:
            write_recaps_csv(recaps, sys.stdout)
        else:
            with args.out.open("x", encoding="utf-8", newline="") as stream:
                write_recaps_csv(recaps, stream)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
