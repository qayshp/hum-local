"""Read local per-handle folders and emit their captured sessions as CSV."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from .stored_file import decode_stored_file


FIELDS = ("profile", "start_utc", "active_seconds", "source", "status", "file")


def observed(path, profile):
    start = None
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            if item.get("event") != "coach":
                continue
            if item["profile"] != profile:
                raise ValueError(f"folder alias {profile!r} differs from capture alias {item['profile']!r}")
            if item["kind"] == "started":
                start = item["utc"]
            elif start is not None and item["kind"] in ("ended", "interrupted"):
                yield (profile, start, round(item["elapsed_seconds"], 3), "observed motor",
                       item["kind"], path.name)
                start = None
    if start is not None:
        yield (profile, start, None, "observed motor", "capture ended without a stop", path.name)


def roster_handles(path):
    with path.open(encoding="utf-8-sig") as stream:
        roster = json.load(stream)
    if not isinstance(roster, dict) or not isinstance(roster.get("people"), list):
        raise ValueError("The roster must contain a people list.")
    people, owners = set(), {}
    for person in roster["people"]:
        person_id = person.get("id") if isinstance(person, dict) else None
        if not isinstance(person_id, str) or not person_id.strip():
            raise ValueError("Each roster person needs a nonempty string id.")
        if person_id in people:
            raise ValueError(f"Duplicate roster person id {person_id!r}.")
        people.add(person_id)
        if not isinstance(person.get("handles"), list):
            raise ValueError(f"Roster person {person_id!r} needs a handles list (it can be empty).")
        for handle in person["handles"]:
            alias = handle.get("id") if isinstance(handle, dict) else None
            if not isinstance(alias, str) or not alias.strip():
                raise ValueError(f"Each handle for roster person {person_id!r} needs a nonempty string id.")
            if alias in owners:
                raise ValueError(f"Duplicate roster handle id {alias!r}. List each capture folder under one person.")
            owners[alias] = person_id
    return owners


def timeline(root, roster=None):
    if not root.is_dir():
        raise ValueError(f"Missing archive directory: {root}")
    rows = []
    seen = set()
    owners = roster_handles(roster) if roster is not None else None
    for path in sorted(root.glob("*/*")):
        legacy = path.name.lower().endswith(".legacy.json")
        if not path.is_file() or not (legacy or path.suffix.lower() in {".brush", ".jsonl"}):
            continue
        profile = path.parent.name
        if owners is not None and profile not in owners:
            raise ValueError(f"Capture folder {profile!r} has no roster entry. Add this handle id to its person's handles list.")
        try:
            if legacy:
                record = json.loads(path.read_text(encoding="utf-8"))
                if record.pop("pending_count_before") != record.pop("pending_count_after"):
                    raise ValueError("Legacy count changed during acquisition.")
                canonical = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
                content_hash = hashlib.sha256(canonical).digest()
            else:
                content_hash = _hash(path)
            digest = (profile, path.suffix.lower(), content_hash)
            if digest in seen:
                continue
            seen.add(digest)
            if legacy:
                rows.append((profile, record["timestamp_utc"], record["motor_on_ms"] / 1000,
                             "stored legacy", "verified queue head", path.name))
                continue
            if path.suffix.lower() == ".jsonl":
                rows.extend(observed(path, profile))
                continue
            with path.open("rb") as stream:
                record = decode_stored_file(stream.read(10251))
            start = datetime.fromtimestamp(record.timestamp_seconds, timezone.utc).isoformat()
            active = record.active_time_ms
            rows.append((profile, start, active / 1000 if active is not None else None,
                         "stored " + record.family, f"device status {record.header_status}", path.name))
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
    rows.sort(key=lambda row: (row[0], datetime.fromisoformat(row[1]), row[3]))
    if owners is not None:
        return [(*row, owners[row[0]]) for row in rows]
    return rows


def _hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory containing one subfolder per local alias")
    parser.add_argument("--roster", type=Path, help="JSON mapping handle aliases to people; adds a person CSV column")
    args = parser.parse_args(argv)
    try:
        rows = timeline(args.root, args.roster)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Could not build history: {exc}\n")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow((*FIELDS, "person") if args.roster is not None else FIELDS)
    writer.writerows(rows)


if __name__ == "__main__":
    main()
