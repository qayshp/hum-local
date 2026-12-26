"""Recover one lost synthetic sync client. Run the disposable drill without arguments."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:
    if __name__ == "__main__":
        raise SystemExit("Install the recovery-drill extra to run the synthetic restore.") from None
    raise

from . import sync_lab as lab
from .consolidation import require_new_database
from .consolidation_bundle import new_output, publish_new
from .encrypted_history import _read
from .sync_evidence import checkpoint


_HEADER = b"HumLocal-Sync-Client\x01"
_KEY_HEADER = b"HumLocal-Sync-Client-Key\x01"
_NONCE_BYTES = 12
_TAG_BYTES = 16


def keygen(destination: Path) -> None:
    """Keep this disposable recovery key separate from enrollment and Phase 2 keys."""
    lab._check_filename(destination)
    with new_output(destination) as stream:
        stream.write(_KEY_HEADER + AESGCM.generate_key(bit_length=256))


def _cipher(key_file: Path):
    size = len(_KEY_HEADER) + 32
    key = _read(key_file, size)
    lab._check(len(key) == size and key.startswith(_KEY_HEADER), "Expected a client recovery key v1")
    return AESGCM(key[len(_KEY_HEADER):])


def _validate(record, phone):
    lab._fields(record, "version household profiles phone cursor prefix digest events")
    lab._check(type(record["version"]) is int and record["version"] == lab.VERSION
               and record["household"] == lab.HOUSEHOLD and record["profiles"] == sorted(lab.PROFILES)
               and record["phone"] == phone and phone in lab._PHONES, "Wrong journal version or scope")
    events, cursor = record["events"], record["cursor"]
    lab._check(type(events) is list and type(cursor) is int and 0 <= cursor <= len(events)
               and record["prefix"] == lab._prefix(events[:cursor])
               and record["digest"] == lab._prefix(events), "Inconsistent journal or cursor")
    lab._replay(events)
    # A local edit made while a request was in flight can have an older base.
    lab._check(all(e["phone"] == phone and e["base"] <= cursor for e in events[cursor:]),
               "Pending work must be local and based on a confirmed revision")
    return events, cursor


def backup(client: lab.Client, destination: Path, key_file: Path) -> None:
    """Seal the exact confirmed prefix and pending suffix from one committed read."""
    if not isinstance(client, lab.Client) or client.db.in_transaction:
        raise ValueError("Expected a client outside any transaction")
    with client.db:
        client.db.execute("BEGIN")
        phone = client.phone
        lab._check(client.db.execute("PRAGMA application_id").fetchone() == (0x48554D53,)
                   and client.db.execute("PRAGMA user_version").fetchone() == (1,)
                   and client.db.execute("SELECT role FROM lab").fetchall() == [(phone,)],
                   "Wrong client journal")
        events, cursor, _ = client._read()
    lab._check(type(cursor) is int, "Invalid journal cursor")
    record = dict(version=lab.VERSION, household=lab.HOUSEHOLD, profiles=sorted(lab.PROFILES),
                  phone=phone, cursor=cursor, prefix=lab._prefix(events[:cursor]),
                  digest=lab._prefix(events), events=events)
    _validate(record, phone)
    nonce = os.urandom(_NONCE_BYTES)
    sealed = _HEADER + nonce + _cipher(key_file).encrypt(nonce, lab._encode(record), _HEADER)
    lab._check(len(sealed) <= lab._MAX_MESSAGE, "Oversized journal backup")
    lab._check_filename(destination)
    with new_output(destination) as stream:
        stream.write(sealed)


def _open(archive, key_file, phone):
    data = _read(archive, lab._MAX_MESSAGE)
    start = len(_HEADER) + _NONCE_BYTES
    lab._check(data.startswith(_HEADER) and len(data) > start + _TAG_BYTES, "Expected a client backup v1")
    try:
        raw = _cipher(key_file).decrypt(data[len(_HEADER):start], data[start:], _HEADER)
    except InvalidTag as exc:
        raise ValueError("Client backup authentication failed") from exc
    try:
        record = json.loads(raw)
        lab._check(lab._encode(record) == raw, "Noncanonical journal backup")
        return _validate(record, phone)
    except (KeyError, TypeError, RecursionError, OverflowError) as exc:
        raise ValueError("Invalid client backup") from exc


def restore(archive: Path, destination: Path, key_file: Path, *, phone: str) -> None:
    """Rebuild a fresh client with sharing disabled. Never enroll it or contact a relay."""
    lab._check_filename(destination)
    require_new_database(destination)
    events, cursor = _open(archive, key_file, phone)
    with TemporaryDirectory(dir=destination.parent, prefix=".hum-client-") as folder:
        staged = Path(folder) / "client.sqlite"
        with lab.Client(staged, phone) as client, client._write():
            client._commit(events, cursor)
        with lab.Client(staged, phone) as reopened:
            lab._check(lab._encode(reopened._read()) == lab._encode((events, cursor, 0)),
                       "Restored journal differs or sharing is enabled")
        require_new_database(destination)
        publish_new(staged, destination)


def _expect_denial(operation, *args):
    try:
        operation(*args)
    except PermissionError:
        return
    raise ValueError("Expected access to be denied")


def run():
    """Discard a client with both an unacknowledged change and a never-sent change."""
    review = dict(by="fixture reviewer", at="2026-12-26T00:00:00Z", reason="Synthetic review")
    grant = dict(household=lab.HOUSEHOLD, profiles=lab.PROFILES, expires=int(time.time()) + 600)
    with TemporaryDirectory(prefix="hum-client-drill-") as folder:
        root = Path(folder)
        key, archive, restored = root / "recovery-key", root / "archive", root / "restored"
        keygen(key)
        with lab.Relay(root / "relay", {}) as relay, lab.Client(root / "a", "A") as a:
            ka = relay.enroll("A", **grant)
            old = relay.enroll("B", **grant)
            with TemporaryDirectory(dir=root) as lost, lab.Client(Path(lost) / "b", "B") as b:
                for client in (a, b):
                    client.capture()
                    client.opt_in(True)
                b.sync(relay, old)
                a.sync(relay, ka)
                aliases = {v["installation"]: k for k, v in a.snapshot()["brushes"].items()}
                a.match(aliases["B"], aliases["A"], review)
                a.sync(relay, ka)
                b.sync(relay, old)
                row, = (s for s in b.snapshot()["sessions"].values() if s["scores"])
                left, right = row["receipts"]
                b.assign(left, None, review)
                stale = relay.exchange("B", b.request(old))
                b.assign(right, row["person"], review)
                before = checkpoint(b)
                lab._check(before["revision"] == 3 and before["pending"] == 2
                           and before["sessions"] == 2 and before["receipts"] == 3
                           and before["decisions"] == 3 and before["scores"] == [8]
                           and before["conflicts"] == 1 and relay._read()[1] == 4,
                           "Unexpected starting queue")
                backup(b, archive, key)

            lab._check(not Path(lost).exists(), "Original client directory survived")
            relay.revoke("B")
            restore(archive, restored, key, phone="B")
            with lab.Client(restored, "B") as replacement:
                lab._check(checkpoint(replacement) == before, "Lost evidence during recovery")
                _expect_denial(replacement.request, old)
                replacement.opt_in(True)
                _expect_denial(replacement.accept, old, stale)
                _expect_denial(replacement.sync, relay, old)
                fresh = relay.reenroll("B", **grant)
                _expect_denial(replacement.sync, relay, old)
                replacement.sync(relay, fresh)
                replacement.sync(relay, fresh)
                a.sync(relay, ka)
                expected = dict(before, revision=5, pending=0)
                lab._check(checkpoint(a) == checkpoint(replacement) == expected,
                           "Retry changed evidence or duplicated an operation")
        print("Restored 3 confirmed and 2 pending events with sharing off. "
              "After re-enrollment both clients reached revision 5 with empty queues, "
              "3 receipts, 2 sessions and one unresolved review.")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__, allow_abbrev=False).parse_args()
    run()
