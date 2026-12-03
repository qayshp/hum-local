"""Annotate an offline Bluetooth ATT capture with verified Hum protocol names."""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass, field
from hashlib import file_digest, sha256
from io import StringIO
import json
from math import isfinite
from pathlib import Path
import re
import subprocess
from uuid import UUID
from zlib import crc32

from .history_probe import save_frame
from .motor import decode_motor_status
from .protocol import characteristic
from .sensors import decode_raw
from .stored_file import decode_stored_file


FIELDS = (
    "frame.number", "frame.time_relative", "bthci_acl.chandle", "bthci_acl.connect_in",
    "hci_h4.direction", "hci_h1.direction", "packetlogger.type", "btatt.opcode", "btatt.handle",
    "btatt.uuid128", "btatt.characteristic_uuid128", "btatt.uuid16", "btatt.value",
)
CHANNEL_UUIDS = {channel: characteristic(*position) for position, channel in {
    (1, 1): "sensors", (1, 4): "stream_control", (4, 2): "parameters",
    (6, 1): "file_command", (6, 2): "file_data",
}.items()}
CHANNELS = {uuid: channel for channel, uuid in CHANNEL_UUIDS.items()}
WRITES = (0x12, 0x52)
NOTIFICATIONS = (0x1B, 0x1D)
FILE_REQUESTS = {b"\x00\x00": "open", b"\x00\x01": "close", b"\x03": "stream", b"\x04": "erase"}
FILE_TYPES = {1: "Classic", 2: "Plaqless", 3: "Glint", 4: "Pulse Adopt"}
PARAMETER_EVENTS = {
    (0x22, 1): "battery_query", (0x33, 7): "clock_set", (0x43, 1): "sensor_scales_query",
    (0x50, 1): "mode_query", (0x50, 2): "mode_set",
}


def _number(text):
    return int(text, 16) if text.lower().startswith("0x") else int(text)


def _hex_bytes(text):
    return bytes.fromhex(text.replace(":", "").replace("-", ""))


def _uuid(text):
    # Generated handle UUIDs and UUID bytes in the wire representation differ in byte order.
    raw = _hex_bytes(text)
    normal = str(UUID(bytes=raw))
    reverse = str(UUID(bytes=raw[::-1]))
    return reverse if normal not in CHANNELS and reverse in CHANNELS else normal


def _direction(row):
    directions = {_number(row[key]) for key in ("hci_h4.direction", "hci_h1.direction") if row.get(key)}
    if row.get("packetlogger.type"):
        packet_type = _number(row["packetlogger.type"])
        if packet_type in (2, 3):
            directions.add(packet_type - 2)
    return directions


@dataclass(frozen=True)
class Packet:
    frame: int
    time: float
    connection: int
    connection_frame: int | None
    opcode: int
    channel: str
    value: bytes
    attribute_handle: int
    hci_direction: int | None

    @property
    def writing(self):
        return self.opcode in WRITES

    @property
    def key(self):
        return self.connection, self.connection_frame

    def event(self, name, **fields):
        return dict(event=name, frame=self.frame, elapsed_s=self.time,
                    connection_handle=self.connection, connection_frame=self.connection_frame, **fields)

    def live_fields(self):
        return dict(raw_hex=self.value.hex(), characteristic_uuid=CHANNEL_UUIDS[self.channel],
                    attribute_handle=self.attribute_handle, att_opcode=self.opcode,
                    hci_direction=self.hci_direction)


