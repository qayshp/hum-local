import hashlib
from contextlib import asynccontextmanager
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
import warnings

from hum_local.history_probe import probe


class ProbeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "trial"
        self.clients = []
        self.files_on_connect = []

    @asynccontextmanager
    async def connect(self, identifier):
        self.assertEqual(identifier, "test-handle")
        self.files_on_connect.append(sorted(p.name for p in self.output.glob("*.brush")))
        client = SimpleNamespace(services=SimpleNamespace(get_characteristic=lambda _: True))
        self.clients.append(client)
        yield client

    async def run_probe(self, counts, reads):
        self.read = AsyncMock(side_effect=reads)
        with patch("hum_local.history_probe.records_count", AsyncMock(side_effect=counts)), \
             patch("hum_local.history_probe.first_file", self.read):
            return await probe("test-handle", self.output, connect=self.connect)

    async def test_identical_frames_are_saved_before_each_reconnection(self):
        result = await self.run_probe([1, 1, 1], [b"demo", b"demo"])
        self.assertEqual(result["status"], "repeatable")
        self.assertEqual(result["counts"], {"initial": 1, "after_first": 1, "after_second": 1})
        self.assertEqual(self.files_on_connect, [[], ["first.brush"], ["first.brush", "second.brush"]])
        self.assertEqual(len({id(c) for c in self.clients}), 3)
        self.assertTrue(result["same_frame"])
        for copy in result["copies"]:
            self.assertEqual(Path(copy["path"]).read_bytes(), b"demo")
            self.assertEqual(copy["sha256"], hashlib.sha256(b"demo").hexdigest())
            self.assertIsNone(copy["teardown_warning"])
        for index, call in enumerate(self.read.await_args_list):
            self.assertIs(call.args[0], self.clients[index])
            self.assertEqual(call.kwargs, {"expected_count": 1})

    async def test_nonempty_backlog_or_empty_queue_never_selected(self):
        for count in (0, 2):
            with self.subTest(count=count):
                self.output = self.output.parent / str(count)
                result = await self.run_probe([count], [])
                self.assertEqual(result["status"], "initial_count_not_one")
                self.read.assert_not_awaited()

    async def test_changed_count_after_first_stops_with_original_copy(self):
        result = await self.run_probe([1, 0], [b"first"])
        self.assertEqual(result["status"], "count_changed")
        self.assertEqual(result["stage"], "count_after_first")
        self.assertEqual((self.output / "first.brush").read_bytes(), b"first")
        self.assertFalse((self.output / "second.brush").exists())

    async def test_stable_count_with_different_bytes_is_an_anomaly(self):
        result = await self.run_probe([1, 1, 1], [b"first", b"other"])
        self.assertEqual(result["status"], "frame_changed")
        self.assertFalse(result["same_frame"])
        self.assertEqual(len(result["copies"]), 2)

    async def test_verified_data_retained_on_teardown_warning(self):
        async def teardown_error(client, *, expected_count):
            warnings.warn("File passed CRC, but closing the transfer failed: disconnected", RuntimeWarning)
            return b"complete"
        result = await self.run_probe([1], teardown_error)
        self.assertEqual(result["status"], "transfer_warning")
        self.assertIn("disconnected", result["copies"][0]["teardown_warning"])
        self.assertEqual((self.output / "first.brush").read_bytes(), b"complete")

    async def test_crc_failure_on_second_read_keeps_only_first_file(self):
        result = await self.run_probe([1, 1], [b"first", ValueError("File CRC mismatch.")])
        self.assertEqual(result["stage"], "read_second")
        self.assertEqual(result["status"], "error")
        self.assertIn("CRC", result["error"])
        self.assertEqual(len(result["copies"]), 1)

    async def test_directory_must_be_new_before_any_connection(self):
        self.output.mkdir()
        result = await self.run_probe([], [])
        self.assertEqual(result["status"], "error")
        self.assertEqual(self.clients, [])
