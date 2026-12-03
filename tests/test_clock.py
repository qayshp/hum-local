from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from hum_local.cli import parser
from hum_local.clock import sync_clock, utc_calendar_fields
from hum_local.protocol import characteristic


class BrushClock(IsolatedAsyncioTestCase):
    def test_utc_calendar_fields_and_range(self):
        local = datetime(2024, 3, 1, 0, 1, 2, 999999, tzinfo=timezone(timedelta(hours=5, minutes=30)))
        self.assertEqual(utc_calendar_fields(local), bytes((24, 2, 29, 18, 31, 2)))
        for instant in (datetime(2024, 1, 1), datetime(1999, 1, 1, tzinfo=timezone.utc),
                        datetime(2256, 1, 1, tzinfo=timezone.utc)):
            with self.subTest(instant=instant), self.assertRaises(ValueError):
                utc_calendar_fields(instant)
        self.assertEqual(parser().parse_args(["sync-clock", "explicit-id"]).identifier, "explicit-id")

    @staticmethod
    def client(mode_byte=0):
        props = {characteristic(4, 1): SimpleNamespace(properties=["read"]),
                 characteristic(4, 2): SimpleNamespace(properties=["write", "notify"])}
        versions = bytes(11) + bytes([mode_byte]) + bytes(4)
        return SimpleNamespace(services=SimpleNamespace(get_characteristic=props.get), is_connected=True,
                               read_gatt_char=AsyncMock(return_value=versions), start_notify=AsyncMock(),
                               stop_notify=AsyncMock(), write_gatt_char=AsyncMock())

    async def test_subscribe_before_time_sampling_and_require_matching_ack(self):
        client = self.client()
        instant = datetime(2026, 12, 2, 21, 8, 55, 1234, tzinfo=timezone.utc)
        def now(tz):
            client.start_notify.assert_awaited_once()
            self.assertEqual(tz, timezone.utc)
            return instant

        async def respond(channel, payload, *, response):
            cb = client.start_notify.await_args.args[1]
            cb(channel, b"\x21\x01\x00")
            self.assertEqual(payload, bytes.fromhex("331a0c02150837"))
            self.assertTrue(response)
            cb(channel, b"\x33")

        client.write_gatt_char.side_effect = respond
        with patch("hum_local.clock.datetime") as clock:
            clock.now.side_effect = now
            receipt = await sync_clock(client)
        self.assertEqual(receipt, {"sent_utc": "2026-12-02T21:08:55+00:00", "acknowledged": True})
        client.write_gatt_char.assert_awaited_once()
        client.stop_notify.assert_awaited_once()

    async def test_bootloader_and_unacknowledged_writes(self):
        client = self.client(0x55)
        with self.assertRaisesRegex(ValueError, "normal brush firmware"):
            await sync_clock(client)
        client.write_gatt_char.assert_not_awaited()
        client = self.client()
        async def when_subscribing(channel, cb):
            cb(channel, b"\x33")  # stale notification before we send anything
        client.start_notify.side_effect = when_subscribing
        with self.assertRaisesRegex(TimeoutError, "unconfirmed"):
            await sync_clock(client, timeout=0.02)
        client.write_gatt_char.assert_awaited_once()
        client.stop_notify.assert_awaited_once()
