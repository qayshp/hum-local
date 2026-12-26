"""Fictional phone B. Only use on private pipes or an operator-authenticated SSH channel."""

from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import sqlite3
import sys
from tempfile import gettempdir

from cryptography.fernet import Fernet

from .sync_evidence import checkpoint
from .sync_lab import Client, _check, _encode, _valid_id, pair


MAX_LINE = 2 * 1024**2 + 1024
REVIEW = dict(by="synthetic reviewer", at="2026-12-26T10:00:00Z", reason="Test assignment")
TRUNCATED_EXIT = 75


class TruncatedFrame(ValueError):
    """The sender closed the stream in the middle of a bounded frame."""


def environment():
    root = Path(__file__).parent
    # Include all Python modules. Allow Git's line ending conversion on Windows.
    digest = sha256()
    for source in sorted(root.glob("*.py"), key=lambda path: path.name):
        digest.update(source.name.encode() + b"\0")
        digest.update(sha256(source.read_bytes().replace(b"\r\n", b"\n")).digest())
    return dict(system=platform.system(), python=platform.python_version(),
                sqlite=sqlite3.sqlite_version, cryptography=version("cryptography"),
                bleak=version("bleak"), modules=digest.hexdigest(),
                fixtures=[sha256(raw).hexdigest() for raw in pair()])


def read_line(stream):
    line = stream.readline(MAX_LINE + 1)
    if not line:
        raise EOFError("Peer disconnected")
    _check(len(line) <= MAX_LINE, "Oversized peer frame")
    if not line.endswith(b"\n"):
        raise TruncatedFrame("Incomplete peer frame")
    raw = line.removesuffix(b"\n").removesuffix(b"\r")
    message = json.loads(raw)
    _check(type(message) is dict and _encode(message) == raw, "Invalid peer frame")
    return message


def write_line(stream, data):
    raw = _encode(data) + b"\n"
    _check(len(raw) <= MAX_LINE, "Oversized peer frame")
    stream.write(raw)
    stream.flush()


def _step(client, key, message):
    action = message.get("action")
    if action == "accept":
        _check(message.keys() == {"action", "token"}, "Expected one reply")
        try:
            client.accept(key, message["token"].encode("ascii"))
        except PermissionError:
            return {"status": "refused"}
    else:
        _check(message.keys() == {"action"}, "Unexpected parameters")
        if action == "capture":
            client.capture()
        elif action == "enable":
            client.opt_in(True)
        elif action == "disable":
            client.opt_in(False)
        elif action == "upload":
            try:
                return {"token": client.request(key).decode("ascii")}
            except PermissionError:
                return {"status": "disabled"}
        elif action == "unassign":
            row, = (s for s in client.snapshot()["sessions"].values() if s["scores"])
            client.assign(row["receipts"][1], None, REVIEW)
        elif action == "checkpoint":
            return checkpoint(client)
        else:
            raise ValueError("Unsupported peer operation")
    return {"status": "ok"}


def serve(reader, writer):
    """One invocation owns just B's journal. Never accept a file path or shell command."""
    root = Path(gettempdir()).resolve()
    _check("HUM_SYNC_TMP" in os.environ and root == Path(os.environ["HUM_SYNC_TMP"]).resolve(),
           "Unexpected peer temporary directory")
    write_line(writer, environment())
    hello = read_line(reader)
    _check(hello.keys() == {"run", "resume", "key"} and _valid_id(hello["run"])
           and type(hello["resume"]) is bool, "Expected lab handshake")
    key = hello["key"].encode("ascii")
    Fernet(key)  # Reject malformed enrollment before creating a journal.
    label = sha256(hello["run"].encode("ascii") + key).hexdigest()[:32]
    folder = root / ("hum-sync-" + label)
    path = folder / "b.sqlite"
    if hello["resume"]:
        _check(not folder.is_symlink() and not path.is_symlink() and path.is_file(),
               "Missing peer journal")
    else:
        folder.mkdir(mode=0o700)
    with Client(path, "B") as client:
        write_line(writer, {"status": "ready"})
        while True:
            message = read_line(reader)
            if message in ({"action": "pause"}, {"action": "finish"}):
                break
            write_line(writer, _step(client, key, message))
    # A paused run intentionally retains B's pending journal across process exit.
    if message["action"] == "finish":
        path.unlink()
        folder.rmdir()
    write_line(writer, {"status": "closed"})


if __name__ == "__main__":
    try:
        serve(sys.stdin.buffer, sys.stdout.buffer)
    except TruncatedFrame:
        raise SystemExit(TRUNCATED_EXIT) from None
    except Exception:
        # Never include raw frames, keys, hostnames or paths in diagnostics.
        raise SystemExit("Synthetic peer stopped. Check its environment and journal.") from None
