"""Offline HE1 hypotheses. Exercise the actual pair probe on invented files only."""

import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from hum_local import history_probe, transport
from test_file_transport import Brush
from test_history_archive import classic


A, B = classic(1800000000), classic(1800000300)
START = ["+command", "0000", "0101", "0201", "+data", "03", "saved"]
END = ["0101", "0001", "-command"]
# "+"/"-" denote calls to the Bluetooth API, not measured descriptor writes.
ORDERS = {
    # keep_subscribed, count_between
    (False, False): ["-data", "0201", "+data", "03", "saved", "-data", "0101"],
    (False, True):  ["-data", "0101", "0201", "+data", "03", "saved", "-data", "0101"],
    (True, False):  ["0201", "03", "saved", "0101", "-data"],
    (True, True):   ["0101", "0201", "03", "saved", "0101", "-data"],
}


class CursorBrush(Brush):
    """A count can advance only after a complete stream. Each connection starts at A."""

    def __init__(self, advance=None, reset_on_disable=False, *, counts=(2, 2, 2)):
        super().__init__(b"", count=2)
        self.advance = advance
        self.reset_on_disable = reset_on_disable
        self.counts = iter(counts)
        self.events = []
        self.position = 0
        self.streamed = False

    async def start_notify(self, channel, receive):
        self.events.append("+data" if channel.uuid == self.data_channel else "+command")
        await super().start_notify(channel, receive)

    async def stop_notify(self, channel):
        self.events.append("-data" if channel.uuid == self.data_channel else "-command")
        if channel.uuid == self.data_channel and self.reset_on_disable:
            self.position = 0
            self.streamed = False
        await super().stop_notify(channel)

    async def write_gatt_char(self, characteristic, request, *, response):
        op = request.hex()
        if op not in {"0000", "0101", "0201", "03", "0001"}:
            raise AssertionError("Unexpected file command")
        self.events.append(op)
        if op == "0101":
            self.count = next(self.counts)
        elif op == "0201":
            self.data = (A, B)[self.position]
        await asyncio.sleep(0)
        await super().write_gatt_char(characteristic, request, response=response)
        if op == "03":
            self.streamed = True
        if self.streamed and op == self.advance:
            self.position = 1
            self.streamed = False


class CursorTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    async def run_pair(self, brushes, *, keep=True, recount=True, fail_save=False):
        connections = iter(brushes)
        used = []
        original = history_probe.save_frame

        @asynccontextmanager
        async def connect(identifier):
            used.append(next(connections))
            yield used[-1]

        def save(path, frame):
            if fail_save and frame == B:
                self.assertEqual((path.parent / "first-1.brush").read_bytes(), A)
                raise OSError("Disk full")
            result = original(path, frame)
            used[-1].events.append("saved")
            return result

        folder = self.root / f"pair-{len(list(self.root.iterdir()))}"
        with (patch.object(history_probe, "save_frame", save),
              patch.object(history_probe, "_spare_connector", return_value=connect)):
            report = await history_probe.probe_next("invented", folder, spare_report=self.root / "fake.json",
                                                    count_between=recount, keep_subscribed=keep)
        self.assertEqual(used, brushes)
        self.assertTrue(all(not brush.handlers for brush in used))
        self.assertTrue(all("04" not in brush.sends for brush in used))
        return report, [Path(receipt["path"]).read_bytes() for receipt in report["copies"]]

    async def test_distinguish_cursor_policies_with_replay_after_reconnect(self):
        # Expected second file by order. The first must always be A.
        for advance, reset, expected in (
            (None, False, (A, A, A, A)),  # head only
            ("03", False, (B, B, B, B)),  # stream advances
            ("0101", False, (A, B, A, B)),  # count advances
            ("03", True, (A, A, B, B)),  # disabling notifications loses position
            ("0101", True, (A, A, A, B)),  # both changes needed
        ):
            for (keep, recount), second in zip(ORDERS, expected, strict=True):
                with self.subTest(advance=advance, reset=reset, keep=keep, recount=recount):
                    brushes = [CursorBrush(advance, reset) for _ in range(3)]
                    report, frames = await self.run_pair(brushes, keep=keep, recount=recount)
                    self.assertEqual(report["status"], "one_file_observed" if second == A
                                     else "two_records_repeatable")
                    self.assertEqual(frames, [A, second, A, second])
                    self.assertEqual(list(report["counts"].values()), [2] * (7 if recount else 5))
                    for brush in brushes[:2]:
                        self.assertEqual(brush.events, START + ORDERS[keep, recount] + END[1:])
                    self.assertEqual(brushes[2].events, ["+command", "0000"] + END)

    async def test_midpoint_count_change_stops_before_second_selection(self):
        brush = CursorBrush("03", counts=(2, 1))
        report, frames = await self.run_pair([brush])
        self.assertEqual(report["status"], "count_changed")
        self.assertEqual(brush.events, START + ["0101", "-data", "0001", "-command"])
        self.assertEqual(frames, [A])

    async def test_failed_second_save_leaves_first_committed(self):
        brush = CursorBrush("0101")
        report, frames = await self.run_pair([brush], fail_save=True)
        self.assertEqual(report["error"], "Disk full")
        self.assertEqual(brush.events, START + ["0101", "0201", "03", "-data", "0001", "-command"])
        self.assertEqual(frames, [A])

    async def test_late_data_between_streams_stops_before_next_selection(self):
        class LateData(CursorBrush):
            async def write_gatt_char(self, characteristic, request, *, response):
                await super().write_gatt_char(characteristic, request, response=response)
                if self.events[-2:] == ["saved", "0101"]:
                    self.handlers[self.data_channel](None, b"late")

        brush = LateData("0101")
        report, frames = await self.run_pair([brush])
        self.assertIn("Unexpected file data", report["error"])
        self.assertEqual(brush.events, START + ["0101", "-data", "0001", "-command"])
        self.assertEqual(frames, [A])

    async def test_old_subscription_cannot_supply_the_next_frame(self):
        class OldCallback(CursorBrush):
            async def write_gatt_char(self, characteristic, request, *, response):
                if request.hex() == "03":
                    if self.position == 0:
                        self.previous = self.handlers[self.data_channel]
                    else:
                        self.previous(None, A)
                await super().write_gatt_char(characteristic, request, response=response)

        brush = OldCallback("03")
        report, frames = await self.run_pair([brush], keep=False)
        self.assertIn("Unexpected file data", report["error"])
        self.assertEqual(frames, [A])

    async def test_lost_second_stream_reply_never_triggers_another_command(self):
        class LostReply(CursorBrush):
            async def write_gatt_char(self, characteristic, request, *, response):
                if request.hex() == "03" and self.position == 1:
                    self.events.append("03")
                    self.handlers[self.data_channel](None, self.data)
                    raise TimeoutError("No stream acknowledgment")
                await super().write_gatt_char(characteristic, request, response=response)

        brush = LostReply("0101")
        report, frames = await self.run_pair([brush])
        self.assertIn("acknowledgment", report["error"])
        self.assertEqual(brush.events, START + ["0101", "0201", "03", "-data", "-command"])
        self.assertEqual(frames, [A])


