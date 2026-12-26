"""Offline encrypted backups of one complete Phase 2 collection."""

import argparse
import os
from pathlib import Path
import sqlite3
import stat
from tempfile import TemporaryDirectory

from . import consolidation_bundle as bundle
from .consolidation import HistoryStore
from .history_projection import project


_HEADER = b"HumLocal-Consolidated\x01"
_KEY_HEADER = b"HumLocal-Consolidated-Key\x01"
_NONCE_BYTES = 12
_TAG_BYTES = 16
_OVERHEAD = len(_HEADER) + _NONCE_BYTES + _TAG_BYTES


def _read(path: Path, limit: int) -> bytes:
    if not path.is_file():
        raise ValueError("Expected a regular input file")
    with path.open("rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("Unsupported or oversized input")
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError("Input size changed while reading")
        return data


def keygen(destination: Path) -> None:
    """Create a separate random key file. Protect and retain it independently."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    with bundle.new_output(destination) as stream:
        stream.write(_KEY_HEADER + AESGCM.generate_key(bit_length=256))


def _cipher(key_file: Path):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    size = len(_KEY_HEADER) + 32
    raw = _read(key_file, size)
    if len(raw) != size or not raw.startswith(_KEY_HEADER):
        raise ValueError("Expected a consolidated history key file v1")
    return AESGCM(raw[len(_KEY_HEADER):])


def _encrypt(raw: bytes, destination: Path, key_file: Path):
    nonce = os.urandom(_NONCE_BYTES)
    ciphertext = _cipher(key_file).encrypt(nonce, raw, _HEADER)
    with bundle.new_output(destination) as stream:
        stream.write(_HEADER + nonce)
        stream.write(ciphertext)


def _validated(raw: bytes):
    state, objects = bundle.read_bundle_bytes(raw)
    project(state, objects)  # Validate references, identities, measurements and decisions.
    bundle.checked_manifest(state, objects)  # Must remain exportable after replay.
    return state, objects


def _open(source: Path, key_file: Path):
    from cryptography.exceptions import InvalidTag

    data = _read(source, bundle.MAX_BUNDLE_BYTES + _OVERHEAD)
    if len(data) <= _OVERHEAD or not data.startswith(_HEADER):
        raise ValueError("Expected an encrypted consolidated backup v1")
    start = len(_HEADER) + _NONCE_BYTES
    try:
        raw = _cipher(key_file).decrypt(data[len(_HEADER):start], data[start:], _HEADER)
    except InvalidTag as exc:
        raise ValueError("Backup authentication failed") from exc
    return raw, _validated(raw)


def backup(database: Path, destination: Path, key_file: Path) -> None:
    """Capture one validated SQLite transaction without writing a plaintext ZIP."""
    with HistoryStore(database) as store:
        raw = bundle.bundle_bytes(*store.collection())
    _encrypt(raw, destination, key_file)


def seal(source: Path, destination: Path, key_file: Path) -> None:
    """Validate and encrypt the exact bytes of an existing portable ZIP."""
    raw = _read(source, bundle.MAX_BUNDLE_BYTES)
    _validated(raw)
    _encrypt(raw, destination, key_file)


def verify(source: Path, key_file: Path) -> None:
    """Authenticate and replay all inputs and decisions in memory."""
    _open(source, key_file)


def unseal(source: Path, destination: Path, key_file: Path) -> None:
    """Write the exact verified plaintext ZIP to a new private file."""
    raw, _ = _open(source, key_file)
    with bundle.new_output(destination) as stream:
        stream.write(raw)


def restore(source: Path, destination: Path, key_file: Path) -> None:
    """Restore to a new private SQLite file after checking the entire collection."""
    _, collection = _open(source, key_file)
    # Never attach an earlier generation's SQLite recovery files to a new database.
    if any(os.path.lexists(str(destination) + suffix)
           for suffix in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("Choose a fresh database path including sidecars")
    with TemporaryDirectory(dir=destination.parent, prefix=".hum-restore-") as folder:
        staged = Path(folder) / "restored.sqlite"
        with HistoryStore(staged, create=True) as store:
            store.restore_collection(*collection)
        with HistoryStore(staged) as check:
            if check.collection() != collection:
                raise ValueError("Restored history differs from backup")
        bundle.publish_new(staged, destination)


def rehearse() -> str:
    """Exercise two disposable generations with conflicting fictional reviews."""
    from .consolidation_demo import pair

    with TemporaryDirectory(prefix="hum-drill-") as folder:
        root = Path(folder)
        key, first, latest = root / "key", root / "first", root / "latest"
        keygen(key)
        with TemporaryDirectory(dir=root) as live:
            database = Path(live) / "live.sqlite"
            review = dict(by="fixture reviewer", at="2026-12-26T12:00:00Z", reason="Demo")
            with HistoryStore(database, create=True) as store:
                for name, raw in zip("AB", pair(), strict=True):
                    store.import_bytes(raw, kind="coach", installation=name)
                handles = {r["installation"]: k for k, r in store.snapshot()["brushes"].items()}
                store.confirm_handle(handles["B"], handles["A"], review=review)
                shared, = (s for s in store.snapshot()["sessions"].values() if s["scores"])
                left, right = shared["receipts"]
                store.assign(left, None, review=review)
                store.assign(right, shared["person"], review=review)
                expected = store.snapshot()
                original = bundle.bundle_bytes(*store.collection())
            backup(database, first, key)

        # Simulate losing the live database and capturing an empty replacement.
        empty = root / "empty.sqlite"
        with HistoryStore(empty, create=True):
            pass
        backup(empty, latest, key)
        restore(latest, root / "new.sqlite", key)
        with HistoryStore(root / "new.sqlite") as store:
            if any(store.snapshot().values()):
                raise ValueError("Expected an empty second generation")
        restore(first, root / "old.sqlite", key)
        with HistoryStore(root / "old.sqlite") as store:
            view = store.snapshot()
            if (view != expected or bundle.bundle_bytes(*store.collection()) != original
                    or sum(s["attribution"] == "review" for s in view["sessions"].values()) != 1):
                raise ValueError("Synthetic restore mismatch")
        return (f"consolidated: {len(view['sessions'])} sessions, {len(view['receipts'])} receipts, "
                "one pending review. First generation restored with byte-identical ZIP.")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo unrecognized arguments, which could include credentials.
        super().error("Check the arguments with --help. Supply only a path for --key-file.")


def main() -> None:
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("demo", help="Run a synthetic drill from a source checkout")
    generate = commands.add_parser("keygen", help=keygen.__doc__)
    generate.add_argument("destination", metavar="KEYFILE", type=Path)
    for fn, source, output in (
        (backup, "DATABASE", "BACKUP"), (seal, "ZIP", "BACKUP"), (verify, "BACKUP", None),
        (unseal, "BACKUP", "NEW_ZIP"), (restore, "BACKUP", "NEW_DATABASE"),
    ):
        command = commands.add_parser(fn.__name__, help=fn.__doc__, allow_abbrev=False)
        command.set_defaults(operation=fn)
        command.add_argument("source", metavar=source, type=Path)
        if output:
            command.add_argument("destination", metavar=output, type=Path)
        command.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "demo":
            print(rehearse())
            return
        if args.action == "keygen":
            keygen(args.destination)
        elif args.action == "verify":
            verify(args.source, args.key_file)
        else:
            args.operation(args.source, args.destination, args.key_file)
    except ModuleNotFoundError as exc:
        if exc.name != "cryptography":
            raise
        parser.exit(2, "Install the recovery-drill extra.\n")
    except FileExistsError:
        parser.exit(2, "Choose a new destination without existing files or SQLite sidecars.\n")
    except (OSError, sqlite3.Error, ValueError, OverflowError, RecursionError):
        # Input validation exceptions and OS messages can contain private values and paths.
        parser.exit(2, "Operation failed. Check the files, key, permissions and collection integrity.\n")
    print(f"{args.action} completed.")


if __name__ == "__main__":
    main()
