"""Present a validated HistoryStore snapshot without changing its identities or totals."""

from dataclasses import dataclass
from datetime import date, datetime, timezone

from . import activities
from .reported_duration import compare, seconds_text
from .surfaces import SurfaceTime, surface_times


MISSING = "—"
STATES = {"unknown": "Unknown", "unassigned": "Unassigned", "review": "Needs review"}
HEADINGS = {
    "Sessions": ("Brush time (UTC)", "Person", "Motor time", "Model coverage", "Receipts"),
    "Recovered": ("Saved date", "Saved person", "Duration", "Surface data", "Reports"),
    "Live observations": ("Observed (UTC)", "Person", "Motor time", "Brush", "Reports"),
    "Sources": ("Installation", "Input type", "Version", "Warnings", "Size"),
}


@dataclass(frozen=True)
class Row:
    values: tuple
    detail: str
    record_id: str | None = None


def _stamp(seconds):
    try:
        return datetime.fromtimestamp(seconds, timezone.utc).isoformat(sep=" ").removesuffix("+00:00")
    except (OSError, OverflowError, ValueError):
        return MISSING


def _ms(value):
    return MISSING if value is None else f"{value} ms"


def _duration(value):
    if value is None or value < 1000:
        return _ms(value)
    minutes, rest = divmod(value, 60000)
    seconds = f"{rest / 1000:g} s"
    return f"{int(minutes)} min {seconds}" if minutes else seconds


def _surface(row):
    passes = MISSING if row.passes is None else row.passes
    return (f"{row.surface}   ·   {_ms(row.effective_ms)}   ·   "
            f"goal {_ms(row.expected_ms)}   ·   passes {passes}")


def _people(view):
    # No order of precedence among names supplied by different exports.
    labels = {}
    for key, person in view["people"].items():
        names = " / ".join(sorted(set(person["names"].values())))
        labels[key] = f"{names} · {person['installation']} · {key[:8]}"
    return labels


def _sessions(view, people):
    edits = {}
    for event in view["decisions"].values():
        if event["kind"] == "assign":
            edits.setdefault(event["receipt"], []).append(event)
    for key, row in view["sessions"].items():
        state = row["attribution"]
        person = people[row["person"]] if state == "assigned" else STATES[state]
        date = _stamp(row["device_seconds"]) if row["device_seconds"] else MISSING
        motor = _duration(row["motor_ms"])
        scores = row["scores"]
        coverage = " / ".join(f"{s['report']['coverage_percent']}%" for s in scores) or MISSING
        count = str(len(row["receipts"]))
        lines = [f"{person}   ·   {state}   ·   Motor time {_ms(row['motor_ms'])}"]
        if row["sha256"] in view["candidates"]:
            count += " · Check link"
            lines.append("Possible duplicate on another handle. These sessions remain separate pending review.")
        if not row["device_seconds"]:
            lines.append("Brush time unavailable. The device timestamp is zero.")
        for number, item in enumerate(row["receipts"], 1):
            receipt = view["receipts"][item]
            brush = view["brushes"][receipt["brush"]]
            for sid, evidence in receipt["evidence"].items():
                supplied = people.get(evidence["person"], "No person supplied")
                name = brush["names"].get(sid) or brush["local_id"]
                lines.append(f"Receipt {number} · {brush['installation']} / {name}   ·   {supplied}")
            for edit in edits.get(item, []):
                review = edit["review"]
                label = people[edit["person"]] if edit["person"] else "Unassigned"
                lines.append(f"Decision · {label}   ·   {review['at']}   ·   {review['reason']}")
        for score in scores:
            report = score["report"]
            sources = sorted({view["sources"][i["source"]]["installation"] for i in score["inputs"]})
            lines.extend(("", f"Model coverage {report['coverage_percent']}%   ·   "
                          f"Processed time {_ms(report['duration_ms'])}",
                          f"{report['engine']}   ·   {', '.join(sources)}", "Model surface times"))
            lines.extend(_surface(t) for t in surface_times(report))
        lines.extend(("", f"Session · {key}", f"Recording SHA-256 · {row['sha256']}"))
        if row["person"] is not None:
            lines.append(f"Person ID · {row['person']}")
        yield Row((date, person, motor, coverage, count), "\n".join(lines), key)


