import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, SkipTest
from unittest.mock import patch

try:
    from hum_local import coach
except ModuleNotFoundError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    raise SkipTest("Tk is not installed") from exc
from hum_local.protocol import characteristic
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


class CoachWindowIntegration(IsolatedAsyncioTestCase):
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
