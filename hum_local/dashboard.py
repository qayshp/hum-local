"""Read-only summaries of one verified Phase 2 snapshot. No roster or sync state."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from statistics import mean

from . import activities
from .consolidated_rows import STATES, _people, saved_day
from .reported_duration import DurationCheck, compare
from .surfaces import surface_times


@dataclass(frozen=True)
class Record:
    key: str
    day: date | None
    person: str | tuple
    brush: str | None
    duration_ms: int | float | None
    times: dict[str, int | float]
    coverage: int | None = None
    candidate: bool = False
    ambiguous: bool = False
    duration_check: DurationCheck = DurationCheck()
    activity: str = activities.MISSING
    profile: tuple | None = None
    surface_coverage: int | None = None
    origin: tuple = ()


@dataclass
class Dataset:
    records: list[Record]
    people: dict
    brushes: dict[str, str]

    def select(self, *, person=None, brush=None, activity=None, start=None, end=None, undated=False):
        """Inclusive calendar days. Only an unrestricted range includes missing dates."""
        if start and end and end < start:
            raise ValueError("The end date is earlier than the start date.")
        if undated and (start or end):
            raise ValueError("Choose either a date range or undated records.")
        return [r for r in self.records
                if (person is None or r.person == person)
                and (brush is None or r.brush == brush)
                and (activity is None or r.activity == activity)
                and (not undated or r.day is None)
                and (not start or r.day is not None and r.day >= start)
                and (not end or r.day is not None and r.day <= end)]


def sessions(view):
    """The projection has already grouped receipts and resolved assignment decisions."""
    people = {**_people(view), **STATES}
    groups = defaultdict(set)
    for alias in view["brushes"].values():
        names = sorted(set(alias["names"].values()))
        groups[alias["group"]].update(names or [alias["local_id"]])
    brushes = {key: f"{' / '.join(sorted(names))} · {key[:8]}" for key, names in groups.items()}
    rows = []
    for key, row in view["sessions"].items():
        seconds = row["device_seconds"]
        day = datetime.fromtimestamp(seconds, timezone.utc).date() if seconds else None
        person = row["person"] if row["attribution"] == "assigned" else row["attribution"]
        # Identical claims with several inputs are already one score. Never choose
        # arbitrarily between different reports, even from the same engine.
        scores = row["scores"]
        report = scores[0]["report"] if len(scores) == 1 else None
        times = {t.zone: t.effective_ms for t in surface_times(report)
                 if t.effective_ms is not None} if report else {}
        rows.append(Record(key, day, person, row["handle"], row["motor_ms"], times,
                           report["coverage_percent"] if report else None,
                           row["sha256"] in view["candidates"], len(scores) > 1))
    return Dataset(rows, people, brushes)


def recovered(view):
    """A saved name is a report label within one installation, never a coach ID."""
    people = {"unknown": "No saved name", "review": "Conflicting names"}
    rows = []
    for key, versions in view["recovered"].items():
        # Compare each field across the reports of one upstream row. Keep
        # independent evidence (e.g. a duration) when another field varies.
        names, days, durations, times = set(), set(), set(), []
        profiles = set()
        for source_id, row in versions.items():
            source = view["sources"][source_id]
            label = row.get("person")
            person = (source["installation"], label) if label else "unknown"
            if label:
                people[person] = f"{label} · {source['installation']}"
            names.add(person)
            profile = row.get("profile")
            profiles.add((source["installation"], profile["type"], profile["value"]) if profile else None)
            days.add(saved_day(row))
            durations.add(row.get("duration_ms"))
            times.append({s["zone"]: s["effective_ms"] for s in row["surfaces"]
                          if s.get("effective_ms") is not None} if row["coverage_status"] == "decoded" else {})
        agreed = all(t == times[0] for t in times)
        # Versions of a recovered row share the source digest and Realm ordinal.
        # The store's local UUID can differ on a fresh import of the same report.
        sid, original = next(iter(versions.items()))
        origin = (view["sources"][sid].get("upstream_sha256", ""), original["realm_row"])
        rows.append(Record(key, next(iter(days)) if len(days) == 1 else None,
                           next(iter(names)) if len(names) == 1 else "review", None,
                           next(iter(durations)) if len(durations) == 1 else None,
                           times[0] if agreed else {}, ambiguous=not agreed,
                           duration_check=compare(versions.values()),
                           activity=activities.activity(versions.values()),
                           profile=next(iter(profiles)) if len(profiles) == 1 else None,
                           surface_coverage=activities.estimate(times[0]) if agreed else None,
                           origin=origin))
    return Dataset(rows, people, {})


def average(values):
    """Return the mean and its own sample count, preserving numeric zeros."""
    included = [v for v in values if v is not None]
    return (mean(included) if included else None, len(included))


def weeks(records):
    """Newest Monday first. Undated records have no defensible trend position."""
    groups = defaultdict(list)
    for record in records:
        if record.day:
            groups[record.day - timedelta(days=record.day.weekday())].append(record)
    return sorted(groups.items(), reverse=True)
