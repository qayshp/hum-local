"""Interpret a recovered Colgate report without altering any source field."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import re


# Compare at the precision of datetime, without float subtraction or rounding.
_SECOND = 1_000_000
_NUMBER = re.compile(r"([0-9]{1,19})(?:\.([0-9]{1,6}))?")
_INSTANT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                      r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])")


def _reported_us(value):
    # v1 preserves arbitrary scalar text, including unsupported strings.
    match = _NUMBER.fullmatch(value) if isinstance(value, str) else None
    if not match:
        return None
    return int(match[1]) * _SECOND + int((match[2] or "").ljust(6, "0"))


def _instant(value):
    if isinstance(value, str) and _INSTANT.fullmatch(value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    return None


def seconds_text(us):
    """Exact, compact seconds for a timestamp or report value."""
    if us is None:
        return "—"
    whole, remainder = divmod(abs(us), _SECOND)
    value = f"{whole}.{remainder:06d}".rstrip("0").rstrip(".")
    return ("-" if us < 0 else "") + value + " s"


@dataclass(frozen=True)
class DurationCheck:
    reported_us: int | None = None
    elapsed_us: int | None = None

    @property
    def difference_us(self):
        if self.reported_us is None or self.elapsed_us is None or self.elapsed_us < 0:
            return None
        return self.elapsed_us - self.reported_us

    @property
    def group(self):
        delta = self.difference_us
        if self.elapsed_us is not None and self.elapsed_us < 0:
            return "End before start"
        if delta is None:
            return "Cannot compare"
        if delta == 0:
            return "Exact match"
        if self.elapsed_us == 0:
            return "Identical timestamps"
        if delta < 0:
            return "Shorter interval"
        if delta <= _SECOND:
            return "Longer by up to 1 s"
        return "Longer by over 1 s"


def compare(reports):
    """Require agreement on each input across versions of one upstream record."""
    seconds, starts, ends = set(), set(), set()
    for row in reports:
        seconds.add(_reported_us(row.get("reported_duration")))
        starts.add(_instant(row.get("created_by_user_at")))
        ends.add(_instant(row.get("end_date")))
    reported = seconds.pop() if len(seconds) == 1 else None
    elapsed = None
    if len(starts) == len(ends) == 1 and None not in starts and None not in ends:
        elapsed = (ends.pop() - starts.pop()) // timedelta(microseconds=1)
    return DurationCheck(reported, elapsed)