@dataclass
class Transfer:
    start: Packet
    last: Packet
    data: bytearray = field(default_factory=bytearray)

    def result(self, status, **extra):
        return self.last.event("file_transfer", request_frame=self.start.frame, result=status,
                               bytes=len(self.data), **extra)

    def receive(self, packet):
        self.last = packet
        self.data.extend(packet.value)
        if len(self.data) < 6:
            return None
        size = int.from_bytes(self.data[2:6], "little")
        if size > 10240 or len(self.data) > size + 10:
            return self.result("invalid_length", payload_bytes=size)
        if len(self.data) < size + 10:
            return None
        if crc32(self.data[:-4]) != int.from_bytes(self.data[-4:], "little"):
            return self.result("bad_crc", payload_bytes=size)
        metadata = {}
        try:
            record = decode_stored_file(self.data)
            metadata = dict(family=record.family, record_status=record.header_status,
                            motor_on_ms=record.active_time_ms)
        except ValueError:
            metadata["family"] = "unrecognized layout"
        return self.result("complete", file_sha256=sha256(self.data).hexdigest(),
                           payload_bytes=size, **metadata)


def _export_frame(root, capture_sha256, transfer, result):
    connection, epoch = transfer.start.key
    prefix = f"{capture_sha256[:16]}-" if capture_sha256 is not None else ""
    start = f"from-{epoch}" if epoch is not None else "unknown-start"
    name = f"{prefix}link-{connection:04x}-{start}"
    folder = root / name
    if folder.resolve() != folder:
        raise ValueError(f"The trace archive folder {name!r} resolves to another path.")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    suffix = ".bin" if result["family"] == "unrecognized layout" else ".brush"
    path = folder / (result["file_sha256"] + suffix)
    frame = bytes(transfer.data)
    status = "already_saved"
    if not (path.exists() or path.is_symlink()):
        try:
            save_frame(path, frame, retryable=True)
            status = "saved"
        except FileExistsError:
            # A concurrent export may have published this digest.
            pass
    if path.is_symlink() or not path.is_file() or path.stat().st_size != len(frame) or path.read_bytes() != frame:
        raise FileExistsError(f"A different file already exists at {path}. Choose a different archive folder.")
    result.update(exported_file=path.relative_to(root).as_posix(), export_status=status)


@dataclass
class FileState:
    pending: tuple[Packet, str] | None = None
    reply_uncertain: bool = False
    transfer: Transfer | None = None

    def receive(self, packet, events, export_to, capture_sha256):
        value = packet.value
        if packet.channel == "file_data":
            if not packet.writing and self.transfer is not None:
                result = self.transfer.receive(packet)
                if result is not None:
                    if export_to is not None and result["result"] == "complete":
                        _export_frame(export_to, capture_sha256, self.transfer, result)
                    events.append(result)
                    self.transfer = None
            return
        if packet.writing:
            operation = FILE_REQUESTS.get(value, "unknown")
            details = {}
            if len(value) == 2 and value[0] in (1, 2):
                operation = "count" if value[0] == 1 else "select"
                details["file_type"] = FILE_TYPES.get(value[1], "unknown")
            if self.transfer is not None:
                events.append(self.transfer.result("incomplete"))
            self.transfer = Transfer(packet, packet) if operation == "stream" else None
            if self.pending is not None:
                # A late status notification could be the reply to either command.
                self.reply_uncertain = True
            elif operation == "open":
                self.reply_uncertain = False
            self.pending = (packet, operation) if not self.reply_uncertain else None
            events.append(packet.event("file_command", operation=operation, **details))
            return

        details = {"status": value[1] if len(value) >= 2 else None}
        if self.pending is not None:
            requested, operation = self.pending
            details.update(request_frame=requested.frame, operation=operation)
            if operation == "count" and len(value) >= 4 and details["status"] == 0:
                count = int.from_bytes(value[2:4], "little", signed=True)
                if count >= 0:
                    details["pending_count"] = count
        self.pending = None
        events.append(packet.event("file_reply", **details))


