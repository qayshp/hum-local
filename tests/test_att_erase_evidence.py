from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hum_local.att_trace import analyze
from test_att_trace import ACL_HANDLE, CONNECTION_FRAME, FILE_COMMAND, att, file_command, file_data
from test_history_archive import classic


def file_reply(frame, data, **kwargs):
    return att(frame, 0x1B, data, FILE_COMMAND, direction=1, **kwargs)


def selection(fragment, *, start=12, file_type="01", connection_frame=CONNECTION_FRAME):
    link = {"connection_frame": connection_frame}
    rows = [
        file_command(start, f"02:{file_type}", **link),
        file_reply(start + 1, "02:00", **link),
        file_command(start + 2, "03", **link),
    ]
    if fragment:
        rows.append(file_data(start + 3, fragment[:8], **link))
    if len(fragment) > 8:
        rows.append(file_data(start + 4, fragment[8:], **link))
    rows.append(file_reply(start + 5, "03:00", **link))
    return rows


class AttEraseEvidenceTests(TestCase):
    def test_verified_file_and_erase_reply_are_reported_independently(self):
        frame = classic()
        for status in (0, 5, None):
            with self.subTest(erase_status=status):
                rows = selection(frame) + [file_command(18, "04")]
                if status is not None:
                    rows.append(file_reply(19, f"04:{status:02x}"))
                evidence, = analyze(rows)["erase_evidence"]
                self.assertEqual(evidence, {
                    "connection_handle": ACL_HANDLE,
                    "connection_frame": CONNECTION_FRAME,
                    "select_request_frame": 12,
                    "stream_request_frame": 14,
                    "transfer_frame": 16,
                    "erase_request_frame": 18,
                    "erase_reply_frame": None if status is None else 19,
                    "erase_status": status,
                    "file_result": "crc_verified",
                    "file_sha256": sha256(frame).hexdigest(),
                })

    def test_exported_paths_refer_to_each_verified_file_on_the_same_link(self):
        first = classic()
        second = classic(timestamp=1800000001)
        rows = selection(first) + [file_command(18, "04"), file_reply(19, "04:00")]
        rows += selection(second, start=20) + [file_command(26, "04"), file_reply(27, "04:00")]
        with TemporaryDirectory() as workspace:
            destination = Path(workspace)
            evidence = analyze(rows, export_to=destination)["erase_evidence"]
            self.assertEqual([item["erase_request_frame"] for item in evidence], [18, 26])
            for item, expected in zip(evidence, (first, second), strict=True):
                self.assertEqual(item["file_result"], "crc_verified")
                self.assertEqual(item["file_sha256"], sha256(expected).hexdigest())
                self.assertEqual((destination / item["exported_file"]).read_bytes(), expected)
            self.assertNotEqual(evidence[0]["exported_file"], evidence[1]["exported_file"])

    def test_captured_bad_short_or_missing_file_has_no_digest_attribution(self):
        frame = classic()
        bad_crc = frame[:-1] + bytes([frame[-1] ^ 0x80])
        for reason, fragment, transfer_frame in (
            ("bad_crc", bad_crc, 16),
            ("incomplete", frame[:10], 16),
            ("missing_transfer", b"", None),
        ):
            with self.subTest(reason=reason):
                rows = selection(fragment) + [file_command(18, "04"), file_reply(19, "04:00")]
                evidence, = analyze(rows)["erase_evidence"]
                self.assertEqual(evidence["file_result"], reason)
                self.assertEqual(evidence["select_request_frame"], 12)
                self.assertEqual(evidence["stream_request_frame"], 14)
                self.assertEqual(evidence["transfer_frame"], transfer_frame)
                self.assertEqual(evidence["erase_status"], 0)
                self.assertNotIn("file_sha256", evidence)
                self.assertNotIn("exported_file", evidence)

    def test_complete_data_without_successful_select_and_stream_replies_is_unpaired(self):
        for reply_frame, replacement in ((13, None), (17, None), (13, "02:07"), (17, "03:07")):
            with self.subTest(reply_frame=reply_frame, replacement=replacement):
                rows = selection(classic())
                if replacement is None:
                    rows = [row for row in rows if row["frame.number"] != str(reply_frame)]
                else:
                    for row in rows:
                        if row["frame.number"] == str(reply_frame):
                            row["btatt.value"] = replacement
                rows += [file_command(18, "04")]
                evidence, = analyze(rows)["erase_evidence"]
                self.assertEqual(evidence["file_result"], "unpaired_status")
                self.assertEqual(evidence["transfer_frame"], 16)
                self.assertNotIn("file_sha256", evidence)

    def test_prior_transfer_must_be_classic_immediate_and_on_a_verified_epoch(self):
        frame = classic()
        for reason, selected, erased in (
            ("different file type", selection(frame, file_type="02"), file_command(20, "04")),
            ("intervening command", selection(frame) + [file_command(18, "01:01"), file_reply(19, "01:00:01:00")],
             file_command(20, "04")),
            ("reused HCI handle", selection(frame), file_command(20, "04", connection_frame=19)),
            ("unknown connection epoch", selection(frame, connection_frame=""),
             file_command(20, "04", connection_frame="")),
        ):
            with self.subTest(reason=reason):
                evidence, = analyze(selected + [erased])["erase_evidence"]
                self.assertEqual(evidence["file_result"], "missing_selection")
                self.assertIsNone(evidence["select_request_frame"])
                self.assertIsNone(evidence["stream_request_frame"])
                self.assertIsNone(evidence["transfer_frame"])
                self.assertNotIn("file_sha256", evidence)
