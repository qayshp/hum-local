from contextlib import redirect_stdout
import csv
from io import StringIO
import json
import struct
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID
from zlib import crc32

from hum_local.att_trace import FIELDS, analyze, main
from hum_local.protocol import characteristic
from test_history_archive import classic


FILE_COMMAND = characteristic(6, 1)
FILE_DATA = characteristic(6, 2)
DEVICE_PARAMETERS = characteristic(4, 2)
STREAM_CONTROL = characteristic(1, 4)
RAW_SENSOR = characteristic(1, 1)
ACL_HANDLE = 0x0B
CONNECTION_FRAME = 7


def att(frame, opcode, value, uuid=None, *, direction=None, channel=0x21,
        acl=ACL_HANDLE, connection_frame=CONNECTION_FRAME, fields=None):
    row = {
        "frame.number": str(frame),
        "frame.time_relative": f"{frame / 1000:.9f}",
        "bthci_acl.chandle": f"0x{acl:04x}",
        "bthci_acl.connect_in": str(connection_frame),
        "hci_h4.direction": "" if direction is None else str(direction),
        "btatt.opcode": f"0x{opcode:02x}",
        "btatt.handle": f"0x{channel:04x}",
        "btatt.characteristic_uuid128": uuid or "",
        "btatt.value": value.hex(":") if isinstance(value, bytes) else value,
    }
    row.update(fields or {})
    return row


def file_command(frame, value, **kwargs):
    return att(frame, 0x12, value, FILE_COMMAND, direction=0, **kwargs)


def file_data(frame, value, **kwargs):
    return att(frame, 0x1B, value, FILE_DATA, direction=1, channel=0x25, **kwargs)


def events(report, kind):
    return [item for item in report["events"] if item["event"] == kind]


