"""Inspect pending brushings through the legacy status or file service."""

import asyncio
from contextlib import asynccontextmanager
import warnings
import zlib

from .protocol import characteristic


def decode_records_count(data: bytes) -> int:
    if len(data) < 2:
        raise ValueError("Truncated record count (need two bytes).")
    return int.from_bytes(data[:2], "little")


async def records_count(client) -> int:
    if client.services.get_characteristic(characteristic(6, 1)) is not None:
        async with file_session(client) as command:
            return await file_count(command)
    status = client.services.get_characteristic(characteristic(5, 1))
    if status is None or "read" not in status.properties:
        raise ValueError("This handle does not expose a readable records-status characteristic.")
    return decode_records_count(await client.read_gatt_char(status, use_cached=False))


async def file_count(command) -> int:
    reply = await command(b"\x01\x01")
    if len(reply) < 4:
        raise ValueError("File count reply was truncated.")
    count = int.from_bytes(reply[2:4], "little", signed=True)
    if count < 0:
        raise ValueError("Invalid negative file count.")
    return count


@asynccontextmanager
async def file_session(client):
    channel = client.services.get_characteristic(characteristic(6, 1))
    if channel is None or not {"notify", "indicate"}.intersection(channel.properties):
        raise ValueError("File-command notifications are unavailable on this handle.")
    if not {"write", "write-without-response"}.intersection(channel.properties):
        raise ValueError("The file command characteristic is not writable.")
    pending = None
    lock = asyncio.Lock()
    command_failed = False

    def receive(_, data):
        if pending is not None and not pending.done():
            pending.set_result(bytes(data))

    async def command(value, *, check_status=True):
        nonlocal pending, command_failed
        async with lock:
            if command_failed:
                raise ConnectionError("Reconnect after an uncertain file command.")
            pending = asyncio.get_running_loop().create_future()
            try:
                async with asyncio.timeout(5):
                    await client.write_gatt_char(channel, value, response="write" in channel.properties)
                    reply = await pending
            except (Exception, asyncio.CancelledError):
                # A late reply cannot be reliably matched to another file command.
                command_failed = True
                raise
            finally:
                pending = None
            if check_status and len(reply) < 2:
                command_failed = True
                raise ValueError(f"Truncated reply to file command {value.hex()}.")
            if check_status and reply[1] != 0:
                raise ValueError(f"File command {value.hex()} failed with reply {reply.hex()}.")
            return reply

    await client.start_notify(channel, receive)
    try:
        await command(b"\x00\x00")
        try:
            yield command
        finally:
            if client.is_connected and not command_failed:
                await command(b"\x00\x01", check_status=False)
    finally:
        if client.is_connected:
            await client.stop_notify(channel)


class ClassicFileReader:
    """One file session. Only the disposable pair probe can retain the subscription."""

    def __init__(self, client, command, *, keep_subscribed=False):
        self.client = client
        self.command = command
        self.keep_subscribed = keep_subscribed
        self.channel = None
        self.subscription = None
        self.result = None
        self.unexpected_data = False

    def _check_quiet(self):
        if self.unexpected_data:
            raise ValueError("Unexpected file data outside a stream. Stop the trial.")

    def _receive(self, subscription, chunk):
        result = self.result
        if subscription is not self.subscription and result is not None and not result.done():
            result.set_result("Unexpected file data from an earlier subscription.")
        if result is None or result.done():
            self.unexpected_data = True
            return
        frame = self.frame
        frame.extend(chunk)
        if len(frame) < 6:
            return
        size = int.from_bytes(frame[2:6], "little")
        if size > 10240 or len(frame) > size + 10:
            result.set_result("File exceeds its declared or maximum length.")
        elif len(frame) == size + 10:
            crc = int.from_bytes(frame[-4:], "little")
            result.set_result("" if zlib.crc32(frame[:-4]) == crc else "File CRC mismatch.")

    async def _stop(self):
        self.subscription = None
        channel, self.channel = self.channel, None
        if channel is not None and self.client.is_connected:
            await self.client.stop_notify(channel)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self._stop()
        if exc_type is None:
            self._check_quiet()

    @asynccontextmanager
    async def select(self):
        self._check_quiet()
        channel = self.client.services.get_characteristic(characteristic(6, 2))
        if channel is None or not {"notify", "indicate"}.intersection(channel.properties):
            raise ValueError("No file-data notification channel on the selected brush.")
        await self.command(b"\x02\x01")
        if self.channel is None:
            # A queued callback can outlive stop_notify. Never let it supply a new file.
            token = self.subscription = object()
            await self.client.start_notify(channel, lambda _, data: self._receive(token, data))
            self.channel = channel
        try:
            self._check_quiet()
            self.frame = bytearray()
            self.result = asyncio.get_running_loop().create_future()
            await self.command(b"\x03")
            error = await asyncio.wait_for(self.result, timeout=30)
            if error:
                raise ValueError(error)
            self._check_quiet()
            yield bytes(self.frame)
        finally:
            self.result = None
            if not self.keep_subscribed:
                await self._stop()
        self._check_quiet()


@asynccontextmanager
async def selected_classic_file(client, command):
    """Select and stream one file, releasing notifications on exit."""
    async with ClassicFileReader(client, command) as reader:
        async with reader.select() as frame:
            yield frame


async def first_file(client, *, expected_count=None) -> bytes:
    """Read one Classic brushing file, omitting the application's erase request."""
    verified = None
    try:
        async with file_session(client) as command:
            count = await file_count(command)
            if expected_count is not None and count != expected_count:
                raise ValueError(f"Expected {expected_count} pending classic files, received {count}; no file selected.")
            if count == 0:
                raise ValueError("No classic brushing files are pending.")
            async with selected_classic_file(client, command) as frame:
                verified = frame
    except Exception as error:
        if verified is None:
            raise
        warnings.warn(f"File passed CRC, but closing the transfer failed: {error!r}", RuntimeWarning)
    return verified
