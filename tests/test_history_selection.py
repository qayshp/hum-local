from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from zlib import crc32

from hum_local.history_probe import probe_next
from test_file_transport import Brush
from test_history_archive import classic


FIRST_TIMESTAMP = 1800000000
SECOND_TIMESTAMP = 1800000001
PAIR_WRITES = ["0000", "0101", "0201", "03", "0201", "03", "0101", "0001"]
COUNT_WRITES = ["0000", "0101", "0001"]


class SelectionBrush(Brush):
    """Script one connection's counts and the frame returned by each selection."""

    def __init__(self, counts, frames):
        super().__init__(b"")
        self.counts = iter(counts)
        self.frames = iter(frames)

    async def write_gatt_char(self, characteristic, request, *, response):
        if request == b"\x01\x01":
            self.count = next(self.counts)
        elif request == b"\x02\x01":
            self.data = next(self.frames)
        await super().write_gatt_char(characteristic, request, response=response)


class SelectionProbeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.out = self.root / "trial"
        self.first = classic(FIRST_TIMESTAMP)
        self.second = classic(SECOND_TIMESTAMP)

    async def run_probe(self, passes):
        self.connections = []
        self.saved_at_connect = []
        scripts = iter(passes)

        @asynccontextmanager
        async def connect(identifier):
            self.assertEqual(identifier, "dummy-brush")
            self.saved_at_connect.append(len(list(self.out.glob("*.brush"))))
            brush = SelectionBrush(*next(scripts))
            self.connections.append(brush)
            yield brush

        result = await probe_next("dummy-brush", self.out, connect=connect)
        self.assertTrue(all(not brush.handlers for brush in self.connections))
        self.assertTrue(all("04" not in brush.sends for brush in self.connections))
        return result

    async def run_stable_pair(self, pair, replay=None):
        return await self.run_probe([
            ((2, 2), pair),
            ((2, 2), pair if replay is None else replay),
            ((2,), ()),
        ])

    def assert_copies(self, result, entries):
        self.assertEqual(len(result["copies"]), len(entries))
        for copy, (frame, timestamp) in zip(result["copies"], entries):
            self.assertEqual(copy["sha256"], sha256(frame).hexdigest())
            self.assertEqual(copy["timestamp_seconds"], timestamp)
            self.assertEqual(Path(copy["path"]).read_bytes(), frame)

    async def test_repeats_two_distinct_files_in_order_across_fresh_connections(self):
        result = await self.run_stable_pair((self.first, self.second))
        self.assertEqual(result["status"], "two_records_repeatable")
        self.assertEqual(result["counts"], dict.fromkeys(
            ("before_first", "after_first", "before_repeat", "after_repeat", "after_reconnect"), 2))
        self.assertEqual([brush.sends for brush in self.connections], [PAIR_WRITES, PAIR_WRITES, COUNT_WRITES])
        self.assertEqual(self.saved_at_connect, [0, 2, 4])
        self.assert_copies(result, [(self.first, FIRST_TIMESTAMP), (self.second, SECOND_TIMESTAMP)] * 2)

    async def test_stable_selection_of_same_bytes_is_one_observed_file(self):
        result = await self.run_stable_pair((self.first, self.first))
        self.assertEqual(result["status"], "one_file_observed")
        self.assert_copies(result, [(self.first, FIRST_TIMESTAMP)] * 4)

    async def test_distinct_bytes_need_separate_nonzero_timestamps(self):
        # Change a motion feature while keeping the first frame's timestamp and a valid CRC.
        adjusted = self.first[:-5] + b"\x01"
        adjusted += crc32(adjusted).to_bytes(4, "little")
        for name, second in (("same_timestamp", adjusted), ("zero_timestamp", classic(0))):
            with self.subTest(name=name):
                self.out = self.root / name
                result = await self.run_stable_pair((self.first, second))
                self.assertEqual(result["status"], "indistinguishable_timestamps")
                self.assertNotEqual(result["copies"][0]["sha256"], result["copies"][1]["sha256"])

    async def test_replay_with_the_same_files_in_reverse_order_is_not_repeatable(self):
        result = await self.run_stable_pair((self.first, self.second), (self.second, self.first))
        self.assertEqual(result["status"], "not_repeatable")
        self.assert_copies(result, [(self.first, FIRST_TIMESTAMP), (self.second, SECOND_TIMESTAMP),
                                    (self.second, SECOND_TIMESTAMP), (self.first, FIRST_TIMESTAMP)])

    async def test_initial_count_guard_stops_before_any_selection(self):
        result = await self.run_probe([((3,), ())])
        self.assertEqual(result["status"], "initial_count_not_two")
        self.assertEqual(result["counts"]["before_first"], 3)
        self.assertEqual(result["copies"], [])
        self.assertEqual([brush.sends for brush in self.connections], [COUNT_WRITES])

    async def test_changed_count_after_first_pair_preserves_both_frames(self):
        result = await self.run_probe([((2, 1), (self.first, self.second))])
        self.assertEqual(result["status"], "count_changed")
        self.assertEqual(result["counts"]["after_first"], 1)
        self.assert_copies(result, [(self.first, FIRST_TIMESTAMP), (self.second, SECOND_TIMESTAMP)])
        self.assertEqual([brush.sends for brush in self.connections], [PAIR_WRITES])

    async def test_changed_count_on_reconnect_stops_before_replay_selection(self):
        result = await self.run_probe([((2, 2), (self.first, self.second)), ((1,), ())])
        self.assertEqual(result["status"], "count_changed")
        self.assertEqual(result["counts"]["before_repeat"], 1)
        self.assert_copies(result, [(self.first, FIRST_TIMESTAMP), (self.second, SECOND_TIMESTAMP)])
        self.assertEqual([brush.sends for brush in self.connections], [PAIR_WRITES, COUNT_WRITES])

    async def test_final_count_change_prevents_a_repeatability_result(self):
        pair = (self.first, self.second)
        result = await self.run_probe([((2, 2), pair), ((2, 2), pair), ((1,), ())])
        self.assertEqual(result["status"], "count_changed")
        self.assertEqual(result["counts"]["after_reconnect"], 1)
        self.assert_copies(result, [(self.first, FIRST_TIMESTAMP), (self.second, SECOND_TIMESTAMP)] * 2)
        self.assertEqual([brush.sends for brush in self.connections], [PAIR_WRITES, PAIR_WRITES, COUNT_WRITES])

    async def test_crc_failure_during_second_transfer_preserves_the_first_frame(self):
        bad = self.second[:-1] + bytes([self.second[-1] ^ 1])
        result = await self.run_probe([((2,), (self.first, bad))])
        self.assertEqual(result["status"], "error")
        self.assertIn("CRC", result["error"])
        self.assert_copies(result, [(self.first, FIRST_TIMESTAMP)])
        self.assertEqual(len(list(self.out.glob("*.brush"))), 1)
        self.assertEqual([brush.sends for brush in self.connections], [PAIR_WRITES[:-2] + ["0001"]])
