from base64 import b64encode
from contextlib import redirect_stdout
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.timeline import STORED_ACTIVITY_FIELDS, UNRECOGNIZED_STORED, main, report_columns, timeline
from hum_local.transport import handle_alias
from test_stored_activity import file_bytes, masked_record
from test_timeline_archive import unrecognized_frame, write_archive


class TimelineStoredActivityTests(TestCase):
    def test_preserves_same_activity_from_capture_archive_and_phone_backup(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            captures = root / "captures"
            alias = handle_alias("fictional loose handle")
            (captures / alias).mkdir(parents=True)
            frame = masked_record(1, 8, [0x66])
            capture = captures / alias / "session.brush"
            capture.write_bytes(frame)
            same = root / "same-handle.sqlite3"
            write_archive(same, "fictional loose handle", frame)
            other = root / "other-handle.sqlite3"
            write_archive(other, "fictional archived handle", frame)

            sample = Path(__file__).parent / "fixtures" / "portable-iphone-history.json"
            snapshot = json.loads(sample.read_bytes())
            snapshot["recordings"][0].update(frame_base64=b64encode(frame).decode(), sha256=sha256(frame).hexdigest())
            phone = root / "phone.json"
            phone.write_text(json.dumps(snapshot), encoding="utf-8")
            sources = [capture, same, other, phone]
            originals = {source: source.read_bytes() for source in sources}
            options = dict(archives=(same, other), iphone_coach=phone)

            columns = report_columns(iphone_coach=True, include_activity=True, include_surfaces=True)
            rows = timeline(captures, **options, include_activity=True, include_surfaces=True)
            records = [dict(zip(columns, values, strict=True)) for values in rows]
            by_file = {row["file"]: row for row in records if row["stored_span_seconds"] is not None}
            self.assertEqual(set(by_file), {"session.brush", f"{other} (receipt 1)", str(phone)})
            for row in by_file.values():
                self.assertEqual(row["active_seconds"], 2)
                self.assertEqual(tuple(row[field] for field in STORED_ACTIVITY_FIELDS), (4, 2, 1, 1, 2, 1))
                self.assertIsNone(row["surface_times"])
            unavailable = [row for row in records if row["stored_span_seconds"] is None]
            self.assertEqual(len(unavailable), 3)
            self.assertTrue(all(row[field] is None for row in unavailable for field in STORED_ACTIVITY_FIELDS))
            self.assertEqual({source: source.read_bytes() for source in sources}, originals)

    def test_cli_keeps_zero_and_counts_glimmer_but_leaves_unavailable_fields_empty(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            captures = root / "imaginary"
            captures.mkdir()
            frames = {
                "paused.brush": masked_record(3, 2, [0]),
                "status.brush": file_bytes(1, 2, b"", status=1),
                "adopt.brush": file_bytes(4, 4, b"\x01\x00"),
                "unknown.brush": unrecognized_frame(),
            }
            for name, frame in frames.items():
                (captures / name).write_bytes(frame)
            out = StringIO()
            with redirect_stdout(out):
                main([str(root), "--stored-activity"])

            report = csv.DictReader(StringIO(out.getvalue()))
            self.assertEqual(report.fieldnames, list(report_columns(include_activity=True)))
            rows = {row["file"]: row for row in report}
            paused = rows["paused.brush"]
            self.assertEqual((paused["source"], paused["active_seconds"]), ("stored Glimmer", "0.0"))
            self.assertEqual(tuple(paused[field] for field in STORED_ACTIVITY_FIELDS),
                             ("1.0", "1.0", "0", "0.0", "0", "0.0"))
            for name in ("status.brush", "adopt.brush", "unknown.brush"):
                self.assertTrue(all(rows[name][field] == "" for field in STORED_ACTIVITY_FIELDS))
            self.assertEqual(rows["adopt.brush"]["active_seconds"], "1.5")
            self.assertEqual(rows["unknown.brush"]["source"], UNRECOGNIZED_STORED)
            self.assertTrue(all(len(row) == len(report_columns()) for row in timeline(root)))

            frame = frames["paused.brush"]
            (captures / "bad.brush").write_bytes(frame[:-1] + bytes([frame[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "CRC32 mismatch"):
                timeline(root, include_activity=True)
