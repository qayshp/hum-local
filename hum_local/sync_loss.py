"""Recover A's unsent review after B has independently changed the assignment."""

from base64 import b64decode, b64encode
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from . import sync_lab as lab, sync_recovery as recovery
from .consolidation_bundle import new_output
from .sync_conflict import _disabled, _edit, _message, _proof
from .sync_peer import write_line
from .sync_permissions import ScopedRelay, populate, read
from .sync_status import ClientStatus


def hold_backup(b, root, reader, writer, upload, accept):
    """B stores A's ciphertext without its recovery key. B has its own enrollment."""
    archive = root / "sealed"
    message = _message(reader, "stage", "archive")
    with new_output(archive) as out:
        out.write(b64decode(message["archive"], validate=True))
    write_line(writer, dict(archive_sha256=sha256(archive.read_bytes()).hexdigest()))
    _message(reader, "enable")
    b.opt_in(True)
    upload(b)
    accept(b, 5)
    _message(reader, "retrieve")
    write_line(writer, dict(archive=b64encode(archive.read_bytes()).decode("ascii")))
    for revision in (6, 7):
        _message(reader, "pull")
        upload(b)
        accept(b, revision)


def _stage(client, send, key, archive):
    recovery.keygen(key)
    status = ClientStatus()
    status.backup(client, archive, key)
    lab._check("Backup verified" in status.describe(client), "Unverified local backup")
    sealed = archive.read_bytes()
    digest = sha256(sealed).hexdigest()
    reply = send(action="stage", archive=b64encode(sealed).decode("ascii"))
    lab._check(reply == dict(archive_sha256=digest), "Peer did not retain this generation")
    return digest


def _replace(relay, send, root, old, request, key, digest):
    """A current grant must authorize the local restore even with the key available."""
    archive, target = root / "returned", root / "replacement"
    message = send(action="retrieve")
    lab._fields(message, "archive")
    sealed = b64decode(message["archive"], validate=True)
    lab._check(sha256(sealed).hexdigest() == digest, "Recovered a different generation")
    with new_output(archive) as out:
        out.write(sealed)

    def denied():
        recovery._expect_denial(relay.exchange, "A", request)
        recovery._expect_denial(relay.provision, "A", old, archive, target, key)
        lab._check(not target.exists(), "Denied restore published a journal")

    denied()
    fresh = relay.reenroll("A", household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                           expires=int(time.time()) + 600)
    denied()
    relay.provision("A", fresh, archive, target, key)
    return target, fresh


def _before_sync(client, key, expected, gui):
    _disabled(client, key)
    restored = _proof(client, 4, pending=True)
    lab._check(restored == expected, "Recovery changed the pending journal")
    status = ClientStatus()
    text = status.describe(client)
    lab._check(all(s in text for s in ("Pending 1", "Last sync unknown", "Backup unknown")),
               "A replacement inherited unsupported status")
    if gui:
        import tkinter as tk
        from .consolidated_viewer import ConsolidatedViewer

        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *_: errors.append(True)
        try:
            viewer = ConsolidatedViewer(root, journal=client, dashboard=True, status_provider=status)
            root.update()
            lab._check(not errors and viewer.dashboard.status["text"] == text
                       and viewer.review_button is None, "Incorrect replacement dashboard")
        finally:
            root.destroy()
        _disabled(client, key)
    return restored


def _retry(client, relay, fresh, missed, before):
    """The original reply is now stale, even though it names the correct events."""
    lab._check(_proof(client, 4, pending=True) == before, "Pending review lost on restart")
    client.opt_in(True)
    retry = client.request(fresh)
    try:
        client.accept(fresh, missed)
    except ValueError as exc:
        if str(exc) != "Stale or unrelated response":
            raise
        lab._check(_proof(client, 4, pending=True) == before, "Stale receipt advanced A")
    else:
        raise ValueError("Accepted the prior exchange's reply")
    committed = relay._read()
    client.accept(fresh, relay.exchange("A", retry))
    lab._check(relay._read() == committed, "Retry changed the committed history")


