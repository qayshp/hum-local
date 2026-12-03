import unittest
from types import SimpleNamespace
import zlib

from hum_local.history import first_file, records_count
from hum_local.protocol import characteristic


class Brush:
    """A synthetic file-service peripheral. No radio access."""

    def __init__(self, data, count=1):
        self.data = data
        self.count = count
        self.is_connected = True
        self.sends = []
        self.handlers = {}
        self.command = characteristic(6, 1)
        self.data_channel = characteristic(6, 2)
        self.services = SimpleNamespace(get_characteristic=self.get_char)

    def get_char(self, uuid):
        if uuid in (self.command, self.data_channel):
            return SimpleNamespace(uuid=uuid, properties=["write", "indicate"])
        return None

    async def start_notify(self, characteristic, receive):
        self.handlers[characteristic.uuid] = receive

    async def stop_notify(self, characteristic):
        del self.handlers[characteristic.uuid]

    async def write_gatt_char(self, characteristic, request, *, response):
        self.sends.append(request.hex())
        ack = b"\xff\x00"
        if request == b"\x01\x01":
            ack += self.count.to_bytes(2, "little")
        elif request == b"\x03":
            for pos in range(0, len(self.data), 3):
                self.handlers[self.data_channel](None, self.data[pos:pos + 3])
        elif request == b"\x00\x01":
            ack = b""
        self.handlers[self.command](None, ack)


def example():
    payload = b"demo"
    header = bytes.fromhex("0102") + len(payload).to_bytes(4, "little")
    body = header + payload
    return body + zlib.crc32(body).to_bytes(4, "little")


class FileTransport(unittest.IsolatedAsyncioTestCase):
    async def test_get_first_without_advancing(self):
        brush = Brush(example())
        self.assertEqual(await first_file(brush), example())
        self.assertEqual(brush.sends, ["0000", "0101", "0201", "03", "0001"])
        self.assertFalse(brush.handlers)

    async def test_empty_count_skips_transfer(self):
        brush = Brush(b"", count=0)
        self.assertEqual(await records_count(brush), 0)
        with self.assertRaisesRegex(ValueError, "No classic"):
            await first_file(brush)
        self.assertNotIn("0201", brush.sends)
        self.assertFalse(brush.handlers)

    async def test_probe_count_guard_runs_inside_transfer_session(self):
        brush = Brush(example(), count=2)
        with self.assertRaisesRegex(ValueError, "no file selected"):
            await first_file(brush, expected_count=1)
        self.assertEqual(brush.sends, ["0000", "0101", "0001"])
        self.assertFalse(brush.handlers)

    async def test_keep_valid_file_on_teardown_failure(self):
        brush = Brush(example())
        async def stop(channel):
            del brush.handlers[channel.uuid]
            if channel.uuid == brush.data_channel:
                raise OSError("radio lost after transfer")
        brush.stop_notify = stop
        with self.assertWarnsRegex(RuntimeWarning, "passed CRC"):
            self.assertEqual(await first_file(brush), example())

    async def test_crc_and_length_errors(self):
        for invalid in (example()[:-1] + b"x", bytes.fromhex("0102ffffffff")):
            brush = Brush(invalid)
            with self.assertRaises(ValueError):
                await first_file(brush)
            self.assertEqual(brush.sends[-1], "0001")
            self.assertFalse(brush.handlers)
