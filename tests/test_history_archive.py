import asyncio
from contextlib import asynccontextmanager, closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import struct
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
import zlib

from hum_local.history_archive import capture, capture_queue, export_record, read_archive
from test_file_transport import Brush


def classic(timestamp=1800000000):
    payload = struct.pack("<IBHH", timestamp, 0, 1, 500) + b"\x01" + bytes(8)
    frame = struct.pack("<BBI", 1, 2, len(payload)) + payload
    return frame + struct.pack("<I", zlib.crc32(frame))


class ArchiveTest(IsolatedAsyncioTestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "brush.sqlite3"
        self.frame = classic()
        self.pending = [self.frame]
        self.connections = []
        self.erase_effect = "success"

    @asynccontextmanager
    async def connect(self, identifier):
        brush = Brush(self.pending[0] if self.pending else b"", len(self.pending))
        self.connections.append(brush)
        write = brush.write_gatt_char

        async def command(channel, request, *, response):
            if request != b"\x04":
                await write(channel, request, response=response)
                return
            # Another connection can read the entire committed frame and erase
            # intent at the instant the brush is asked to remove its copy.
            with closing(sqlite3.connect(self.path)) as db:
                blob, state = db.execute("SELECT frame, state FROM recording ORDER BY id DESC").fetchone()
                self.assertEqual((blob, state), (self.pending[0], "erase_requested"))
            if self.erase_effect != "none":
                self.pending.pop(0)
            if self.erase_effect == "lost_ack":
                brush.sends.append(request.hex())
                raise TimeoutError("Connection dropped after sending erase")
            if self.erase_effect == "cancelled":
                brush.sends.append(request.hex())
                raise asyncio.CancelledError
            await write(channel, request, response=response)

        brush.write_gatt_char = command
        yield brush

    async def run_capture(self, *, erase=None, identifier="fake-hum"):
        return await capture(self.path, identifier, erase_test_digest=erase, connect=self.connect)

    async def test_capture_and_single_disposable_erase_remain_exportable(self):
        first = await self.run_capture()
        self.assertEqual((first["state"], first["id"]), ("saved", 1))
        self.assertNotIn("04", self.connections[0].sends)
        proof = await self.run_capture(erase=first["sha256"])
        self.assertEqual((proof["state"], proof["pending_before"], proof["pending_after"]), ("count_zero", 1, 0))
        self.assertEqual(sum(brush.sends.count("04") for brush in self.connections), 1)
        self.assertFalse(self.pending)
        export = self.path.parent / "exported"
        receipts = read_archive(self.path, export)
        self.assertEqual([r["id"] for r in receipts], [1, 2])
        self.assertEqual([Path(r["exported"]).read_bytes() for r in receipts], [self.frame, self.frame])

    async def test_mixed_queue_exports_recognized_and_unknown_receipts_without_changing_bytes(self):
        from test_history_selection import SelectionBrush

        unknown = b"\x7f\x01" + self.frame[2:-4]
        unknown += struct.pack("<I", zlib.crc32(unknown))
        brush = SelectionBrush((2,), (self.frame, unknown))

        @asynccontextmanager
        async def connect(identifier):
            yield brush

        report = await capture_queue(self.path, "fictional-brush", connect=connect)
        self.assertEqual(report["state"], "interrupted")
        self.assertEqual([row["id"] for row in report["receipts"]], [1, 2])
        self.assertNotIn("04", brush.sends)
        self.assertNotIn("decode_error", read_archive(self.path)[1])
        output = self.path.parent / "exported"
        rows = read_archive(self.path, output)
        files = [Path(row["exported"]) for row in rows]
        self.assertEqual(files, [output / "record-000001.brush", output / "record-000002.bin"])
        self.assertEqual([file.read_bytes() for file in files], [self.frame, unknown])
        self.assertIn("family", rows[1]["decode_error"].lower())
        single = self.path.parent / "original.bin"
        self.assertEqual(export_record(self.path, 2, single), {
            "path": str(single), "bytes": len(unknown), "sha256": sha256(unknown).hexdigest(),
        })
        self.assertEqual(single.read_bytes(), unknown)
        with self.assertRaises(FileExistsError):
            export_record(self.path, 1, single)
        self.assertEqual(single.read_bytes(), unknown)

    async def test_missing_or_digest_mismatched_receipt_never_creates_output(self):
        await self.run_capture()
        target = self.path.parent / "recovered.bin"
        with self.assertRaisesRegex(ValueError, "receipt.*99"):
            export_record(self.path, 99, target)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE recording SET frame = ? WHERE id = 1", (b"tampered",))
            db.commit()
        with self.assertRaisesRegex(ValueError, "receipt 1.*SHA-256"):
            export_record(self.path, 1, target)
        self.assertFalse(target.exists())

    async def test_sha_matching_receipt_with_invalid_crc_can_be_recovered_as_binary(self):
        await self.run_capture()
        malformed = self.frame[:-1] + bytes([self.frame[-1] ^ 1])
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE recording SET frame = ?, sha256 = ? WHERE id = 1",
                       (malformed, sha256(malformed).hexdigest()))
            db.commit()
        row, = read_archive(self.path, self.path.parent / "raw")
        recovered = Path(row["exported"])
        self.assertIn("CRC", row["decode_error"])
        self.assertEqual(recovered.suffix, ".bin")
        self.assertEqual(recovered.read_bytes(), malformed)

    async def test_lost_ack_stays_unresolved_after_restart_and_skips_close_write(self):
        first = await self.run_capture()
        self.erase_effect = "lost_ack"
        proof = await self.run_capture(erase=first["sha256"])
        self.assertEqual(proof["state"], "erase_requested")
        self.assertEqual(self.connections[-1].sends[-1], "04")
        self.assertFalse(self.connections[-1].handlers)
        # Simulate another new record arriving before the program restarts.
        self.pending.append(classic(1800000001))
        with self.assertRaisesRegex(ValueError, "unresolved erase"):
            await self.run_capture(erase=first["sha256"])
        self.assertEqual(len(self.connections), 2)
        self.assertEqual(sum(brush.sends.count("04") for brush in self.connections), 1)
        self.assertEqual((await self.run_capture())["state"], "saved")

    async def test_ack_without_queue_change_stops_further_erase(self):
        first = await self.run_capture()
        self.erase_effect = "none"
        result = await self.run_capture(erase=first["sha256"])
        self.assertEqual((result["state"], result["pending_after"]), ("ack_received", 1))
        with self.assertRaisesRegex(ValueError, "unresolved erase"):
            await self.run_capture(erase=first["sha256"])

    async def test_cancellation_during_erase_leaves_recoverable_receipt(self):
        first = await self.run_capture()
        self.erase_effect = "cancelled"
        with self.assertRaises(asyncio.CancelledError):
            await self.run_capture(erase=first["sha256"])
        self.assertEqual(read_archive(self.path)[-1]["state"], "erase_requested")
        self.assertEqual(self.connections[-1].sends[-1], "04")
        self.assertFalse(self.connections[-1].handlers)

    async def test_guard_uses_pending_count_digest_and_crc(self):
        first = await self.run_capture()
        self.pending.append(classic(1800000001))
        with self.assertRaisesRegex(ValueError, "one pending"):
            await self.run_capture(erase=first["sha256"])
        self.assertNotIn("0201", self.connections[-1].sends)
        self.pending = self.pending[1:]
        result = await self.run_capture(erase=first["sha256"])
        self.assertIn("differs", result["error"])
        self.pending = [self.frame[:-1] + b"x"]
        with self.assertRaisesRegex(ValueError, "CRC"):
            await self.run_capture(erase=first["sha256"])
        self.assertTrue(all("04" not in brush.sends for brush in self.connections))

    async def test_failed_durable_save_and_other_handle_never_erase(self):
        first = await self.run_capture()
        with self.assertRaisesRegex(ValueError, "another brush"):
            await self.run_capture(erase=first["sha256"], identifier="second")
        with patch("hum_local.history_archive.prepare_erase", side_effect=sqlite3.OperationalError("disk full")):
            result = await self.run_capture(erase=first["sha256"])
        self.assertEqual(result["state"], "saved")
        self.assertIn("disk full", result["error"])
        self.assertTrue(all("04" not in brush.sends for brush in self.connections))

    async def test_exact_hash_requires_local_preview(self):
        with self.assertRaisesRegex(ValueError, "First save"):
            await self.run_capture(erase=sha256(self.frame).hexdigest())
        self.assertFalse(self.connections)
