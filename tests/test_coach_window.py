import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, SkipTest
from unittest.mock import AsyncMock, patch

try:
    from hum_local import coach
except ModuleNotFoundError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    raise SkipTest("Tk is not installed") from exc
from hum_local.protocol import Advertisement, characteristic
from hum_local.timeline import timeline


class Brush:
    def __init__(self):
        self.is_connected = True
        self.channel = SimpleNamespace(uuid=characteristic(4, 2), properties=["notify"])
        self.services = SimpleNamespace(get_characteristic=self.lookup)
        self.receive = None

    def lookup(self, uuid):
        if uuid == self.channel.uuid:
            return self.channel

    async def start_notify(self, channel, receive):
        self.receive = receive

    async def stop_notify(self, channel):
        self.receive = None

    def status(self, value):
        self.receive(self.channel, bytes.fromhex(value))


class SetupBrush(Brush):
    def __init__(self):
        super().__init__()
        self.serial = b"Unit-1234"
        self.channel.properties.append("write")
        self.writes = []

    def lookup(self, uuid):
        if uuid == characteristic(4, 1):
            return SimpleNamespace(uuid=uuid, properties=["read"])
        if uuid == characteristic(6, 1):
            return SimpleNamespace(uuid=uuid, properties=["notify", "write"])
        return super().lookup(uuid)

    async def read_gatt_char(self, channel, *, use_cached):
        return bytes.fromhex("0200120003000200") + bytes(8)

    async def write_gatt_char(self, channel, data, *, response):
        self.writes.append(data.hex())
        replies = {"30": b"\x30" + self.serial, "38": b"\x38Hum", "22": bytes.fromhex("2200000001"),
                   "32": bytes.fromhex("3201000000"), "3f": bytes.fromhex("3f00000000"),
                   "0000": bytes(2), "0101": bytes.fromhex("01000900"), "0001": bytes(2)}
        self.receive(channel, replies[data.hex()])


