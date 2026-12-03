from contextlib import asynccontextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from zlib import crc32

from hum_local.history_archive import capture_queue, read_archive
from test_history_archive import classic
from test_history_selection import COUNT_WRITES, FIRST_TIMESTAMP, SECOND_TIMESTAMP, SelectionBrush


def collection_writes(selections, *, final_count=True):
    return ["0000", "0101", *(["0201", "03"] * selections),
            *(["0101"] if final_count else []), "0001"]


def glimmer():
    payload = struct.pack("<IBHHBB", SECOND_TIMESTAMP, 0, 1, 500, 1, 0) + bytes(8)
    frame = struct.pack("<BBI", 3, 1, len(payload)) + payload
    return frame + struct.pack("<I", crc32(frame))


class HistoryQueue(IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "brush.sqlite3"
        self.first = classic(FIRST_TIMESTAMP)
        self.second = classic(SECOND_TIMESTAMP)

    async def run_queue(self, scripts, *, limit=None):
        self.connections = []
        self.receipts_on_connect = []
        remaining = iter(scripts)

        @asynccontextmanager
        async def connect(identifier):
            self.assertEqual(identifier, "fictional-brush")
            self.receipts_on_connect.append([row["id"] for row in read_archive(self.path)])
            brush = SelectionBrush(*next(remaining))
            self.connections.append(brush)
            yield brush

        result = await capture_queue(self.path, "fictional-brush", limit=limit, connect=connect)
        self.assertIsNone(next(remaining, None), "Unused scripted connection")
        for brush in self.connections:
            self.assertFalse(brush.handlers)
            self.assertNotIn("04", brush.sends)
        return result

    def assert_writes(self, *expected):
        self.assertEqual([brush.sends for brush in self.connections], list(expected))

    def assert_receipts(self, result, frames, *, exported="exported"):
        archive_rows = read_archive(self.path, self.root / exported)
        self.assertEqual([(row["id"], row["sha256"]) for row in result["receipts"]],
                         [(number, sha256(frame).hexdigest()) for number, frame in enumerate(frames, start=1)])
        self.assertEqual([Path(row["exported"]).read_bytes() for row in archive_rows], list(frames))
        for row in result["receipts"]:
            self.assertIsNotNone(datetime.fromisoformat(row["saved_utc"]).utcoffset())
            self.assertEqual(row["pending_before"], result["pending_before"])

    async def test_distinct_files_are_committed_before_fresh_count(self):
        pair = (self.first, self.second)
        result = await self.run_queue([((2, 2), pair), ((2,), ())], limit=7)

        self.assertEqual(result["state"], "distinct_files_match_count")
        self.assertEqual((result["pending_before"], result["pending_after"], result["pending_after_reconnect"]),
                         (2, 2, 2))
        self.assertEqual(result["unique_files"], 2)
        self.assertEqual([item["timestamp_seconds"] for item in result["receipts"]],
                         [FIRST_TIMESTAMP, SECOND_TIMESTAMP])
        self.assertEqual(self.receipts_on_connect, [[], [1, 2]])
        self.assert_writes(collection_writes(2), COUNT_WRITES)
        self.assert_receipts(result, pair)

    async def test_repeated_file_stops_selections_but_preserves_both_reads(self):
        repeated = (self.first, self.first)
        result = await self.run_queue([((3, 3), repeated), ((3,), ())])

        self.assertEqual(result["state"], "repeated_file")
        self.assertEqual(result["unique_files"], 1)
        self.assertEqual(result["pending_after_reconnect"], 3)
        self.assert_writes(collection_writes(2), COUNT_WRITES)
        self.assert_receipts(result, repeated)

    async def test_read_limit_reads_only_requested_number_and_rechecks_count(self):
        result = await self.run_queue([((3, 3), (self.first,)), ((3,), ())], limit=1)

        self.assertEqual(result["state"], "read_limit")
        self.assertEqual(result["unique_files"], 1)
        self.assertEqual((result["pending_before"], result["pending_after"], result["pending_after_reconnect"]),
                         (3, 3, 3))
        self.assert_writes(collection_writes(1), COUNT_WRITES)
        self.assert_receipts(result, (self.first,))

    async def test_either_changed_count_prevents_success_and_preserves_saved_data(self):
        for name, after, reopened in (("same-link", 1, 2), ("fresh-link", 2, 1)):
            with self.subTest(name=name):
                self.path = self.root / f"{name}.sqlite3"
                pair = (self.first, self.second)
                result = await self.run_queue([((2, after), pair), ((reopened,), ())])

                self.assertEqual(result["state"], "count_changed")
                self.assertEqual((result["pending_after"], result["pending_after_reconnect"]), (after, reopened))
                self.assert_writes(collection_writes(2), COUNT_WRITES)
                self.assert_receipts(result, pair, exported=name)

    async def test_empty_queue_skips_selection(self):
        result = await self.run_queue([((0,), ())])

        self.assertEqual((result["state"], result["pending_before"], result["unique_files"]), ("empty", 0, 0))
        self.assert_writes(COUNT_WRITES)
        self.assert_receipts(result, ())

    async def test_crc_failure_keeps_only_the_earlier_valid_file_and_stops(self):
        invalid = self.second[:-1] + bytes([self.second[-1] ^ 1])
        result = await self.run_queue([((3,), (self.first, invalid))])

        self.assertEqual(result["state"], "interrupted")
        self.assertIn("CRC", result["error"])
        self.assert_writes(collection_writes(2, final_count=False))
        self.assert_receipts(result, (self.first,))

    async def test_non_classic_frame_is_preserved_and_stops_further_selection(self):
        unexpected = glimmer()
        result = await self.run_queue([((3,), (self.first, unexpected))])

        self.assertEqual(result["state"], "interrupted")
        self.assertIn("Classic", result["error"])
        self.assert_writes(collection_writes(2, final_count=False))
        self.assert_receipts(result, (self.first, unexpected))