def _discovery(row):
    """Read TShark's paired 128-bit characteristic declarations when the fields agree."""
    types = row.get("btatt.uuid16", "").split(",")
    raw = row.get("btatt.uuid128", "")
    if not raw or not all(_number(value) == 0x2803 for value in types if value) or not any(types):
        return {}
    handles = [_number(value) for value in row.get("btatt.handle", "").split(",")]
    uuids = [_hex_bytes(value) for value in raw.split(",")]
    if (len(handles) != len(uuids) or len(handles) % 2 or
            any(previous >= current for previous, current in zip(handles, handles[1:]))):
        raise ValueError("Unpaired characteristic discovery fields.")
    mapping = {}
    for handle, generated, wire in zip(handles[1::2], uuids[::2], uuids[1::2], strict=True):
        if len(wire) != 16 or generated != wire[::-1]:
            raise ValueError("Conflicting characteristic discovery UUID bytes.")
        mapping[handle] = _uuid(generated.hex())
    return mapping


def _resolve_channel(row, manual, discoveries):
    if row.get("btatt.uuid16"):
        if manual:
            raise ValueError("The mapped value handle identifies a standard attribute in this packet.")
        return None
    uuids = {_uuid(row[key]) for key in ("btatt.uuid128", "btatt.characteristic_uuid128") if row.get(key)}
    uuids.update(discoveries)
    if manual:
        uuids.add(manual)
    if len(uuids) > 1:
        raise ValueError("The value handle has conflicting UUID information.")
    return CHANNELS.get(uuids.pop()) if uuids else None


def _parameter(packet, events, include_live):
    value = packet.value
    if not value:
        return
    if packet.writing:
        event = PARAMETER_EVENTS.get((value[0], len(value)))
        if event:
            events.append(packet.event(event))
        elif len(value) == 2 and value[0] == 0x42 and value[1] in range(4):
            events.append(packet.event("magnetometer_calibration_query", component=value[1]))
    elif (status := decode_motor_status(value)) is not None:
        fields = packet.live_fields() if include_live else {}
        events.append(packet.event("motor", session_active=status.session_active, motor_on=status.motor_on,
                                   **fields))
    elif value[0] == 0x33:
        events.append(packet.event("clock_echo"))
    elif include_live and value[0] == 0x43 and len(value) == 13:
        events.append(packet.event("sensor_scales_reply", **packet.live_fields()))
    elif include_live and value[0] == 0x42 and len(value) == 14 and value[1] in range(4):
        events.append(packet.event("magnetometer_calibration_reply", component=value[1],
                                   **packet.live_fields()))


def _erase_evidence(events):
    replies = {event["request_frame"]: event for event in events
               if event["event"] == "file_reply" and "request_frame" in event}
    transfers = {event["request_frame"]: event for event in events if event["event"] == "file_transfer"}
    commands = {}
    evidence = []
    for event in events:
        if event["event"] != "file_command":
            continue
        link = event["connection_handle"], event["connection_frame"]
        selection, stream = commands.get(link, (None, None))
        commands[link] = stream, event
        if event["operation"] != "erase":
            continue

        erase_frame = event["frame"]
        reply = replies.get(erase_frame, {})
        item = {"connection_handle": link[0], "connection_frame": link[1],
                "erase_request_frame": erase_frame, "erase_reply_frame": reply.get("frame"),
                "erase_status": reply.get("status"), "select_request_frame": None,
                "stream_request_frame": None, "transfer_frame": None,
                "file_result": "missing_selection"}
        evidence.append(item)
        if (link[1] is None or selection is None or stream is None or selection["operation"] != "select"
                or selection.get("file_type") != "Classic" or stream["operation"] != "stream"):
            continue

        select_frame, stream_frame = selection["frame"], stream["frame"]
        transfer = transfers.get(stream_frame)
        if transfer is not None and transfer["bytes"] == 0:
            transfer = None  # An attempted stream with no captured file-data bytes.
        item.update(select_request_frame=select_frame, stream_request_frame=stream_frame,
                    transfer_frame=transfer["frame"] if transfer else None)
        select_reply, stream_reply = replies.get(select_frame, {}), replies.get(stream_frame, {})
        if (select_reply.get("status") != 0 or not select_frame < select_reply["frame"] < stream_frame
                or stream_reply.get("status") != 0 or not stream_frame < stream_reply["frame"] < erase_frame):
            item["file_result"] = "unpaired_status"
        elif transfer is None:
            item["file_result"] = "missing_transfer"
        elif transfer["result"] != "complete":
            item["file_result"] = transfer["result"]
        elif stream_frame < transfer["frame"] < erase_frame:
            item.update(file_result="crc_verified", file_sha256=transfer["file_sha256"])
            if "exported_file" in transfer:
                item["exported_file"] = transfer["exported_file"]
        else:
            item["file_result"] = "missing_transfer"
    return evidence


