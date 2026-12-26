"""A minimal dashboard reply for the synthetic relay. Only the relay decides visibility."""

from collections import Counter
from datetime import date

from . import dashboard
from .consolidated_rows import STATES
from .legacy_history import ZONES
from .surfaces import checkup_from_times
from .sync_lab import _check, _fields, _valid_id


def encode(rows, candidates):
    """Summarize already authorized rows without either roster or any source labels."""
    # Use the local dashboard's date, score and missing-value rules. Group handles
    # only within this reply. A shared handle's identifiers and alias names stay
    # on the relay, even when the other owner has given it a descriptive name.
    data = dashboard.sessions(dict(sessions=rows, candidates=candidates, people={}, brushes={}))
    groups = {}
    records = []
    for r in data.records:
        brush = groups.setdefault(r.brush, f"brush-{len(groups) + 1}")
        # Explicit allowlist. Future additions to dashboard.Record stay local.
        records.append(dict(key=r.key, day=r.day.isoformat() if r.day else None,
                            person=r.person, brush=brush, duration_ms=r.duration_ms,
                            times=r.times, coverage=r.coverage, candidate=r.candidate,
                            ambiguous=r.ambiguous))
    return dict(version=1, records=records)


def _duration(ms):
    return type(ms) is int and 0 <= ms <= 0xffffffff


def decode(payload) -> dashboard.Dataset:
    """Validate a decrypted v1 reply. Derive every filter choice from its rows."""
    _fields(payload, "version records")
    _check(type(payload["version"]) is int and payload["version"] == 1
           and type(payload["records"]) is list, "Expected a v1 dashboard")
    people, brushes, records, seen = {}, {}, [], set()
    for row in payload["records"]:
        _fields(row, "key day person brush duration_ms times coverage candidate ambiguous")
        key, person, brush = row["key"], row["person"], row["brush"]
        _check(_valid_id(key) and key not in seen, "Expected a unique session")
        seen.add(key)
        _check(type(person) is str and (person in STATES or _valid_id(person)), "Invalid person")
        people[person] = STATES.get(person, f"Person · {person[:8]}")
        _check(type(brush) is str and (brush in brushes or brush == f"brush-{len(brushes) + 1}"),
               "Expected a local brush number")
        brushes.setdefault(brush, f"Brush {len(brushes) + 1}")
        day = None
        if row["day"] is not None:
            _check(type(row["day"]) is str, "Invalid date")
            day = date.fromisoformat(row["day"])
            _check(day.isoformat() == row["day"], "Invalid date")
        coverage, times = row["coverage"], row["times"]
        _check(type(row["candidate"]) is bool and type(row["ambiguous"]) is bool
               and _duration(row["duration_ms"]), "Invalid session values")
        _check(type(times) is dict and all(z in ZONES and _duration(t) and t % 100 == 0 for z, t in times.items())
               and ((coverage is None and not times)
                    or (type(coverage) is int and not row["ambiguous"]
                        and coverage == checkup_from_times(times)["coverage_percent"])),
               "Invalid model estimates")
        records.append(dashboard.Record(key, day, person, brush, row["duration_ms"], dict(times),
                                        coverage, row["candidate"], row["ambiguous"]))
    # Avoid merging labels when two visible people have the same short ID.
    counts = Counter(people.values())
    people = {key: label if counts[label] == 1 else f"Person · {key}" for key, label in people.items()}
    return dashboard.Dataset(records, people, brushes)
