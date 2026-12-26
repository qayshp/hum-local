"""Open a temporary, entirely synthetic family dashboard from a source checkout."""

from base64 import b64decode, b64encode
from datetime import datetime, timezone
from functools import partial
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from zlib import crc32

from .consolidation import HistoryStore
from .consolidation_demo import BRUSH, PERSON, SECOND_BRUSH, SECOND_PERSON, _original, pair
from .ios_history_report import write_history_report
from .legacy_history import ZONES
from .surfaces import default_checkup


REPLACEMENT = "b3000000-0000-4000-8000-000000000003"


def _recording(day, person, brush, blocks, strength, template):
    """Generate a Classic frame and optional fictional checkup, with no native model."""
    def stamp(date):
        return int(datetime(2026, 11, date, 15, tzinfo=timezone.utc).timestamp())

    seconds = stamp(day) if day else 0
    payload = struct.pack("<IBHH", seconds, 0, blocks * 8, 500) + (b"\xff" + bytes(64)) * blocks
    frame = struct.pack("<BBI", 1, 2, len(payload)) + payload
    frame += struct.pack("<I", crc32(frame))
    row = dict(brush_id=brush, brush_name="Mint" if brush == BRUSH else "Coral",
               brush_model_code=6, saved_at_unix_s=stamp(day or 27) + 300,
               pending_count=1, **_original(frame))
    if person:
        row["person_id"] = person
    if strength is not None:
        # Vary time across the 16 zones. Empty passes are measured zeros.
        report = json.loads(b64decode(template))
        report.update(frame_sha256=row["sha256"], timestamp_seconds=seconds,
                      motor_on_ms=blocks * 4000, duration_ms=blocks * 4000 - 500)
        offset = 0
        for i, zone in enumerate(ZONES):
            ticks = max(0, min(50, strength + 3 * i - 24))
            passes = [dict(pass_datetime=offset, effective_time=ticks)] if ticks else []
            report["processed_data"][zone]["passes"] = passes
            offset += ticks
        report["coverage_percent"] = default_checkup(report)["coverage_percent"]
        row["checkup"] = dict(report=b64encode(json.dumps(report).encode()).decode("ascii"))
    return row


def _recovered_report():
    """Exercise the real report writer without inferring any links to coach sessions."""
    fields = [
        dict(assignedDate="2026-10-27", durationMs=96000, duration=96, game="of",
             createdByUserAt="2026-10-27T08:00:00Z", endDate="2026-10-27T08:01:36Z", kmlJson=json.dumps({
            "version": 1, "LoIncExt": {"expected_time": 50, "passes": []},
            "UpIncExt": {"expected_time": 50, "passes": [{"pass_datetime": 0, "effective_time": 32}]},
        })),
        dict(assignedDate="2026-10-28", durationMs=104000, duration=103, game="co+",
             createdByUserAt="2026-10-28T08:00:00Z", endDate="2026-10-28T08:01:50Z"),
        dict(assignedDate="2026-10-29", durationMs=88000, duration=88,
             createdByUserAt="2026-10-29T08:00:00Z", endDate="2026-10-29T08:00:00Z", kmlJson=json.dumps({
            "version": 1, "UpIncExt": {"expected_time": 50, "passes": [{"pass_datetime": 0, "effective_time": 44}]},
        })),
    ]
    with TemporaryDirectory(prefix="hum-report-") as folder:
        source, report = Path(folder) / "synthetic.jsonl", Path(folder) / "report.json"
        source.write_bytes(b"".join(
            json.dumps(dict(source="iOS Realm", table="KLBrushing", row=i, fields=row)).encode() + b"\n"
            for i, row in enumerate(fields, 1)))
        write_history_report(source, report)
        return report.read_bytes()


def populate(store: HistoryStore) -> None:
    """Fill a new, empty store via normal imports and review decisions."""
    tablet, phone = map(json.loads, pair())
    tablet["people"] = [dict(id=PERSON, name="Robin"), dict(id=SECOND_PERSON, name="Alexis")]
    record = partial(_recording, template=phone["recordings"][0]["checkup"]["report"])

    # Day in November, historical person, handle, four-second blocks, optional score input.
    disputed = record(12, None, BRUSH, 22, 35)
    unassigned = record(18, None, BRUSH, 21, None)
    tablet["recordings"] = [
        record(2, PERSON, BRUSH, 24, 20),
        record(4, SECOND_PERSON, BRUSH, 25, 28),
        record(6, None, BRUSH, 20, None),  # Unknown, despite a current default person
        record(9, PERSON, BRUSH, 28, 32),
        record(11, SECOND_PERSON, BRUSH, 28, None),
        disputed,
        record(16, PERSON, REPLACEMENT, 30, 40),
        record(18, SECOND_PERSON, BRUSH, 26, 38),
        unassigned,  # Same time, different frame
        record(23, PERSON, REPLACEMENT, 31, 45),
        record(25, SECOND_PERSON, BRUSH, 30, 44),
        record(0, PERSON, REPLACEMENT, 23, None),  # Unknown device date
    ]
    duplicate = dict(tablet["recordings"][0], brush_id=SECOND_BRUSH, brush_name="Travel mint")
    del duplicate["person_id"]
    phone["recordings"] = [duplicate]
    for installation, document in (("Tablet", tablet), ("Phone", phone)):
        store.import_bytes(json.dumps(document).encode(), kind="coach", installation=installation)
    store.import_bytes(_recovered_report(), kind="recovered", installation="Archive")

    view = store.snapshot()
    brushes = {row["local_id"]: key for key, row in view["brushes"].items()}
    receipts = {row["frame"]["sha256"]: key for key, row in view["receipts"].items()
                if row["brush"] == brushes[BRUSH]}
    review = dict(by="Demo reviewer", at="2026-11-28T12:00:00Z", reason="Synthetic example")
    store.confirm_handle(brushes[SECOND_BRUSH], brushes[BRUSH], review=review)
    store.assign(receipts[unassigned["sha256"]], None, review=review)
    for person in view["people"]:
        store.assign(receipts[disputed["sha256"]], person, review=review)


def main():
    import tkinter as tk
    from .consolidated_viewer import ConsolidatedViewer

    with TemporaryDirectory(prefix="hum-dashboard-") as folder:
        path = Path(folder) / "synthetic.sqlite"
        with HistoryStore(path, create=True) as store:
            populate(store)
        root = tk.Tk()
        viewer = ConsolidatedViewer(root, path, dashboard=True, allow_review=True)
        try:
            root.mainloop()
        finally:
            # Closing during a refresh can otherwise leave SQLite open on Windows.
            viewer.reader.join()


if __name__ == "__main__":
    main()