def saved_day(row):
    """Match the iPhone recovered view, preserving the recorded calendar day."""
    for field in ("assigned_date", "created_by_user_at", "end_date"):
        text = row.get(field)
        if text and (len(text) == 10 or text[10:11] == "T"):
            try:
                day = date.fromisoformat(text[:10])
            except ValueError:
                continue
            if day.isoformat() == text[:10]:
                return day
    return None


def _recovered(row):
    day = saved_day(row)
    saved = row.get("duration_ms")
    check = compare([row])
    duration = _duration(saved)
    person = row.get("person") or MISSING
    status = row["coverage_status"]
    lines = [f"Realm row {row['realm_row']}   ·   {person}"]
    lines.append(f"Activity · {activities.label(row.get('activity_code') or activities.MISSING)}")
    if status == "decoded":
        estimate = activities.estimate({s["zone"]: s.get("effective_ms") for s in row["surfaces"]})
        if estimate is not None:
            lines.append(f"Estimated coverage · {estimate}% (5 s per surface)")
    if saved is not None:
        lines.append(f"Saved duration · {_ms(saved)}")
    if check.reported_us is not None:
        if saved is None:
            duration = seconds_text(check.reported_us) + " reported"
        lines.append(f"Reported duration · {row['reported_duration']} s (interpreted as seconds)")
    elif row.get("reported_duration") is not None:
        lines.append(f"Reported duration (unparsed) · {row['reported_duration']}")
    if check.elapsed_us is not None:
        lines.append(f"End minus creation · {seconds_text(check.elapsed_us)}   ·   {check.group}")
        if check.difference_us is not None:
            lines.append(f"Interval minus reported duration · {seconds_text(check.difference_us)}")
    if profile := row.get("profile"):
        lines.append(f"Saved profile ({profile['type']}) · {profile['value']}")
    for field, label in (("created_by_user_at", "Created"), ("assigned_date", "Assigned date"),
                         ("end_date", "End date"), ("reported_timestamp", "Reported timestamp"),
                         ("reported_checkup_average", "Reported average (scale unknown)")):
        if row.get(field) is not None:
            lines.append(f"{label} · {row[field]}")
    lines.append(f"Saved surface times · {status}")
    for s in row["surfaces"]:
        lines.append(_surface(SurfaceTime(s["zone"], s.get("effective_ms"),
                                          s.get("expected_ms"), s.get("pass_count"))))
    return (day.isoformat() if day else MISSING, person, duration, status), lines


def _observed(entry, people):
    row = entry["original"]
    values = (_stamp(row["observed_start_unix_s"]), people.get(entry["person"], "Unknown"),
              f"{row['motor_seconds']} s", row["brush_name"])
    return values, [f"{values[0]} UTC   ·   {values[1]}   ·   Motor time {values[2]}   ·   {values[3]}"]


def _reports(view, people, section):
    # Keep variants of a recovered record or observation together. No latest-wins rule.
    for key, reports in view[section].items():
        variants, lines = [], []
        for sid, entry in reports.items():
            source = view["sources"][sid]
            values, details = (_recovered(entry) if section == "recovered" else _observed(entry, people))
            variants.append(values)
            lines.extend((f"From {source['installation']}", *details,
                          f"Source SHA-256 · {source['object']['sha256']}", ""))
        columns = tuple(v[0] if len(set(v)) == 1 else "Varies" for v in zip(*variants))
        yield Row((*columns, str(len(reports))), "\n".join(lines), key)


def _sources(view):
    kinds = {"frame": "Original frame", "recovered": "Recovered report", "coach": "Coach backup"}
    for source in view["sources"].values():
        ref = source["object"]
        notes = source["warnings"]
        lines = [f"Source SHA-256 · {ref['sha256']}"]
        if source.get("upstream_sha256"):
            lines.append(f"Reported upstream SHA-256 · {source['upstream_sha256']}")
        lines.extend(notes)
        yield Row((source["installation"], kinds[source["kind"]], source["version"] or MISSING,
                   len(notes), f"{ref['size']} B"), "\n".join(lines))


def history_rows(view):
    """One row per session, grouped report, observation or input in its own section."""
    people = _people(view)
    tables = {"Sessions": list(_sessions(view, people)),
              "Recovered": list(_reports(view, people, "recovered")),
              "Live observations": list(_reports(view, people, "observations")),
              "Sources": list(_sources(view))}
    for rows in tables.values():
        rows.sort(key=lambda row: "" if row.values[0] in (MISSING, "Varies") else row.values[0], reverse=True)
    return tables
