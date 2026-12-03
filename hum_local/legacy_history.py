"""Inspect the first session from the legacy Kolibree Brushing service."""

import asyncio
import struct
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from .history import records_count
from .protocol import characteristic


ZONES = (
    "LoMolLeOcc", "LoMolLeExt", "LoMolLeInt", "LoMolRiOcc",
    "LoMolRiExt", "LoMolRiInt", "LoIncExt", "LoIncInt",
    "UpMolLeOcc", "UpMolLeExt", "UpMolLeInt", "UpMolRiOcc",
    "UpMolRiExt", "UpMolRiInt", "UpIncExt", "UpIncInt",
)


@dataclass(frozen=True)
class RecordHeader:
    crc: int
    timestamp_unix_s: int
    sample_count: int
    period_ms: int

    @property
    def packet_count(self):
        return (self.sample_count + 7) // 8


def decode_header(value: bytes) -> RecordHeader:
    if len(value) != 13 or value[0] != 1:
        raise ValueError("Expected a 13-byte legacy header with type 01.")
    return RecordHeader(*struct.unpack_from("<IIHH", value, 1))


@dataclass(frozen=True)
class LegacySample:
    offset_ms: int
    motor_on: bool
    zone_word: int
    primary_zone: str | None


@dataclass(frozen=True)
class LegacyRecord:
    header: RecordHeader
    samples: tuple[LegacySample, ...]

    def to_dict(self):
        h = self.header
        zone_time = Counter()
        for sample in self.samples:
            if sample.motor_on and sample.primary_zone is not None:
                zone_time[sample.primary_zone] += h.period_ms
        return {
            **asdict(h),
            "timestamp_utc": datetime.fromtimestamp(h.timestamp_unix_s, timezone.utc).isoformat(),
            "duration_ms": h.sample_count * h.period_ms,
            "motor_on_ms": sum(s.motor_on for s in self.samples) * h.period_ms,
            "motor_on_primary_zone_ms": dict(zone_time),
            "samples": [asdict(s) for s in self.samples],
        }


def decode_legacy_record(header: bytes, packets) -> LegacyRecord:
    meta = decode_header(header)
    samples = []
    packets = list(packets)
    if len(packets) != meta.packet_count:
        raise ValueError(f"Expected {meta.packet_count} packets, received {len(packets)}.")
    for index, value in enumerate(packets):
        if len(value) != 20 or value[0] != 2:
            raise ValueError(f"Expected a 20-byte type 02 packet at index {index}.")
        packet_index, motor_mask, *words = struct.unpack_from("<HB8H", value, 1)
        if packet_index != index:
            raise ValueError(f"Expected packet index {index}, received {packet_index}.")
        for slot, word in enumerate(words[:meta.sample_count - index * 8]):
            primary = ZONES[word >> 12] if word else None
            samples.append(LegacySample(len(samples) * meta.period_ms, bool(motor_mask & (1 << slot)),
                                        word, primary))
    return LegacyRecord(meta, tuple(samples))


@dataclass(frozen=True)
class LegacyPeek:
    record: LegacyRecord
    pending_count_before: int
    pending_count_after: int

    def to_dict(self):
        return {**self.record.to_dict(), "pending_count_before": self.pending_count_before,
                "pending_count_after": self.pending_count_after}


async def peek_legacy(client, *, timeout=8.0) -> LegacyPeek:
    """Read the queue head, then verify its header and pending count remain the same."""
    if client.services.get_characteristic(characteristic(6, 1)) is not None:
        raise ValueError("This handle uses the Files service for history.")
    indication = client.services.get_characteristic(characteristic(5, 2))
    command = client.services.get_characteristic(characteristic(5, 3))
    if indication is None or not {"notify", "indicate"}.intersection(indication.properties):
        raise ValueError("Legacy brushing record indications are unavailable.")
    if command is None or not {"write", "write-without-response"}.intersection(command.properties):
        raise ValueError("Legacy brushing record requests are unavailable.")
    before = await records_count(client)
    if not before:
        raise ValueError("No legacy brushing records are pending.")

    pending = None
    expected_tag = None
    expected_index = None

    def receive(_, value):
        if pending is None or pending.done() or not value or value[0] != expected_tag:
            return
        if expected_index is not None and len(value) >= 3:
            if int.from_bytes(value[1:3], "little") != expected_index:
                return
        pending.set_result(bytes(value))

    async def request(payload, tag, index=None):
        nonlocal pending, expected_tag, expected_index
        expected_tag, expected_index = tag, index
        pending = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(timeout):
                await client.write_gatt_char(command, payload, response="write" in command.properties)
                return await pending
        finally:
            pending = None

    await client.start_notify(indication, receive)
    try:
        header = await request(b"\x03", 1)
        packets = []
        for index in range(decode_header(header).packet_count):
            packet = await request(struct.pack("<BH", 4, index), 2, index)
            packets.append(packet)
        record = decode_legacy_record(header, packets)
        check_header = await request(b"\x03", 1)
        after = await records_count(client)
        if check_header != header or before != after:
            raise ValueError("Pending count or queue head changed while reading the legacy record.")
        return LegacyPeek(record, before, after)
    finally:
        await client.stop_notify(indication)