class AttTraceTests(TestCase):
    def test_fields_match_the_tshark_column_order(self):
        self.assertEqual(FIELDS, (
            "frame.number", "frame.time_relative", "bthci_acl.chandle", "bthci_acl.connect_in",
            "hci_h4.direction", "hci_h1.direction", "packetlogger.type", "btatt.opcode",
            "btatt.handle", "btatt.uuid128", "btatt.characteristic_uuid128", "btatt.uuid16", "btatt.value",
        ))

    def test_file_commands_replies_and_a_crc_complete_transfer(self):
        capture = classic()
        rows = [
            file_command(10, "00:00"),
            att(11, 0x1B, "ff:00", FILE_COMMAND, direction=1),
            att(12, 0x52, "0101", FILE_COMMAND, fields={"hci_h1.direction": "0"}),
            att(13, 0x1D, "ff:00:02:00", FILE_COMMAND, fields={"hci_h1.direction": "1"}),
            att(14, 0x12, "02:01", FILE_COMMAND, fields={"packetlogger.type": "0x02"}),
            att(15, 0x1B, "ff:00", FILE_COMMAND, fields={"packetlogger.type": "0x03"}),
            file_command(16, "03"),
            file_data(17, capture[:5]),
            att(18, 0x1B, "ff:00", FILE_COMMAND, direction=1),
            file_data(19, capture[5:]),
            file_command(20, "04"),
            att(21, 0x1B, "ff:01", FILE_COMMAND, direction=1),
            file_command(22, "00:01"),
        ]
        report = analyze(iter(rows))
        self.assertEqual([(item["frame"], item["operation"]) for item in events(report, "file_command")],
                         [(10, "open"), (12, "count"), (14, "select"), (16, "stream"),
                          (20, "erase"), (22, "close")])
        replies = {item["frame"]: item for item in events(report, "file_reply")}
        self.assertEqual(replies[13]["status"], 0)
        self.assertEqual(replies[13]["pending_count"], 2)
        self.assertEqual(replies[21]["status"], 1)
        transfers = events(report, "file_transfer")
        self.assertEqual([(item["result"], item["file_sha256"]) for item in transfers],
                         [("complete", sha256(capture).hexdigest())])
        for item in report["events"]:
            self.assertEqual((item["connection_handle"], item["connection_frame"]),
                             (ACL_HANDLE, CONNECTION_FRAME))
        self.assertNotIn(capture.hex(), json.dumps(report))

    def test_ambiguous_replies_do_not_get_attributed_to_the_latest_command(self):
        report = analyze([
            file_command(10, "00:00"),
            file_command(11, "01:01"),
            att(12, 0x1B, "ff:00:02:00", FILE_COMMAND, direction=1),
            file_command(13, "00:00"),
            att(14, 0x1B, "ff:00", FILE_COMMAND, direction=1),
            file_command(15, "01:01"),
            att(16, 0x1B, "ff:00:01:00", FILE_COMMAND, direction=1),
        ])
        replies = {item["frame"]: item for item in events(report, "file_reply")}
        self.assertEqual(replies[12]["status"], 0)
        self.assertNotIn("request_frame", replies[12])
        self.assertNotIn("pending_count", replies[12])
        self.assertEqual((replies[16]["request_frame"], replies[16]["pending_count"]), (15, 1))

    def test_bad_crc_incomplete_and_oversized_transfers(self):
        capture = classic()
        for result, payload in (("bad_crc", capture[:-1] + bytes([capture[-1] ^ 1])),
                                ("incomplete", capture[:10]),
                                ("invalid_length", bytes.fromhex("010201280000"))):
            with self.subTest(result=result):
                report = analyze([
                    file_command(10, "00:00"),
                    att(11, 0x1B, "ff:00", FILE_COMMAND, direction=1),
                    file_command(12, "02:01"),
                    att(13, 0x1B, "ff:00", FILE_COMMAND, direction=1),
                    file_command(14, "03"),
                    att(15, 0x1B, "ff:00", FILE_COMMAND, direction=1),
                    file_data(16, payload),
                    file_command(17, "00:01"),
                ])
                transfers = events(report, "file_transfer")
                self.assertEqual([item["result"] for item in transfers], [result])
                self.assertIsNone(transfers[0].get("file_sha256"))

    def test_connection_epoch_prevents_combining_chunks_after_a_handle_is_reused(self):
        capture = classic()
        report = analyze([
            file_command(10, "03"),
            file_data(11, capture[:9]),
            file_data(13, capture[9:], connection_frame=12),
            file_command(14, "03", connection_frame=12),
            file_data(15, capture, connection_frame=12),
        ])
        transfers = {(item["connection_frame"], item["result"]): item
                     for item in events(report, "file_transfer")}
        self.assertEqual(set(transfers), {(CONNECTION_FRAME, "incomplete"), (12, "complete")})
        self.assertEqual(transfers[(12, "complete")]["file_sha256"], sha256(capture).hexdigest())

    def test_scope_frame_range_and_explicit_handle_map(self):
        rows = [
            att(10, 0x12, "0000", direction=0),
            att(11, 0x12, "0201", direction=0),
            att(12, 0x12, "0201", direction=0, acl=ACL_HANDLE + 1),
            att(13, 0x12, "0001", direction=0),
        ]
        self.assertEqual(events(analyze(rows), "file_command"), [])
        report = analyze(rows, connection=ACL_HANDLE, handle_map={0x21: FILE_COMMAND},
                         first_frame=11, last_frame=12)
        self.assertEqual([(item["frame"], item["operation"]) for item in events(report, "file_command")],
                         [(11, "select")])

    def test_conflicting_direction_or_characteristics_do_not_create_commands(self):
        rows = [
            att(10, 0x12, "04", FILE_COMMAND, direction=0, fields={"hci_h1.direction": "1"}),
            att(11, 0x12, "04", FILE_COMMAND, direction=0, fields={"btatt.uuid128": STREAM_CONTROL}),
            att(12, 0x12, "04", STREAM_CONTROL, direction=0),
            att(13, 0x12, "04", direction=0, fields={"btatt.uuid16": "0x2902"}),
            att(14, 0x12, "00:01", FILE_COMMAND, direction=0),
        ]
        report = analyze(rows, connection=ACL_HANDLE, handle_map={0x21: FILE_COMMAND})
        self.assertEqual(report["ambiguous_packets"], 4)
        self.assertEqual([(item["frame"], item["operation"]) for item in events(report, "file_command")],
                         [(14, "close")])

    def test_rejects_a_value_handle_map_without_a_connection(self):
        with self.assertRaisesRegex(ValueError, "explicit connection"):
            analyze([], handle_map={0x21: FILE_COMMAND})

    def test_rejects_a_value_handle_map_across_reconnection(self):
        with self.assertRaisesRegex(ValueError, "one HCI connection"):
            analyze([file_command(10, "03"), file_command(20, "03", connection_frame=19)],
                    connection=ACL_HANDLE, handle_map={0x21: FILE_COMMAND})

    def test_discovery_pairs_identify_writes_with_blank_uuids_and_ignore_cccd(self):
        pairs = [token for name in (RAW_SENSOR, STREAM_CONTROL)
                 for token in (UUID(name).hex, UUID(name).bytes[::-1].hex())]
        discovery = att(10, 0x09, "", direction=1, fields={
            "btatt.handle": "0x0002,0x0003,0x0005,0x0006",
            "btatt.uuid128": ",".join(pairs), "btatt.uuid16": "0x2803,0x2803,0x2803",
        })
        subscription = att(12, 0x12, "", FILE_COMMAND, direction=0, channel=0x23,
                           fields={"btatt.uuid16": "0x2902"})
        write = att(13, 0x52, "01003201", direction=0, channel=0x06)
        report = analyze([discovery, subscription, write], first_frame=12)
        self.assertEqual([(item["event"], item["frame"]) for item in report["events"]],
                         [("stream_control", 13)])
        self.assertTrue(report["events"][0]["enabled"])

        bad = dict(discovery, **{"btatt.uuid128": ",".join(pairs[:-1] + [UUID(FILE_COMMAND).hex])})
        report = analyze([bad, write])
        self.assertEqual(report["events"], [])
        self.assertEqual(report["ambiguous_packets"], 1)

    def test_rejects_out_of_order_or_repeated_frames(self):
        for next_frame in (10, 11):
            with self.subTest(next_frame=next_frame):
                with self.assertRaisesRegex(ValueError, "increasing frame order"):
                    analyze([file_command(11, "00:00"), file_command(next_frame, "00:01")])

    def test_malformed_value_and_unrelated_trace_fields_do_not_escape(self):
        unknown_data = "fictional-device-identifier"
        report = analyze([
            att(10, 0x12, "04:not-hex", FILE_COMMAND, direction=0),
            att(11, 0x12, "00:00", direction=0,
                fields={"btatt.uuid128": FILE_COMMAND, "bluetooth.src": unknown_data}),
            att(12, 0x12, "04", characteristic(7, 1), direction=0),
        ])
        self.assertEqual([(item["frame"], item["operation"]) for item in events(report, "file_command")],
                         [(11, "open")])
        output = json.dumps(report)
        self.assertNotIn("04:not-hex", output)
        self.assertNotIn(unknown_data, output)

    def test_motor_flags_stream_control_and_raw_sensor_counts(self):
        sensor = struct.pack("<H9h", 139, *range(-4, 5))
        report = analyze([
            att(10, 0x1B, "21:01:00", DEVICE_PARAMETERS, direction=1, channel=0x23),
            att(11, 0x1D, "21:00:01:09", DEVICE_PARAMETERS, direction=1, channel=0x23),
            att(12, 0x52, "01:00:32:01", STREAM_CONTROL, direction=0, channel=0x24),
            att(13, 0x1B, sensor, RAW_SENSOR, direction=1, channel=0x28),
            att(14, 0x1B, b"\x00", RAW_SENSOR, direction=1, channel=0x28),
            att(15, 0x12, "01:00:32:01", STREAM_CONTROL, direction=1, channel=0x24),
            att(16, 0x1B, "21:01", DEVICE_PARAMETERS, direction=1, channel=0x23),
        ])
        self.assertEqual([(item["frame"], item["session_active"], item["motor_on"])
                          for item in events(report, "motor")], [(10, True, False), (11, False, True)])
        self.assertEqual([item["frame"] for item in events(report, "stream_control")], [12])
        self.assertEqual([(item["connection_handle"], item["connection_frame"],
                           item["raw_sensor_notifications"], item["valid_raw_sensor_notifications"])
                          for item in report["sensor_counts"]], [(ACL_HANDLE, CONNECTION_FRAME, 2, 1)])
        output = json.dumps(report)
        self.assertNotIn(sensor.hex(), output)
        self.assertNotIn(sensor.hex(":"), output)

    def test_live_evidence_preserves_original_bytes_and_link_provenance(self):
        sensor = struct.pack("<H9h", 65535, *range(-4, 5))
        scales = b"\x43" + struct.pack("<3f", 0.5, 61.0, 0.4)
        offsets = b"\x42\x03" + struct.pack("<3f", 0.0, 1.0, 2.0)
        rows = [
            att(10, 0x1B, "21:01:01:09", DEVICE_PARAMETERS, direction=1),
            att(11, 0x52, "01:00:32:01", STREAM_CONTROL, direction=0),
            att(12, 0x1D, sensor, RAW_SENSOR, direction=1, channel=0x28),
            att(13, 0x1B, scales, DEVICE_PARAMETERS),
            att(14, 0x1B, offsets, DEVICE_PARAMETERS),
            att(15, 0x1B, b"\x22\x00", DEVICE_PARAMETERS, direction=1),
            att(21, 0x1B, "ff", RAW_SENSOR, direction=1, connection_frame=20),
            att(22, 0x1B, sensor, RAW_SENSOR, direction=0, connection_frame=20),
        ]
        report = analyze(rows, include_live=True)
        self.assertEqual([event["event"] for event in report["events"]], [
            "motor", "stream_control", "raw_motion", "sensor_scales_reply",
            "magnetometer_calibration_reply", "raw_motion",
        ])
        self.assertEqual([event["raw_hex"] for event in report["events"]],
                         ["21010109", "01003201", sensor.hex(), scales.hex(), offsets.hex(), "ff"])
        first, second = events(report, "raw_motion")
        self.assertEqual(first, {
            "event": "raw_motion", "frame": 12, "elapsed_s": 0.012, "connection_handle": ACL_HANDLE,
            "connection_frame": CONNECTION_FRAME, "tick": 65535, "raw_hex": sensor.hex(),
            "characteristic_uuid": RAW_SENSOR, "attribute_handle": 0x28,
            "att_opcode": 0x1D, "hci_direction": 1,
        })
        self.assertEqual((second["connection_frame"], second["tick"]), (20, None))
        self.assertEqual(events(report, "magnetometer_calibration_reply")[0]["component"], 3)
        self.assertIsNone(events(report, "sensor_scales_reply")[0]["hci_direction"])
        self.assertEqual(report["ambiguous_packets"], 1)
        self.assertEqual(report["sensor_counts"], analyze(rows)["sensor_counts"])

    def test_cli_live_evidence_binds_packets_to_input_fingerprint(self):
        with TemporaryDirectory() as directory:
            capture = Path(directory) / "capture.tsv"
            with capture.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, FIELDS, delimiter="\t")
                writer.writeheader()
                writer.writerow(att(10, 0x1B, "21:01:01", DEVICE_PARAMETERS, direction=1))
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(main([str(capture), "--tsv", "--live-evidence"]), 0)
            report = json.loads(output.getvalue())
            self.assertEqual(report["capture_sha256"], sha256(capture.read_bytes()).hexdigest())
            self.assertEqual(events(report, "motor")[0]["raw_hex"], "210101")