def analyze(rows, *, connection=None, handle_map=None, first_frame=None, last_frame=None, export_to=None,
            capture_sha256=None, include_live=False):
    """Analyze one row per ATT packet, scoped by HCI handle and connection frame when available."""
    if handle_map and connection is None:
        raise ValueError("An explicit connection is required with a value-handle map.")
    if capture_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", capture_sha256):
        raise ValueError("The capture fingerprint must be a lowercase SHA-256 digest.")
    if export_to is not None:
        export_to = export_to.resolve()
    counts, sensors, files, events = Counter(), {}, {}, []
    learned, mapped_epochs = {}, set()
    previous_frame = 0
    for row in rows:
        try:
            opcode = _number(row.get("btatt.opcode", ""))
        except ValueError:
            counts["ambiguous_packets"] += 1
            continue
        if opcode not in (*WRITES, *NOTIFICATIONS, 0x09):
            continue
        try:
            frame = _number(row.get("frame.number", ""))
            handle = _number(row.get("bthci_acl.chandle", ""))
            epoch = row.get("bthci_acl.connect_in")
            epoch = _number(epoch) if epoch else None
        except ValueError:
            counts["ambiguous_packets"] += 1
            continue
        if (connection is not None and handle != connection) or (last_frame is not None and frame > last_frame):
            continue
        in_range = first_frame is None or frame >= first_frame
        if not in_range and opcode != 0x09:
            continue
        if frame <= previous_frame:
            raise ValueError("The capture rows must be in increasing frame order.")
        previous_frame = frame
        if handle_map and in_range:
            mapped_epochs.add(epoch)
            if len(mapped_epochs) > 1:
                raise ValueError("Limit the frame range to one HCI connection before applying a value-handle map.")
        key = handle, epoch
        try:
            time = float(row.get("frame.time_relative", ""))
            direction = _direction(row)
            expected = 0 if opcode in WRITES else 1
            if not isfinite(time) or (direction and direction != {expected}):
                raise ValueError("Invalid time or direction.")
            if opcode == 0x09:
                for attr, uuid in _discovery(row).items():
                    learned.setdefault((key, attr), set()).add(uuid)
                continue
            attr_handle = _number(row.get("btatt.handle", ""))
            channel = _resolve_channel(row, (handle_map or {}).get(attr_handle), learned.get((key, attr_handle), ()))
            value = _hex_bytes(row.get("btatt.value", ""))
        except ValueError:
            counts["ambiguous_packets"] += int(in_range)
            continue
        if channel is None:
            if value:
                counts["unmapped_value_packets"] += 1
            continue
        counts["mapped_packets"] += 1
        packet = Packet(frame, time, handle, epoch, opcode, channel, value, attr_handle,
                        expected if direction else None)
        if channel in ("file_command", "file_data"):
            files.setdefault(packet.key, FileState()).receive(packet, events, export_to, capture_sha256)
        elif channel == "parameters":
            _parameter(packet, events, include_live)
        elif channel == "stream_control" and packet.writing and len(value) == 4:
            if value[0] in (0, 1) and value[1] == 0 and value[3] in (0, 1):
                fields = packet.live_fields() if include_live else {}
                events.append(packet.event("stream_control", enabled=bool(value[0]), rate_selector=value[2],
                                           right_handed=bool(value[3]), **fields))
        elif channel == "sensors" and not packet.writing:
            totals = sensors.setdefault(packet.key, [0, 0])
            totals[0] += 1
            totals[1] += len(value) == 20
            if include_live:
                tick = decode_raw(value).tick if len(value) == 20 else None
                events.append(packet.event("raw_motion", tick=tick, **packet.live_fields()))

    for state in files.values():
        if state.transfer is not None:
            events.append(state.transfer.result("incomplete"))
    events.sort(key=lambda event: event["frame"])
    report = dict(events=events, erase_evidence=_erase_evidence(events), mapped_packets=counts["mapped_packets"],
                  unmapped_value_packets=counts["unmapped_value_packets"], ambiguous_packets=counts["ambiguous_packets"],
                  sensor_counts=[dict(connection_handle=key[0], connection_frame=key[1],
                                      raw_sensor_notifications=values[0], valid_raw_sensor_notifications=values[1])
                                 for key, values in sensors.items()])
    if capture_sha256 is not None:
        report["capture_sha256"] = capture_sha256
    return report


