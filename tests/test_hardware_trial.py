import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from hum_local.hardware_trial import run_trial
from hum_local.protocol import characteristic
from test_file_transport import Brush
from test_stored_file import fixture


class TrialFixture:
    """Scripted GATT connections shared by trial and virtual lab client tests."""

    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.output = Path(scratch.name) / "trial"
        body = (b"\xff" + bytes(8 * 8)) * 8 + b"\x3f" + bytes(6 * 8)
        self.frame = fixture(1, 2, 70, body)
        self.sessions = []
        self.time = 100
        self.counts = [0, 0, 1, 1, 1, 1]
        self.messages = []
        self.scenario = "success"

    @asynccontextmanager
    async def connect(self, _identifier):
        number = len(self.sessions)
        client = Brush(self.frame, count=self.counts[number])
        self.sessions.append(client)
        versions = SimpleNamespace(uuid=characteristic(4, 1), properties=["read"])
        params = SimpleNamespace(uuid=characteristic(4, 2), properties=["notify"])

        async def read_gatt_char(channel, *, use_cached):
            self.assertEqual(channel, versions)
            return struct.pack("<BBHHH", 2, 0, 18, 3, 2) + bytes(9)

        client.services.get_characteristic = {
            versions.uuid: versions,
            params.uuid: params,
            client.command: client.get_char(client.command),
            client.data_channel: client.get_char(client.data_channel),
        }.get
        client.read_gatt_char = read_gatt_char
        start_notify = client.start_notify

        def motor_events(receive):
            if self.scenario == "disconnect":
                receive(params, bytes.fromhex("210101"))
                self.time += 3
                client.is_connected = False
                return
            for t, hex_packet in [(0, "210101"), (30.2, "210101"), (32, "210100"),
                                  (33, "210101"), (36, "210000")]:
                self.time = 100 + t
                receive(params, bytes.fromhex(hex_packet))

        async def subscribe(channel, receive):
            await start_notify(channel, receive)
            if channel == params:
                if self.scenario == "early":
                    receive(params, bytes.fromhex("210101"))
                else:
                    asyncio.get_running_loop().call_soon(motor_events, receive)

        client.start_notify = subscribe
        yield client


class TrialTests(TrialFixture, IsolatedAsyncioTestCase):
    async def trial(self):
        with patch("hum_local.cli.monotonic", lambda: self.time):
            report = await run_trial("synthetic", self.output, observe_seconds=75, queue_wait=1,
                                     queue_interval=0, emit=self.messages.append, connect=self.connect)
        self.assertEqual(json.loads((self.output / "report.json").read_text()), report)
        self.assertTrue(all("04" not in client.sends for client in self.sessions))
        return report

    async def test_complete_live_and_repeat_read(self):
        result = await self.trial()
        self.assertEqual(result["state"], "observed_and_repeatable")
        self.assertEqual(result["post_session_counts"], [0, 1])
        self.assertEqual(result["motor"]["observed_motor_s"], 35)
        self.assertEqual(result["motor"]["pause_events"], 1)
        self.assertEqual([step["area"] for step in result["motor"]["timed_prompts"]],
                         ["Upper right", "Upper left"])
        self.assertTrue(self.messages[0].startswith("Ready"))
        self.assertEqual(result["stored"]["stored_active_s"], 35)
        self.assertTrue(result["history"]["same_frame"])
        for item in ("first", "second"):
            self.assertEqual((self.output / "history" / (item + ".brush")).read_bytes(), self.frame)

    async def test_existing_queue_never_signals_ready_or_selects(self):
        self.counts = [2]
        report = await self.trial()
        self.assertEqual(report["initial_count"], 2)
        self.assertFalse(self.messages)
        self.assertNotIn("0201", self.sessions[0].sends)

    async def test_pre_ready_motor_event_preserves_log_and_stops_before_selection(self):
        self.scenario = "early"
        report = await self.trial()
        self.assertIn("before readiness", report["error"])
        self.assertFalse(report["motor"]["ready"])
        self.assertFalse(self.messages)
        self.assertEqual(len(self.sessions), 1)
        self.assertTrue((self.output / "motor.jsonl").is_file())

    async def test_disconnect_during_brushing_is_incomplete(self):
        self.scenario = "disconnect"
        report = await self.trial()
        self.assertIn("did not send", report["error"])
        self.assertIsNone(report["motor"]["end_utc"])
        self.assertEqual(len(self.sessions), 1)

    async def test_queue_growth_to_two_stops_before_selection(self):
        self.counts = [0, 2]
        report = await self.trial()
        self.assertEqual(report["post_session_counts"], [2])
        self.assertTrue(all("0201" not in client.sends for client in self.sessions))

    async def test_queue_wait_distinguishes_zero_from_an_unreadable_count(self):
        for observed_counts, error in (
            ([], "No queue count could be read"),
            ([0, 0], "All completed queue reads returned zero"),
        ):
            with self.subTest(observed_counts=observed_counts):
                self.output = self.output.with_name(f"counts-{len(observed_counts)}")
                self.sessions.clear()
                self.time = 100

                async def wait(_identifier, _connect, _wait, report, *, interval):
                    report["post_session_counts"].extend(observed_counts)
                    return None

                with patch("hum_local.hardware_trial.pending_after_session", side_effect=wait):
                    report = await self.trial()
                self.assertIn(error, report["error"])
                self.assertEqual(report["post_session_counts"], observed_counts)
                self.assertTrue(all("0201" not in client.sends for client in self.sessions))
