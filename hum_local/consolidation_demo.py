"""The two synthetic coach exports in docs/shared-history.md, for a source checkout."""

from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import struct
from zlib import crc32

from .stored_file import decode_stored_file


PERSON = "a1000000-0000-4000-8000-000000000001"
SECOND_PERSON = "a2000000-0000-4000-8000-000000000002"
BRUSH = "b1000000-0000-4000-8000-000000000001"
SECOND_BRUSH = "b2000000-0000-4000-8000-000000000002"
CLASSIC = bytes.fromhex("01021a00000000f15365000200f40181a65a0000000000000000000000000000f5e196cf")


def _original(frame):
    return dict(sha256=sha256(frame).hexdigest(), frame_base64=b64encode(frame).decode("ascii"))


def pair() -> tuple[bytes, bytes]:
    """A identifies the historical user. B supplies the score and a same-time recording."""
    # Same four fully active Classic blocks as test_timeline_archive.scored_fixture.
    payload = struct.pack("<IBHH", 1700000000, 0, 32, 500) + (b"\xff" + bytes(64)) * 4
    frame = struct.pack("<BBI", 1, 2, len(payload)) + payload
    frame += struct.pack("<I", crc32(frame))
    decoded = decode_stored_file(frame)
    fixture = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "native-processed-v1.json"
    report = dict(
        brush_model="HE1", frame_sha256=sha256(frame).hexdigest(),
        timestamp_seconds=decoded.timestamp_seconds, motor_on_ms=decoded.active_time_ms,
        duration_ms=15500, coverage_percent=8, processed_data=json.loads(fixture.read_bytes()),
        engine="Colgate Connect Android 2.27.0 ARM64",
    )
    checkup = dict(report=b64encode(json.dumps(report).encode("utf-8")).decode("ascii"))
    row = dict(brush_id=BRUSH.upper(), brush_name="Fixture brush", saved_at_unix_s=1750000002.75,
               pending_count=1, **_original(frame))
    a = dict(
        format="hum-local-iphone-history", version=1,
        people=[dict(id=PERSON.upper(), name="Sam"), dict(id=SECOND_PERSON, name="Sam")],
        brush_assignments=[dict(brush_id=BRUSH.upper(), person_id=PERSON)],
        observations=[], recordings=[dict(row, person_id=SECOND_PERSON)], warnings=[],
    )
    other = dict(row, brush_id=SECOND_BRUSH, checkup=checkup, brush_model_code=6)
    unscored = dict(other, **_original(CLASSIC))
    del unscored["checkup"]
    b = dict(a, people=[], brush_assignments=[],
             recordings=[other, unscored])
    return json.dumps(a).encode("utf-8"), json.dumps(b).encode("utf-8")


def run():
    """Try the two import orders, leaving neither inputs nor output behind."""
    from tempfile import TemporaryDirectory
    from .consolidation import HistoryStore

    a, b = pair()
    review = dict(by="fixture reviewer", at="2026-12-25T12:00:00Z", reason="Same synthetic handle")
    for order in ("AB", "BA"):
        with TemporaryDirectory(prefix="hum-demo-") as root:
            output = Path(root) / "transfer.zip"
            with HistoryStore(Path(root) / "example.sqlite", create=True) as db:
                for name in order:
                    db.import_bytes(a if name == "A" else b, installation=name, kind="coach")
                before = db.snapshot()
                handles = {h["installation"]: key for key, h in before["brushes"].items()}
                db.confirm_handle(handles["B"], handles["A"], review=review)
                db.import_bytes(a, installation="A", kind="coach")
                result = db.snapshot()
                db.export(output)
            with HistoryStore(Path(root) / "restored.sqlite", create=True) as db:
                db.restore(output)
                if result != db.snapshot():
                    raise ValueError("Synthetic restore mismatch")
            scores = [s["report"]["coverage_percent"]
                      for row in result["sessions"].values() for s in row["scores"]]
            print(f"Synthetic {order}: {len(before['sessions'])} provisional sessions, "
                  f"{len(before['candidates'])} possible match. After review and restore: "
                  f"{len(result['receipts'])} receipts, {len(result['sessions'])} sessions, "
                  f"coverage scores (%) {scores}.")


if __name__ == "__main__":
    run()
