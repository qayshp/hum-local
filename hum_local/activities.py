"""Interpret recovered activity codes and compare like-duration brushings."""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from itertools import groupby
from statistics import mean

from .surfaces import checkup_from_times


# Neither sentinel can be a valid saved code. None means no filter.
MISSING = ""
CONFLICT = "!"
GUIDED = ("co+", "co")
OFFLINE = "of"
LABELS = {
    MISSING: "No activity recorded", CONFLICT: "Conflicting activities",
    "of": "Offline", "co+": "Guided", "co": "Guided", "sm": "Brushing test",
    "gp": "GoPirate", "ra": "Rabbids", "ar": "Archaeology", "mk": "Magik",
}


def label(code):
    if code in (MISSING, CONFLICT):
        return LABELS[code]
    return f"{LABELS.get(code, 'Other')} · {code}"


def activity(versions):
    """Older reports can omit activity. Never choose between conflicting codes."""
    codes = {v["activity_code"] for v in versions if v.get("activity_code")}
    return CONFLICT if len(codes) > 1 else next(iter(codes), MISSING)


def estimate(times):
    """Separate from model scores and the app's original checkup average."""
    whole_ms = {zone: int(t) if type(t) is float and t.is_integer() else t for zone, t in times.items()}
    try:
        return checkup_from_times(whole_ms)["coverage_percent"]
    except ValueError:
        return None


@dataclass(frozen=True)
class Comparison:
    person: tuple
    guided_count: int
    pairs: tuple

    def means(self, metric):
        return tuple(mean(metric(pair[i]) for pair in self.pairs) for i in (0, 1))


def _match(rows, days, seconds):
    """Greedy one-to-one matching without looking at the outcome values."""
    # Group by stored profile within the installation, even for identical names.
    pools = defaultdict(lambda: defaultdict(list))
    guided = []
    for r in rows:
        us = r.duration_check.reported_us
        if r.profile is None or not r.day or us is None or r.surface_coverage is None:
            continue
        if r.activity == OFFLINE:
            pools[r.profile][r.day.toordinal()].append((us, r.origin, r.key, r))
        elif r.activity in GUIDED:
            guided.append(r)
    for pool in pools.values():
        for available in pool.values():
            available.sort()
    limit = seconds * 1_000_000
    for g in sorted(guided, key=lambda r: (r.day, r.origin, r.key)):
        pool = pools[g.profile]
        when, us = g.day.toordinal(), g.duration_check.reported_us
        best = None
        for day in range(when - days, when + days + 1):
            available = pool.get(day)
            if not available:
                continue
            # The closest available duration on either side is sufficient.
            pivot = bisect_left(available, (us,))
            previous = bisect_left(available, (available[pivot - 1][0],)) if pivot else -1
            for i in (previous, pivot):
                if not 0 <= i < len(available):
                    continue
                delta = abs(available[i][0] - us)
                if delta > limit:
                    continue
                gap = abs(day - when)
                # Sum of fractions of the two windows, using integer arithmetic.
                rank = (delta * days + gap * limit, delta, day, i)
                if best is None or rank < best:
                    best = rank
        if best is not None:
            _, _, day, index = best
            yield g, pool[day].pop(index)[-1]


def comparisons(records, *, days=30, seconds=10):
    """Return one comparison per saved name. Each offline row is used at most once."""
    if type(days) is not int or type(seconds) is not int or days <= 0 or seconds <= 0:
        raise ValueError("Expected positive matching windows in days and seconds.")
    named = sorted((r for r in records if isinstance(r.person, tuple)), key=lambda r: r.person)
    for person, group in groupby(named, key=lambda r: r.person):
        rows = list(group)
        n = sum(r.activity in GUIDED for r in rows)
        if n:
            yield Comparison(person, n, tuple(_match(rows, days, seconds)))
