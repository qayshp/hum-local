import struct
import unittest
from zlib import crc32

from hum_local.stored_file import StoredFileError, decode_stored_file


def fixture(family, version, count, body, *, status=0, period=500):
    payload = struct.pack("<IBHH", 1700000000, status, count, period) + body
    file = struct.pack("<BBI", family, version, len(payload)) + payload
    return file + struct.pack("<I", crc32(file))


class StoredFileTests(unittest.TestCase):
    def test_classic_single_record_and_crc(self):
        # Synthetic sample with signed angle bounds and unsigned channel value 255.
        file = bytes.fromhex("01021200000000f15365000100f40101a65a00ff0203040538dcfc00")
        item = decode_stored_file(file)
        self.assertEqual(item.family, "Classic")
        self.assertEqual(item.timestamp_seconds, 1700000000)
        self.assertEqual(item.active_time_ms, 500)
        self.assertEqual(item.samples[0].angles_degrees, (-180, 180, 0))
        self.assertEqual(item.samples[0].scaled_channels, (1275, 10, 15, 20, 25))
        self.assertIsNone(item.samples[0].secondary_flag)
        self.assertEqual(item, decode_stored_file(file[:-4], with_crc=False))

    def test_glimmer_masks_restart_for_partial_block(self):
        body = bytes([0x81, 0x02]) + bytes(8 * 8) + bytes([0x01, 0x01]) + bytes(8)
        item = decode_stored_file(fixture(3, 1, 9, body))
        self.assertEqual(item.sample_span_ms, 4500)
        self.assertEqual(item.active_time_ms, 1500)
        self.assertEqual([i for i, s in enumerate(item.samples) if s.active], [0, 7, 8])
        self.assertEqual([i for i, s in enumerate(item.samples) if s.secondary_flag], [1, 8])

    def test_adopt_summary_and_empty_session(self):
        item = decode_stored_file(fixture(4, 1, 240, struct.pack("<H", 20)))
        self.assertEqual((item.sample_span_ms, item.active_time_ms, item.samples), (120000, 110000, ()))
        self.assertEqual(decode_stored_file(fixture(4, 1, 0, b"")).active_time_ms, 0)

    def test_nonzero_status_retains_header_without_time_estimate(self):
        item = decode_stored_file(fixture(1, 2, 4, b"", status=1))
        self.assertEqual(item.header_status, 1)
        self.assertIsNone(item.active_time_ms)
        self.assertIsNone(item.sample_span_ms)

    def test_reject_malformed_files_and_other_protocols(self):
        good = fixture(1, 2, 0, b"")
        for bad in (
            good[:-1], good + b"extra", good[:-1] + bytes([good[-1] ^ 1]),
            fixture(3, 1, 1, b""), fixture(1, 2, 1, b"\x01\x5b" + bytes(7)),
            fixture(4, 1, 1, b"\x02\0"), fixture(1, 1, 0, b""),
            fixture(2, 1, 0, b""), fixture(1, 2, 1, b"", period=250),
            bytes.fromhex("0501"), struct.pack("<BBI", 1, 2, 10241),
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(StoredFileError):
                    decode_stored_file(bad)


if __name__ == "__main__":
    unittest.main()