def trial(connect, *, gui=False):
    """Lose only a temporary client directory. The authority and recovery key survive."""
    with TemporaryDirectory(prefix="hum-loss-") as directory, connect() as send:
        root = Path(directory)
        keys = {}
        key = root / "recovery-key"
        with ScopedRelay(root / "relay", keys, root / "policy", create=True) as relay:

            def exchange(action, **params):
                request = send(action=action, **params)
                lab._fields(request, "token")
                reply = relay.exchange("B", request["token"].encode("ascii"))
                return send(action="accept", token=reply.decode("ascii"))

            def compare(client, revision, observed):
                expected = _proof(client, revision)
                lab._check(lab._encode(observed) == lab._encode(expected), "Peer evidence differs")
                for profile, count in zip((lab.PERSON, lab.SECOND_PERSON), expected["profile_counts"]):
                    totals = read(client, relay, keys["A"], "totals", profile=profile)
                    lab._check(totals == dict(sessions=count, scored=count if profile == lab.SECOND_PERSON else 0),
                               "Relay totals disagree")
                return expected

            with TemporaryDirectory(dir=root) as lost, lab.Client(Path(lost) / "a", "A") as a:
                with lab.Client(Path(lost) / "seed", "B") as seed:
                    ids = populate(relay, a, seed)
                initial = a.snapshot()
                first = initial["sessions"][ids[500]]["person"]
                owner = initial["sessions"][ids[16000]]["person"]
                baseline = compare(a, 4, exchange("loss", key=keys["B"].decode("ascii"), gui=gui))
                old = keys["A"]
                request = a.request(old)
                a.accept(old, relay.exchange("A", request))  # Prove the old request was valid.
                a.opt_in(False)
                moved = _edit(a, first, "Move to the other person", gui)
                _disabled(a, old)
                peer_edit = send(action="offline")
                backed_up = _proof(a, 4, pending=True)
                digest = _stage(a, send, key, Path(lost) / "archive")
                lab._check(relay._read()[1] == 4, "Offline edit escaped before loss")
            lab._check(not Path(lost).exists(), "Original client or local archive survived")
            relay.revoke("A")

            peer_only = exchange("enable")
            committed, cursor, _ = relay._read()
            cleared = committed[-1]["id"]
            lab._check(cursor == 5 and peer_edit["log_sha256"] == lab._prefix(committed)
                       and peer_edit["revision"] == 4 and peer_edit["pending"] == 1
                       and peer_edit["attribution"] == "unassigned"
                       and lab._encode(peer_only) == lab._encode(dict(peer_edit, revision=5, pending=0)),
                       "B failed to confirm its edit")
            target, fresh = _replace(relay, send, root, old, request, key, digest)
            lab._check(relay._read()[:2] == (committed, 5), "Provisioning published an edit")
            with lab.Client(target, "A") as replacement:
                restored = _before_sync(replacement, fresh, backed_up, gui)
                pending = replacement._read()[0][-1]
                replacement.opt_in(True)
                missed = relay.exchange("A", replacement.request(fresh))
                lab._check(relay._read()[:2] == (committed + [pending], 6)
                           and [(e["phone"], e["base"], e["id"]) for e in (committed[-1], pending)]
                           == [("B", 4, cleared), ("A", 4, moved)], "Incorrect conflict history")
            with lab.Client(target, "A") as replacement:
                _retry(replacement, relay, fresh, missed, backed_up)
                conflict = compare(replacement, 6, exchange("pull"))
                decision = _edit(replacement, owner, "Restore the historical owner", gui, [moved, cleared])
                replacement.sync(relay, fresh)
                resolved = compare(replacement, 7, exchange("pull"))
                final = replacement.snapshot()
                lab._check(final["sessions"] == initial["sessions"] and final["receipts"] == initial["receipts"]
                           and {moved, cleared, decision} <= final["decisions"].keys(),
                           "Resolution lost original evidence")
                recovery._expect_denial(relay.exchange, "A", request)

    return dict(gui=gui, baseline=baseline, backed_up=backed_up, archive_sha256=digest,
                old_request_denied=True, restored=restored, restored_sharing=False,
                missed_reply_revision=6, conflict=conflict, resolved=resolved)
