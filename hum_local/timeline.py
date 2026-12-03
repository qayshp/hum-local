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


def timeline(root):
    if not root.is_dir():
        raise ValueError(f"Missing archive directory: {root}")
    rows = []
    seen = set()
    for path in sorted(root.glob("*/*")):
        legacy = path.name.lower().endswith(".legacy.json")
        if not path.is_file() or not (legacy or path.suffix.lower() in {".brush", ".jsonl"}):
            continue
        profile = path.parent.name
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
    return sorted(rows, key=lambda row: (row[0], datetime.fromisoformat(row[1]), row[3]))


def _hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory containing one subfolder per local alias")
    args = parser.parse_args()
    try:
        rows = timeline(args.root)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Could not build history: {exc}\n")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)


if __name__ == "__main__":
    main()