def _tsv(source):
    reader = csv.DictReader(source, delimiter="\t", strict=True)
    if not reader.fieldnames or set(FIELDS) - set(reader.fieldnames):
        raise ValueError("Missing expected TShark field headers. See the ATT trace guide.")
    return reader


def _tshark(path, executable):
    result = subprocess.run(
        [executable, "-n", "-2", "-r", str(path), "-Y", "btatt", "-T", "fields",
         "-E", "header=y", "-E", "separator=/t", "-E", "quote=d", "-E", "occurrence=a",
         *(part for field in FIELDS for part in ("-e", field))],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if result.returncode != 0:
        raise ValueError(f"TShark exited with status {result.returncode}. {result.stderr.strip()[:500]}")
    return StringIO(result.stdout)


def _manual_mapping(entries):
    mapping = {}
    for entry in entries:
        handle, sep, identifier = entry.partition("=")
        if not sep:
            raise ValueError("Use HANDLE=SERVICE/CHARACTERISTIC or HANDLE=UUID for each mapping.")
        if "/" in identifier:
            service, item = identifier.split("/", 1)
            identifier = characteristic(int(service, 16), int(item, 16))
        uuid = _uuid(identifier)
        handle = _number(handle)
        if uuid not in CHANNELS or not (0 < handle <= 0xFFFF) or handle in mapping:
            raise ValueError("Use a supported characteristic and one mapping per nonzero value handle.")
        mapping[handle] = uuid
    return mapping


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="saved capture or, with --tsv, saved TShark fields")
    parser.add_argument("--tshark", default="tshark", help="TShark executable for capture input")
    parser.add_argument("--tsv", action="store_true", help="read a pre-exported fields table")
    parser.add_argument("--connection", type=_number, help="HCI connection handle, such as 0x0040")
    parser.add_argument("--from-frame", type=int, help="first frame to include")
    parser.add_argument("--to-frame", type=int, help="last frame to include")
    parser.add_argument("--map", action="append", default=[], help="explicit ATT value handle, such as 0x12=06/01")
    parser.add_argument("--export-to", type=Path, help="save CRC-complete file transfers in this private directory")
    parser.add_argument("--live-evidence", action="store_true",
                        help="include original motor, motion, stream and calibration values in the private JSON report")
    args = parser.parse_args(argv)
    try:
        kwargs = dict(connection=args.connection, handle_map=_manual_mapping(args.map),
                      first_frame=args.from_frame, last_frame=args.to_frame, export_to=args.export_to,
                      include_live=args.live_evidence)
        if args.export_to is not None or args.live_evidence:
            with args.path.open("rb") as original:
                kwargs["capture_sha256"] = file_digest(original, "sha256").hexdigest()
        if args.tsv:
            with args.path.open(encoding="utf-8-sig", newline="") as source:
                report = analyze(_tsv(source), **kwargs)
        else:
            report = analyze(_tsv(_tshark(args.path, args.tshark)), **kwargs)
    except (csv.Error, OSError, ValueError) as error:
        parser.exit(1, f"Could not analyze the ATT capture. {error}\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