class SpareChecks(IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "baseline.json"
        self.versions = dict(mode="normal", firmware="2.0.18", hardware="3.2")
        self.baseline = dict(identifier="spare", model_code=6, serial="Example-123",
                             versions=self.versions, pending_classic_brushings=0, errors={})

    async def test_custom_connector_cannot_replace_or_be_replaced_by_spare_checks(self):
        self.path.write_text(json.dumps(self.baseline), encoding="utf-8")
        with patch.object(transport, "find_for_inventory", AsyncMock()) as find:
            for baseline in (None, self.path):
                report = await history_probe.probe_next("spare", self.root / "pair", connect=transport.connect,
                                                        count_between=True, spare_report=baseline)
                self.assertIn("custom connector", report["error"])
            find.assert_not_awaited()
            self.assertFalse((self.root / "pair").exists())

    async def test_missing_or_wrong_baseline_stops_before_discovery(self):
        with patch.object(transport, "find_for_inventory", AsyncMock()) as find:
            for change in (None, dict(model_code=7), dict(identifier="other"), dict(serial="unknown"),
                           dict(versions={"mode": "normal"}), dict(versions=self.versions | {"firmware": ""}),
                           dict(errors={"battery": "timeout"}), dict(pending_classic_brushings=None),
                           dict(pending_classic_brushings=2), dict(pending_classic_brushings=False)):
                if change is not None:
                    self.path.write_text(json.dumps(self.baseline | change), encoding="utf-8")
                report = await history_probe.probe_next("spare", self.root / "pair", keep_subscribed=True,
                                                        spare_report=self.path if change else None)
                self.assertEqual(report["status"], "error")
                self.assertEqual(report["stage"], "prepare")
                self.assertIn("empty", report["error"])
            find.assert_not_awaited()

    async def test_identity_verified_before_every_session_including_final_count(self):
        self.path.write_text(json.dumps(self.baseline), encoding="utf-8")
        found = SimpleNamespace(address="spare"), SimpleNamespace(model_code=6), None
        for change in ("none", "model", "versions", "serial", "four-pending"):
            brushes = []

            @asynccontextmanager
            async def connect(device):
                brush = CursorBrush("0101", True, counts=(4,) if change == "four-pending" else (2, 2, 2))
                brushes.append(brush)
                yield brush

            ads = [found] * 3
            versions = [self.versions] * 3
            serials = [self.baseline["serial"]] * 3
            if change == "model":
                ads[0] = found[0], None, None
            if change == "versions":
                versions[1] = dict(mode="bootloader")
            if change == "serial":
                serials[2] = "different"
            with (self.subTest(change=change), patch.object(transport, "connect_device", connect),
                  patch.object(transport, "find_for_inventory", AsyncMock(side_effect=ads)),
                  patch("hum_local.device_info.read_serial", AsyncMock(side_effect=serials)),
                  patch("hum_local.device_info.read_versions", AsyncMock(side_effect=versions))):
                report = await history_probe.probe_next("spare", self.root / change, count_between=True,
                                                        keep_subscribed=True, spare_report=self.path)
                self.assertNotIn(self.baseline["serial"], json.dumps(report))
                if change == "none":
                    self.assertEqual(report["status"], "two_records_repeatable")
                    self.assertEqual(len(brushes), 3)
                elif change == "four-pending":
                    self.assertEqual(report["status"], "initial_count_not_two")
                    self.assertEqual(brushes[0].sends, ["0000", "0101", "0001"])
                else:
                    self.assertEqual(report["status"], "error")
                    self.assertEqual(len(brushes), {"model": 0, "versions": 2, "serial": 3}[change])
                    if brushes:
                        self.assertEqual(brushes[-1].sends, [])
