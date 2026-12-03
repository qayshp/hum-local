from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase
import zlib

from hum_local.checkups import add_checkup
from hum_local.timeline import timeline
from test_timeline_ios_realm import realm_row, run_timeline, write_rows


def sample_png(color):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes((0, *color)))) + chunk(b"IEND", b""))


class CheckupTimeline(TestCase):
    def test_keeps_displayed_values_and_multiple_images_with_one_session(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            front, side = root / "front.png", root / "side.png"
            front.write_bytes(sample_png((36, 67, 100)))
            side.write_bytes(sample_png((150, 71, 28)))
            archive = root / "checkups.sqlite3"
            add_checkup(archive, person="Adult A", recorded_at="2026-12-03T08:01:00-08:00",
                        duration="1:42", coverage="0", screenshots=(front, side))
            unknown = root / "another.png"
            unknown.write_bytes(sample_png((170, 100, 71)))
            add_checkup(archive, person="", recorded_at="2026-12-03", duration="", coverage="",
                        screenshots=(unknown,))
            iph = root / "iphone.jsonl"
            write_rows(iph, realm_row(1, createdByUserAt="2026-12-03T15:01:00Z", durationMs=110000))

            before = archive.read_bytes()
            rows = run_timeline("--checkups", archive, "--ios-realm", iph)
            self.assertEqual([row["source"] for row in rows],
                             ["iOS Realm", "Colgate check-up", "Colgate check-up"])
            known, unassigned = rows[1:]
            self.assertEqual((known["checkup_person"], known["checkup_duration_seconds"],
                              known["checkup_coverage_percent"], known["checkup_image"], known["checkup_image_count"]),
                             ("Adult A", "102", "0", "front.png", "2"))
            self.assertEqual((known["checkup_recorded_at"], known["active_seconds"],
                              known["start_utc"], known["ios_duration_ms"], known["checkup_row"]),
                             ("2026-12-03T08:01:00-08:00", "", "", "", "1"))
            self.assertEqual((unassigned["checkup_person"], unassigned["checkup_recorded_at"],
                              unassigned["checkup_duration_seconds"], unassigned["checkup_coverage_percent"]),
                             ("", "2026-12-03", "", ""))
            self.assertEqual(archive.read_bytes(), before)
            with self.assertRaisesRegex(ValueError, "A check-up archive was supplied more than once"):
                timeline(None, checkups=(archive, archive.resolve()))