class CoachWindowIntegration(IsolatedAsyncioTestCase):
    async def test_add_cancel_retry_and_verify_before_recording(self):
        try:
            root = coach.tk.Tk()
        except coach.tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        root.withdraw()
        from hum_local.brush_setup import describe_brush

        window = coach.CoachWindow(root, False, interactive=True, family_mode=True)
        folder = Path(self.enterContext(TemporaryDirectory())) / "family"
        brush = SetupBrush()
        devices = [SimpleNamespace(address=value) for value in ("other", "chosen")]
        rows = [(dict(name=None, identifier=d.address), d) for d in devices]
        connections = []

        @asynccontextmanager
        async def connect(device):
            connections.append(device.address)
            yield brush

        async def wait_for(predicate):
            async with asyncio.timeout(4):
                while not predicate():
                    await asyncio.sleep(0.02)

        with (
            patch.object(coach.tk, "Tk", return_value=root),
            patch.object(coach, "CoachWindow", return_value=window),
            patch.object(coach, "discover_devices", AsyncMock(return_value=rows)),
            patch.object(coach.transport, "find_for_inventory", AsyncMock(
                return_value=(devices[1], Advertisement(6, False, 0), None))) as find,
            patch.object(coach.transport, "connect_device", connect),
            patch.object(coach, "connect_device", connect),
            patch("hum_local.brush_setup.AddBrushDialog", side_effect=[
                SimpleNamespace(result=None), SimpleNamespace(result="Person B")]) as prompt,
        ):
            args = SimpleNamespace(demo=False, identifier=None, profile=None, out=None,
                                   archive=None, family=folder)
            task = asyncio.create_task(coach.display(args))
            try:
                await wait_for(lambda: window.selector.cget("values") and window.selector.instate(["!disabled"]))
                self.assertEqual(window.selected.get(), "")
                self.assertTrue(window.connect_button.instate(["disabled"]))
                self.assertTrue(window.add_button.instate(["disabled"]))
                window.selector.current(1)
                window.selector.event_generate("<<ComboboxSelected>>")
                await wait_for(lambda: window.add_button.instate(["!disabled"]))
                window.add_button.invoke()
                await wait_for(lambda: window.heading.get().startswith("Cancelled")
                               and window.add_button.instate(["!disabled"]))
                self.assertFalse(folder.exists())
                details = dict(describe_brush(prompt.call_args.args[2]))
                self.assertEqual(details["Pending files"], "9")
                self.assertEqual(details["Battery"], "0% (charging)")
                self.assertEqual(details["Owner marker"], "Wildcard (0)")
                self.assertEqual(details["Brush profile"], "Shared (1)")
                window.add_button.invoke()
                await wait_for(lambda: window.assignment.get() == "Coaching for Person B")
                self.assertTrue(window.add_button.instate(["disabled"]))
                self.assertEqual(brush.writes.count("0101"), 2)
                self.assertFalse(set(brush.writes) - {"30", "38", "22", "32", "3f", "0000", "0101", "0001"})
                brush.writes.clear()
                brush.serial = b"Different"
                window.connect_button.invoke()
                await wait_for(lambda: "identity changed" in window.heading.get()
                               and window.connect_button.cget("text") == "Connect")
                self.assertFalse((folder / "captures").exists())
                brush.serial = b"Unit-1234"
                window.connect_button.invoke()
                await wait_for(lambda: window.heading.get().startswith("Ready"))
                self.assertTrue(window.history_button.instate(["disabled"]))
                self.assertEqual(brush.writes, ["30", "30"])
                brush.status("210101")
                brush.status("210000")
                window.connect_button.invoke()
                await wait_for(lambda: window.connect_button.cget("text") == "Connect")
                self.assertTrue(window.history_button.instate(["!disabled"]))
                self.assertEqual(connections, ["chosen"] * 4)
                self.assertEqual([call.args[0] for call in find.await_args_list], connections)
            finally:
                window.close()
                await task
        rows = timeline(folder / "captures", folder / "roster.json")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0][0], rows[0][4], rows[0][6]), (coach.handle_alias("chosen"), "ended", "Person B"))

    async def test_choose_two_handles_and_archive_their_motor_sessions(self):
        try:
            root = coach.tk.Tk()
        except coach.tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        root.withdraw()
        connected = []
        current = Brush()
        identifiers = ("alpha-11111", "beta-11111")

        async def scan(_seconds):
            return [(dict(name="Hum", identifier=identifier), SimpleNamespace(address=identifier))
                    for identifier in identifiers]

        @asynccontextmanager
        async def connect(device):
            connected.append(device.address)
            yield current

        window = coach.CoachWindow(root, demo=False, interactive=True)

        async def wait_for(predicate):
            async with asyncio.timeout(3):
                while not predicate():
                    await asyncio.sleep(0.02)

        with TemporaryDirectory() as temp:
            archive = Path(temp)
            with (
                patch.object(coach.tk, "Tk", return_value=root),
                patch.object(coach, "CoachWindow", return_value=window),
                patch.object(coach, "discover_devices", scan),
                patch.object(coach, "connect_device", connect),
            ):
                args = SimpleNamespace(demo=False, identifier=None, profile=None, out=None,
                                       archive=archive)
                task = asyncio.create_task(coach.display(args))
                try:
                    await wait_for(lambda: not window.connect_button.instate(["disabled"]))
                    labels = window.selector.cget("values")
                    self.assertEqual(len(set(labels)), 2)
                    for index in range(2):
                        window.selector.current(index)
                        window.connect_button.invoke()
                        await wait_for(lambda: current.receive is not None)
                        current.status("210101")
                        self.assertTrue(window.heading.get().startswith("Brush your"))
                        current.status("210100")
                        self.assertEqual(window.heading.get(), "Paused")
                        current.status("210101")
                        current.status("210000")
                        self.assertEqual(window.heading.get(), "Brushing finished")
                        window.connect_button.invoke()
                        await wait_for(lambda: str(window.connect_button.cget("text")) == "Connect")
                finally:
                    window.close()
                    await task
            sessions = timeline(archive)
        self.assertEqual(connected, list(identifiers))
        self.assertEqual({row[0] for row in sessions}, {coach.handle_alias(x) for x in identifiers})
        self.assertEqual([row[4] for row in sessions], ["ended", "ended"])