class AttTraceExportTests(TestCase):
    def assert_artifact(self, destination, event, original, suffix):
        relative = event["exported_file"]
        path = PurePosixPath(relative)
        self.assertFalse(path.is_absolute())
        self.assertNotIn("..", path.parts)
        self.assertNotIn("\\", relative)
        self.assertEqual(path.name, sha256(original).hexdigest() + suffix)
        artifact = destination.joinpath(*path.parts)
        self.assertEqual(artifact.read_bytes(), original)
        return artifact

    def test_saves_exact_frames_once_per_connection_epoch(self):
        capture = classic()
        rows = [
            file_command(10, "03"), file_data(11, capture[:7]), file_data(12, capture[7:]),
            file_command(13, "03"), file_data(14, capture),
            file_command(21, "03", connection_frame=20), file_data(22, capture, connection_frame=20),
        ]
        with TemporaryDirectory() as directory:
            destination = Path(directory) / "export"
            for transfer in events(analyze(rows), "file_transfer"):
                self.assertNotIn("exported_file", transfer)
                self.assertNotIn("export_status", transfer)
            self.assertFalse(destination.exists())

            transfers = events(analyze(rows, export_to=destination), "file_transfer")
            self.assertEqual([item["result"] for item in transfers], ["complete"] * 3)
            self.assertEqual([item["export_status"] for item in transfers], ["saved", "already_saved", "saved"])
            first, duplicate, later = [self.assert_artifact(destination, item, capture, ".brush")
                                       for item in transfers]
            self.assertEqual(first, duplicate)
            self.assertNotEqual(first, later)
            self.assertEqual({path for path in destination.rglob("*") if path.is_file()}, {first, later})

            repeated = events(analyze(rows, export_to=destination), "file_transfer")
            self.assertEqual([item["export_status"] for item in repeated], ["already_saved"] * 3)

    def test_cli_exports_crc_complete_unrecognized_layout_as_bin(self):
        frame = bytes([0xfe]) + classic()[1:-4]
        capture = frame + struct.pack("<I", crc32(frame))
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "trace.tsv"
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=FIELDS, delimiter="\t")
                writer.writeheader()
                writer.writerows([file_command(10, "03"), file_data(11, capture)])
            destination = root / "export"
            output = StringIO()
            with redirect_stdout(output):
                main([str(path), "--tsv", "--export-to", str(destination)])
            report = json.loads(output.getvalue())
            digest = sha256(path.read_bytes()).hexdigest()
            self.assertEqual(report["capture_sha256"], digest)
            transfer, = events(report, "file_transfer")
            self.assertTrue(transfer["exported_file"].startswith(digest[:16] + "-link-"))
            self.assertEqual((transfer["result"], transfer["family"], transfer["export_status"]),
                             ("complete", "unrecognized layout", "saved"))
            self.assert_artifact(destination, transfer, capture, ".bin")

    def test_invalid_incomplete_or_conflicting_evidence_creates_no_artifact(self):
        capture = classic()
        corrupted = capture[:-1] + bytes([capture[-1] ^ 1])
        candidates = (
            ("bad_crc", file_data(11, corrupted)),
            ("incomplete", file_data(11, capture[:10])),
            ("direction", file_data(11, capture, fields={"hci_h1.direction": "0"})),
            ("uuid", file_data(11, capture, fields={"btatt.uuid128": RAW_SENSOR})),
        )
        for reason, data in candidates:
            with self.subTest(reason=reason), TemporaryDirectory() as directory:
                destination = Path(directory) / "export"
                transfers = events(analyze([file_command(10, "03"), data], export_to=destination), "file_transfer")
                expected = "bad_crc" if reason == "bad_crc" else "incomplete"
                self.assertEqual([item["result"] for item in transfers], [expected])
                self.assertNotIn("exported_file", transfers[0])
                self.assertFalse(any(path.is_file() for path in destination.rglob("*")))

    def test_a_conflicting_existing_artifact_is_preserved(self):
        capture = classic()
        rows = [file_command(10, "03"), file_data(11, capture)]
        with TemporaryDirectory() as directory:
            destination = Path(directory) / "export"
            transfer, = events(analyze(rows, export_to=destination), "file_transfer")
            artifact = self.assert_artifact(destination, transfer, capture, ".brush")
            artifact.write_bytes(b"original destination contents")

            with self.assertRaises((OSError, ValueError)):
                analyze(rows, export_to=destination)
            self.assertEqual(artifact.read_bytes(), b"original destination contents")
            self.assertEqual({path for path in destination.rglob("*") if path.is_file()}, {artifact})

    def test_same_link_in_different_captures_keeps_separate_provenance(self):
        capture = classic()
        rows = [file_command(10, "03"), file_data(11, capture)]
        with TemporaryDirectory() as directory:
            destination = Path(directory)
            paths = []
            for fingerprint in ("a" * 64, "b" * 64):
                report = analyze(rows, export_to=destination, capture_sha256=fingerprint)
                export, = events(report, "file_transfer")
                paths.append(self.assert_artifact(destination, export, capture, ".brush"))
                self.assertEqual(export["export_status"], "saved")
            self.assertNotEqual(paths[0].parent, paths[1].parent)

    def test_export_can_be_retried_after_local_write_failure(self):
        capture = classic()
        rows = [file_command(10, "03"), file_data(11, capture)]
        with TemporaryDirectory() as directory:
            destination = Path(directory)
            with patch("hum_local.history_probe.os.fsync", side_effect=OSError("storage error")):
                with self.assertRaisesRegex(OSError, "storage error"):
                    analyze(rows, export_to=destination)
            self.assertFalse(any(path.is_file() for path in destination.rglob("*")))
            export, = events(analyze(rows, export_to=destination), "file_transfer")
            self.assertEqual(export["export_status"], "saved")
            self.assert_artifact(destination, export, capture, ".brush")
