import asyncio
from contextlib import ExitStack, asynccontextmanager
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


MOTOR = characteristic(4, 2)
RAW = characteristic(1, 1)
CONTROL = characteristic(1, 4)
VERSIONS = characteristic(4, 1)
ON = bytes.fromhex("210101")
PAUSED = bytes.fromhex("210100")
ENDED = bytes.fromhex("210000")
SCALES = {"accel": 0.5, "gyro": 0.25, "magnetometer": 2.0}
BAD = b"cut"


def sample(number):
    return struct.pack("<H9h", number, 14, -22, 39, 11, 4, -12, 30, -3, 7)


class MotionTrialTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.prepare(Path(self.enterContext(TemporaryDirectory())))

    def prepare(self, root):
        self.root = root
        self.directory = self.root / "trial"
        body = (b"\xff" + bytes(64)) * 8 + b"\x3f" + bytes(48)
        self.frame = fixture(1, 2, 70, body)
        self.messages = []
        self.links = []
        self.operations = []
        self.time = 100.0

    async def run_fake(self, *, hand="right", stale=None, no_motion=False, disconnected=False, missing=(),
                       no_scales=False, cleanup_failure=False, disconnected_after_end=False):
        self.time = 100.0

        @asynccontextmanager
        async def connect(identifier):
            self.assertEqual(identifier, "fictional-hum")
            index = len(self.links)
            client = Brush(self.frame, count=0 if index == 0 else 1)
            self.links.append(client)
            notifications = client.start_notify
            unsubscribe = client.stop_notify
            file_write = client.write_gatt_char
            channels = {channel: client.get_char(channel) for channel in (client.command, client.data_channel)}
            if index == 0:
                channels.update({uuid: SimpleNamespace(uuid=uuid, properties=properties)
                                 for uuid, properties in ((VERSIONS, ["read"]), (MOTOR, ["notify", "write"]),
                                                          (RAW, ["notify"]), (CONTROL, ["write-without-response"]))
                                 if uuid not in missing})
            client.services.get_characteristic = channels.get
            scale_attempted = False

            async def read(target, *, use_cached):
                self.assertEqual(target.uuid, VERSIONS)
                return struct.pack("<BBHHH", 2, 0, 18, 3, 2) + bytes(9)

            async def subscribe(target, callback):
                self.operations.append((index, "subscribe", target.uuid))
                await notifications(target, callback)
                if stale == "before" and target.uuid == MOTOR and (hand is None or scale_attempted):
                    callback(target, PAUSED)

            async def release(target):
                self.operations.append((index, "unsubscribe", target.uuid))
                await unsubscribe(target)

            async def write(target, value, *, response):
                nonlocal scale_attempted
                self.operations.append((index, "write", target.uuid, value))
                if target.uuid == MOTOR:
                    self.assertEqual(value, b"\x43")
                    scale_attempted = True
                    if no_scales:
                        raise OSError("Synthetic scale reply unavailable")
                    scale_reply = b"\x43" + struct.pack("<3f", *SCALES.values())
                    client.handlers[MOTOR](target, scale_reply)
                elif target.uuid == CONTROL:
                    self.assertFalse(response)
                    if not value[0] and cleanup_failure:
                        raise OSError("Synthetic stream disable failed")
                else:
                    await file_write(target, value, response=response)

            client.read_gatt_char = read
            client.start_notify = subscribe
            client.stop_notify = release
            client.write_gatt_char = write
            self.operations.append((index, "connect"))
            try:
                yield client
            finally:
                self.operations.append((index, "disconnect"))

        def session():
            client = self.links[0]

            def notify(elapsed, channel, payload):
                self.time = 100 + elapsed
                callback = client.handlers.get(channel)
                if callback is not None:
                    callback(SimpleNamespace(uuid=channel), payload)

            notify(0, RAW, sample(0))
            if stale == "after":
                notify(0, MOTOR, PAUSED)
            notify(1, MOTOR, ON)
            notify(2, RAW, BAD if no_motion else sample(16))
            notify(3, RAW, BAD)
            if disconnected:
                client.is_connected = False
                return
            notify(4, RAW, BAD if no_motion else sample(18))
            notify(4.5, RAW, BAD if no_motion else sample(25))
            notify(12, MOTOR, PAUSED)
            notify(13, RAW, sample(40))
            notify(15, MOTOR, ON)
            notify(16, RAW, BAD if no_motion else sample(78))
            notify(39, MOTOR, ENDED)
            if disconnected_after_end:
                client.is_connected = False

        def emit(message):
            self.messages.append(message)
            if message.startswith("Ready"):
                asyncio.get_running_loop().call_soon(session)

        with ExitStack() as patches:
            for module in ("cli", "live_capture", "hardware_motion"):
                patches.enter_context(patch(f"hum_local.{module}.monotonic", lambda: self.time))
            result = await asyncio.wait_for(run_trial(
                "fictional-hum", self.directory, motion_hand=hand, observe_seconds=60,
                queue_wait=1, queue_interval=0, emit=emit, connect=connect,
            ), 3)
        self.assertEqual(json.loads((self.directory / "report.json").read_text(encoding="utf-8")), result)
        self.assertFalse(any("04" in link.sends for link in self.links))
        return result

    def records(self, name):
        return [json.loads(line) for line in (self.directory / name).read_text(encoding="utf-8").splitlines()]

    def assert_reread(self, report):
        self.assertTrue(report["history"]["same_frame"])
        for name in ("first.brush", "second.brush"):
            self.assertEqual((self.directory / "history" / name).read_bytes(), self.frame)

    def assert_stream_order(self, hand):
        selector = bytes([int(hand == "right")])
        start = (0, "write", CONTROL, b"\x01\x00\x32" + selector)
        stop = (0, "write", CONTROL, b"\x00\x00\x32" + selector)
        self.assertEqual([operation for operation in self.operations if operation[1:3] == ("write", CONTROL)],
                         [start, stop])
        last_motor_cleanup = max(index for index, operation in enumerate(self.operations)
                                 if operation == (0, "unsubscribe", MOTOR))
        positions = [self.operations.index(operation) for operation in (start, stop, (0, "unsubscribe", RAW))]
        positions.extend((last_motor_cleanup, self.operations.index((0, "disconnect")),
                          self.operations.index((1, "write", self.links[1].command, b"\x01\x01"))))
        self.assertEqual(positions, sorted(positions))

    def assert_no_selection(self):
        self.assertEqual(len(self.links), 1)
        self.assertNotIn("0201", self.links[0].sends)
        self.assertFalse((self.directory / "history").exists())

    async def test_paired_capture_preserves_raw_bytes_and_cleans_up_before_count(self):
        report = await self.run_fake()

        self.assertEqual(report["state"], "observed_and_repeatable")
        self.assertEqual(report["motor"]["observed_motor_s"], 35)
        self.assertEqual(report["motion"]["motor_on_samples"], 4)
        self.assertEqual(report["motion"]["unknown_packets"], 1)
        self.assertEqual(report["motion"]["motor_on_discontinuities"], 1)
        self.assertEqual(report["motion"]["stream_disable"], "write_sent")
        self.assertEqual((report["motion"]["first_motor_on_sample_s"], report["motion"]["last_motor_on_sample_s"]),
                         (2, 16))
        motion = self.records("motion.jsonl")
        self.assertEqual([bytes.fromhex(row["hex"]) for row in motion if "hex" in row],
                         [sample(0), sample(16), BAD, sample(18), sample(25), sample(40), sample(78)])
        self.assertEqual([row["elapsed_s"] for row in motion if "hex" in row], [0, 2, 3, 4, 4.5, 13, 16])
        self.assertEqual([row["factors"] for row in motion if row.get("event") == "sensor_scales"], [SCALES])
        motor = self.records("motor.jsonl")
        self.assertTrue({ON.hex(), PAUSED.hex(), ENDED.hex()}.issubset({row.get("hex") for row in motor}))
        self.assertEqual([row["elapsed_s"] for row in motor if row["event"] == "packet"], [1, 12, 15, 39])
        self.assert_stream_order("right")
        self.assert_reread(report)

    async def test_left_hand_session_keeps_raw_capture_when_scales_unavailable(self):
        report = await self.run_fake(hand="left", no_scales=True)

        self.assertEqual(report["state"], "observed_and_repeatable")
        self.assertEqual(report["motion"]["motor_on_samples"], 4)
        self.assertIn("Synthetic scale reply unavailable", report["motion"]["scales_unavailable"])
        self.assertFalse(any(row.get("event") == "sensor_scales" for row in self.records("motion.jsonl")))
        self.assert_stream_order("left")
        self.assert_reread(report)

    async def test_no_valid_motor_on_motion_preserves_reread_but_is_incomplete(self):
        report = await self.run_fake(no_motion=True)

        self.assertEqual(report["state"], "motion_incomplete")
        self.assertEqual(report["motion"]["motor_on_samples"], 0)
        self.assertTrue({sample(0).hex(), sample(40).hex()}.issubset(
            {row.get("hex") for row in self.records("motion.jsonl")}))
        self.assert_stream_order("right")
        self.assert_reread(report)

    async def test_cleanup_failure_preserves_reread_but_is_incomplete(self):
        report = await self.run_fake(cleanup_failure=True)

        self.assertEqual(report["state"], "motion_incomplete")
        self.assertEqual(report["motion"]["motor_on_samples"], 4)
        self.assertEqual(report["motion"]["stream_disable"], "unconfirmed")
        failure, = report["motion"]["cleanup_errors"]
        self.assertIn("Synthetic stream disable failed", failure["detail"])
        self.assert_stream_order("right")
        self.assert_reread(report)

    async def test_disconnect_after_motor_end_records_unconfirmed_stream_disable(self):
        report = await self.run_fake(disconnected_after_end=True)

        self.assertEqual(report["state"], "motion_incomplete")
        self.assertEqual(report["motor"]["observed_motor_s"], 35)
        self.assertEqual(report["motion"]["stream_disable"], "unconfirmed")
        self.assertEqual(report["motion"]["cleanup_errors"], [])
        self.assertIn("cleanup could not be confirmed", report["error"])
        writes = [operation[3] for operation in self.operations if operation[1:3] == ("write", CONTROL)]
        self.assertEqual(writes, [b"\x01\x00\x32\x01"])
        self.assert_reread(report)

    async def test_missing_either_channel_never_signals_ready_or_selects(self):
        for channel in (MOTOR, RAW, CONTROL):
            with self.subTest(channel=channel):
                self.directory = self.root / channel
                self.links.clear()
                self.messages.clear()
                self.operations.clear()
                report = await self.run_fake(missing=(channel,))

                self.assertNotEqual(report["state"], "observed_and_repeatable")
                self.assertFalse(any(message.startswith("Ready") for message in self.messages))
                self.assert_no_selection()

    async def test_paused_session_before_a_motor_start_cannot_be_mistaken_for_new_brushing(self):
        for hand, timing in ((None, "before"), ("right", "before"), (None, "after"), ("right", "after")):
            with self.subTest(hand=hand, timing=timing):
                self.directory = self.root / f"{hand or 'passive'}-{timing}"
                self.links.clear()
                self.messages.clear()
                self.operations.clear()
                report = await self.run_fake(hand=hand, stale=timing)

                self.assertEqual(report["motor"]["ready"], timing == "after")
                self.assertIsNone(report["motor"]["start_utc"])
                self.assertIn("active, paused session", report["error"])
                self.assertIn(PAUSED.hex(), {row.get("hex") for row in self.records("motor.jsonl")})
                self.assert_no_selection()

    async def test_disconnect_after_usable_motion_never_selects_history(self):
        report = await self.run_fake(disconnected=True)

        self.assertIsNone(report["motor"]["end_utc"])
        self.assertEqual(report["motion"]["motor_on_samples"], 1)
        self.assert_no_selection()
