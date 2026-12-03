import io
import json
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zlib import crc32

from hum_local.stored_file import ActivityInterval, decode_stored_file, main, summarize_activity


def file_bytes(family, count, body, status=0):
    payload = struct.pack("<IBHH", 1700000000, status, count, 500) + body
    record = struct.pack("<BBI", family, 2 if family == 1 else 1, len(payload)) + payload
    return record + struct.pack("<I", crc32(record))


def masked_record(family, count, masks):
    body = bytearray()
    for block, mask in enumerate(masks):
        body.append(mask)
        if family == 3:
            body.append(0xff)
        body += bytes(8 * min(8, count - block * 8))
    return file_bytes(family, count, body)


class StoredActivityTests(unittest.TestCase):
    def test_replays_native_checked_indices_across_blocks(self):
        # The Android native verifier retains indices 0, 7, and 8 for these masks.
        for family in (1, 3):
            with self.subTest(family=family):
                record = decode_stored_file(masked_record(family, 9, [0x81, 0x01]))
                summary = summarize_activity(record)
                self.assertEqual(summary.intervals, (ActivityInterval(True, 0, 500),
                                                      ActivityInterval(False, 500, 3500),
                                                      ActivityInterval(True, 3500, 4500)))
                self.assertEqual(summary.active_bout_count, 2)
                self.assertEqual(summary.longest_active_bout_ms, 1000)
                self.assertEqual(summary.inactive_time_ms, 3000)
                self.assertEqual((summary.internal_pause_count, summary.internal_pause_time_ms), (1, 3000))
                self.assertEqual(record.active_time_ms + summary.inactive_time_ms, record.sample_span_ms)

    def test_edge_inactivity_is_visible_and_excluded_from_internal_pauses(self):
        # 00 11 00 1 00
        summary = summarize_activity(decode_stored_file(masked_record(1, 9, [0x4c, 0])))
        self.assertEqual(summary.active_bout_count, 2)
        self.assertEqual(summary.inactive_time_ms, 3000)
        self.assertEqual((summary.internal_pause_count, summary.internal_pause_time_ms), (1, 1000))
        self.assertEqual(summary.intervals[0], ActivityInterval(False, 0, 1000))
        self.assertEqual(summary.intervals[-1], ActivityInterval(False, 3500, 4500))

    def test_empty_and_uninterrupted_and_all_inactive(self):
        for count, masks, active, longest, inactive in ((0, [], 0, 0, 0), (2, [255], 1, 1000, 0),
                                                        (2, [0], 0, 0, 1000)):
            with self.subTest(count=count, masks=masks):
                summary = summarize_activity(decode_stored_file(masked_record(1, count, masks)))
                self.assertEqual(summary.active_bout_count, active)
                self.assertEqual(summary.longest_active_bout_ms, longest)
                self.assertEqual(summary.inactive_time_ms, inactive)
                self.assertEqual(summary.internal_pause_count, 0)

    def test_incomplete_and_count_only_records_do_not_invent_runs(self):
        self.assertIsNone(summarize_activity(decode_stored_file(file_bytes(1, 4, b"", status=1))))
        self.assertIsNone(summarize_activity(decode_stored_file(file_bytes(4, 10, b"\x02\x00"))))

    def test_decoder_json_has_timing_and_field_order_with_samples(self):
        with tempfile.TemporaryDirectory() as root:
            archive = Path(root) / "fixture.brush"
            archive.write_bytes(file_bytes(1, 1, b"\x01" + struct.pack("<3b5B", -1, 2, 3, 1, 2, 3, 4, 5)))
            for switches in ([], ["--samples"]):
                output = io.StringIO()
                with patch.object(sys, "argv", ["decoder", str(archive), *switches]), redirect_stdout(output):
                    main()
                report = json.loads(output.getvalue())
                self.assertEqual(report["activity"]["longest_active_bout_ms"], 500)
                if switches:
                    sample = report["samples"][0]
                    fields = report["sample_fields"]
                    self.assertEqual(dict(zip(fields["angles_degrees"], sample["angles_degrees"])),
                                     {"roll": -2, "pitch": 4, "yaw": 6})
                    self.assertEqual(dict(zip(fields["scaled_channels"], sample["scaled_channels"])),
                                     {"std_acc_x": 5, "std_acc_y": 10, "std_acc_z": 15,
                                      "std_acc_x_plus_acc_y": 20, "std_acc_y_plus_acc_z": 25})
                    self.assertEqual(report["activity"]["intervals"], [{"active": True, "start_ms": 0, "end_ms": 500}])
                else:
                    self.assertNotIn("samples", report)
                    self.assertNotIn("intervals", report["activity"])
