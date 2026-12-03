import struct
import unittest
from types import SimpleNamespace

from hum_local.legacy_history import decode_legacy_record, peek_legacy
from hum_local.protocol import characteristic


HEADER = struct.pack("<BIIHH", 1, 0xDEADBEEF, 1700000000, 9, 500)
PACKETS = [
    struct.pack("<BHB8H", 2, 0, 0b10000111, 0x6ABC, 0x0001, 0, 0xDFFF, 0, 0, 0, 0xFA12),
    struct.pack("<BHB8H", 2, 1, 0xff, 0x8FFF, *([0x1111] * 7)),
]


class LegacyDecodingTests(unittest.TestCase):
    def test_multifragment_record_and_summary(self):
        result = decode_legacy_record(HEADER, PACKETS).to_dict()
        self.assertEqual(result["timestamp_utc"], "2023-11-14T22:13:20+00:00")
        self.assertEqual(result["crc"], 0xDEADBEEF)
        self.assertEqual(result["duration_ms"], 4500)
        self.assertEqual(result["motor_on_ms"], 2500)
        self.assertEqual(result["motor_on_primary_zone_ms"],
                         {"LoIncExt": 500, "LoMolLeOcc": 500, "UpIncInt": 500, "UpMolLeOcc": 500})
        self.assertEqual(len(result["samples"]), 9)
        self.assertEqual(result["samples"][2]["primary_zone"], None)
        self.assertEqual(result["samples"][3]["primary_zone"], "UpMolRiInt")
        self.assertEqual(result["samples"][-1]["offset_ms"], 4000)

    def test_rejects_partial_duplicate_and_malformed_values(self):
        for header, packets in ((HEADER, PACKETS[:1]), (HEADER[1:], PACKETS),
                                (b"\x02" + HEADER[1:], PACKETS), (HEADER, [PACKETS[0]] * 2),
                                (HEADER, [PACKETS[0], PACKETS[1][:-1]])):
            with self.subTest(header=header), self.assertRaises(ValueError):
                decode_legacy_record(header, packets)


class FakeClient:
    def __init__(self):
        self.chars = {characteristic(5, i): SimpleNamespace(uuid=characteristic(5, i), properties=props)
                      for i, props in enumerate((["read"], ["indicate"], ["write"]), start=1)}
        self.services = SimpleNamespace(get_characteristic=self.chars.get)
        self.writes = []
        self.counts = [2, 2]
        self.headers = [HEADER, HEADER]
        self.receive = None

    async def read_gatt_char(self, channel, *, use_cached):
        assert channel.uuid == characteristic(5, 1) and not use_cached
        return struct.pack("<H", self.counts.pop(0))

    async def start_notify(self, channel, receive):
        assert channel.uuid == characteristic(5, 2)
        self.receive = receive

    async def stop_notify(self, _):
        self.receive = None

    async def write_gatt_char(self, channel, payload, *, response):
        assert channel.uuid == characteristic(5, 3) and response
        self.writes.append(payload)
        if payload == b"\x03":
            self.receive(None, self.headers.pop(0))
        else:
            assert payload[0] == 4 and len(payload) == 3
            index = int.from_bytes(payload[1:], "little")
            self.receive(None, PACKETS[1 - index])  # A stale, wrong-index reply.
            self.receive(None, PACKETS[index])


class LegacyPeekTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_head_and_equality_checks(self):
        client = FakeClient()
        result = (await peek_legacy(client)).to_dict()
        self.assertEqual((result["pending_count_before"], result["pending_count_after"]), (2, 2))
        self.assertEqual(result["sample_count"], 9)
        self.assertEqual(client.writes, [b"\x03", b"\x04\0\0", b"\x04\x01\0", b"\x03"])
        self.assertIsNone(client.receive)

    async def test_detect_changes_to_count_or_head(self):
        for field, value in (("counts", [2, 1]), ("headers", [HEADER, HEADER[:-1] + b"\x40"])):
            with self.subTest(field=field):
                client = FakeClient()
                setattr(client, field, value)
                with self.assertRaisesRegex(ValueError, "changed"):
                    await peek_legacy(client)
                self.assertIsNone(client.receive)

    async def test_empty_and_files_capable_handles_receive_no_writes(self):
        client = FakeClient()
        client.counts = [0]
        with self.assertRaisesRegex(ValueError, "pending"):
            await peek_legacy(client)
        client.chars[characteristic(6, 1)] = object()
        with self.assertRaisesRegex(ValueError, "Files"):
            await peek_legacy(client)
        self.assertEqual(client.writes, [])

    async def test_timeout_unsubscribes(self):
        client = FakeClient()

        async def no_reply(*args, **kwargs):
            pass

        client.write_gatt_char = no_reply
        with self.assertRaises(TimeoutError):
            await peek_legacy(client, timeout=0.01)
        self.assertIsNone(client.receive)
