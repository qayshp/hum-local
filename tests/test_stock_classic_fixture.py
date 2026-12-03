from hashlib import sha256
from pathlib import Path
from runpy import run_path
from unittest import TestCase
from zlib import crc32

from hum_local.stored_file import decode_stored_file, summarize_activity


LAB = Path(__file__).resolve().parents[1] / "tools" / "bluetooth-lab"
stock_classic_frame = run_path(str(LAB / "stock_classic_fixture.py"))["stock_classic_frame"]


class StockClassicFixtureTests(TestCase):
    def test_transport_bytes_and_stored_activity(self):
        frame = stock_classic_frame()
        self.assertEqual(len(frame), 320)
        self.assertEqual(sha256(frame).hexdigest(),
                         "03c6b9d51dd8cd90dfadfbe3229fe6cf61b50fd5d4af361a3f8bf2861c7f4b9b")
        self.assertEqual(crc32(frame[:-4]), int.from_bytes(frame[-4:], "little"))
        record = decode_stored_file(frame)
        self.assertEqual((record.family, record.version, record.header_status), ("Classic", 2, 0))
        self.assertEqual(record.timestamp_seconds, 1796233406)
        self.assertEqual((record.sample_count, record.sample_period_ms), (37, 500))
        self.assertEqual((record.active_time_ms, record.sample_span_ms), (16000, 18500))
        intervals = summarize_activity(record).intervals
        self.assertEqual([(item.active, item.start_ms, item.end_ms) for item in intervals], [
            (True, 0, 4500), (False, 4500, 5500), (True, 5500, 12000),
            (False, 12000, 13500), (True, 13500, 18500),
        ])
        self.assertEqual(record.samples[0].angles_degrees, (-64, -10, 38))
        self.assertEqual(record.samples[10].scaled_channels, (25, 100, 55, 145, 105))
        self.assertEqual(record.samples[-1].angles_degrees, (-28, 68, 66))
        active = [sample for sample in record.samples if sample.active]
        for axis in zip(*(sample.angles_degrees for sample in active)):
            self.assertLess(min(axis), 0)
            self.assertGreater(max(axis), 0)
        for channel in zip(*(sample.scaled_channels for sample in active)):
            self.assertGreater(len(set(channel)), 1)

    def test_redating_changes_only_timestamp_and_checksum(self):
        original = stock_classic_frame()
        for timestamp in (0, 0xFFFFFFFF):
            with self.subTest(timestamp=timestamp):
                frame = stock_classic_frame(timestamp)
                self.assertEqual(frame[:6], original[:6])
                self.assertEqual(frame[10:-4], original[10:-4])
                self.assertEqual(decode_stored_file(frame).timestamp_seconds, timestamp)
        for invalid in (-1, 0x100000000, 1.5, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                stock_classic_frame(invalid)
