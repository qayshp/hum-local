"""Move only a sealed synthetic queue to a trusted full-access replacement."""

from base64 import b64decode, b64encode
from dataclasses import asdict
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from . import dashboard, sync_lab as lab, sync_recovery as recovery
from .consolidation import HistoryStore
from .consolidation_bundle import new_output
from .sync_evidence import checkpoint
from .sync_peer import REVIEW, read_line, write_line
from .sync_permissions import ScopedRelay, populate


def _proof(client):
    """Check a fresh read-only Phase 2 snapshot and hash all displayed row inputs."""
    with TemporaryDirectory(prefix="hum-dashboard-check-") as directory:
        path = Path(directory) / "copy.sqlite"
        client.materialize(path)
        with HistoryStore(path, read_only=True) as store:
            data = dashboard.sessions(store.snapshot())
    disputed, = data.select(person="review")
    lab._check(len(data.records) == 2 and disputed.duration_ms == 16000
               and disputed.coverage == 8 and len(disputed.times) == 16
               and sum(value == 0 for value in disputed.times.values()) == 14
               and sum(bool(row.times) for row in data.records) == 1,
               "Unexpected recovered dashboard")
    rows = [dict(asdict(row), day=row.day.isoformat() if row.day else None)
            for row in sorted(data.records, key=lambda r: r.key)]
    digest = sha256(lab._encode(dict(rows=rows, people=data.people, brushes=data.brushes))).hexdigest()
    return dict(checkpoint(client), dashboard_sha256=digest, estimated_zones=len(disputed.times))


def _stage(relay, a, send, archive, recovery_key):
    """The first response acknowledges only a sealed file. Its key stays here."""
    recovery.keygen(recovery_key)
    with TemporaryDirectory(prefix="hum-lost-") as lost, lab.Client(Path(lost) / "b", "B") as b:
        ids = populate(relay, a, b)
        old = relay.keys["B"]
        scored = b.snapshot()["sessions"][ids[16000]]
        left, right = scored["receipts"]
        b.assign(left, None, REVIEW)
        request = b.request(old)
        relay.exchange("B", request)  # Committed, but the reply never reaches B.
        b.assign(right, scored["person"], REVIEW)
        before = _proof(b)
        lab._check(before["revision"] == 4 and before["pending"] == 2
                   and before["receipts"] == 3 and before["conflicts"] == 1
                   and before["decisions"] == 4 and relay._read()[1] == 5,
                   "Expected one missed reply and one unsent edit")
        recovery.backup(b, archive, recovery_key)
        sealed = archive.read_bytes()
        digest = sha256(sealed).hexdigest()
        staged = send(action="recover", archive=b64encode(sealed).decode("ascii"))
        lab._check(staged == dict(archive_sha256=digest), "Peer archive differs")
    lab._check(not Path(lost).exists(), "Original client directory survived")
    relay.revoke("B")
    fresh = relay.reenroll("B", household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                           expires=int(time.time()) + 600)
    recovery._expect_denial(relay.exchange, "B", request)
    return before, digest, fresh


def _release(relay, fresh, send, **message):
    """Serialize each key handoff with grant changes on the current authority."""
    with relay._write():
        # BEGIN IMMEDIATE on the main journal may defer the write reservation
        # on an attached file. Reserve the grant table without changing a row.
        relay.db.execute("UPDATE policy.grants SET revoked=revoked WHERE 0")
        key, profiles = relay._access("B")
        if profiles != lab.PROFILES or not compare_digest(key, fresh):
            raise PermissionError("Full replacement authorization required")
        return send(**message)


def transfer(connect, *, gui=False):
    """The channel authenticates and verifies a fresh, dedicated operator peer."""
    with TemporaryDirectory(prefix="hum-transfer-") as folder, connect() as send:
        root = Path(folder)
        keys = {}
        archive, recovery_key = root / "archive", root / "recovery-key"
        with (ScopedRelay(root / "relay", keys, root / "policy", create=True) as relay,
              lab.Client(root / "a", "A") as a):
            before, digest, fresh = _stage(relay, a, send, archive, recovery_key)
            # Dry-run release under the current policy. The validated copy never
            # leaves the custodian and is gone before the remote restore begins.
            with TemporaryDirectory(dir=root) as check:
                relay.provision("B", fresh, archive, Path(check) / "verify", recovery_key)
            archive.unlink()
            recovery_bytes = b64encode(recovery_key.read_bytes()).decode("ascii")
            restored = _release(relay, fresh, send, action="release", recovery=recovery_bytes)
            lab._check(lab._encode(restored) == lab._encode(dict(sharing=False, proof=before)),
                       "Offline restore changed B")
            if gui:
                lab._check(send(action="inspect") == {"status": "verified"}, "Dashboard inspection failed")

            expected = dict(before, revision=6, pending=0)
            for action in ("enable", "retry"):
                if action == "enable":
                    upload = _release(relay, fresh, send, action=action, enrollment=fresh.decode("ascii"))
                else:
                    upload = send(action=action)
                lab._fields(upload, "token")
                reply = relay.exchange("B", upload["token"].encode("ascii"))
                result = send(action="accept", token=reply.decode("ascii"))
                lab._check(lab._encode(result) == lab._encode(expected), "Peer retry changed the queue or dashboard")
            a.sync(relay, keys["A"])
            lab._check(_proof(a) == expected, "Recovered clients disagree")
    # Only local expected values whose peer comparisons passed can reach stdout.
    return dict(archive_sha256=digest, restored=before, confirmed=expected,
                restored_sharing=False, old_request_denied=True, exchanges=2, gui=gui)


def _inspect(client, path):
    """Check a disposable offline export in the actual read-only window before enrollment."""
    import tkinter as tk
    from .consolidated_viewer import ConsolidatedViewer

    client.materialize(path)
    before = sha256(path.read_bytes()).digest()
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda *_: errors.append(True)
    window = None
    try:
        window = ConsolidatedViewer(root, path, dashboard=True)
        deadline = time.monotonic() + 10
        while window.pending and time.monotonic() < deadline:
            root.update()
            time.sleep(0.01)
        root.update()
        pane = window.dashboard
        lab._check(pane and window.review_button is None and
                   [v["text"] for v, _ in pane.metrics] == ["2", "1 / 2", "8.25 s", "8.0%"],
                   "Unexpected recovered totals")
        pane.person.current(pane.people.index("review"))
        pane.person.event_generate("<<ComboboxSelected>>")
        pane.tabs.select(2)
        root.update()
        times = [pane.surfaces.item(i, "values")[1] for i in pane.surfaces.get_children()]
        lab._check(sorted(times) == ["0.00 s"] * 14 + ["2.50 s", "3.50 s"], "Missing surface details")
        pane.open.invoke()
        root.update()
        lab._check(not errors and len(window.shown) == 1 and window.shown[0].values[1] == "Needs review"
                   and window.detail.get("1.0", "end").count("Decision ·") == 2, "Lost disputed edits")
    finally:
        root.destroy()
        if window:
            window.reader.join()
    lab._check(sha256(path.read_bytes()).digest() == before and not client._read()[2],
               "Inspection changed offline state")


def _next(reader, action, fields=""):
    message = read_line(reader)
    lab._fields(message, "action " + fields)
    lab._check(message["action"] == action, "Unexpected replacement phase")
    return message


def receive(message, root, reader, writer):
    """Respond only in order, without accepting client paths or choosing a household."""
    lab._fields(message, "action archive")
    lab._check(message["action"] == "recover", "Expected a sealed archive")
    archive, key, path = root / "sealed", root / "key", root / "replacement.sqlite"
    with new_output(archive) as out:
        out.write(b64decode(message["archive"], validate=True))
    write_line(writer, dict(archive_sha256=sha256(archive.read_bytes()).hexdigest()))

    unlock = _next(reader, "release", "recovery")
    with new_output(key) as out:
        out.write(b64decode(unlock["recovery"], validate=True))
    recovery.restore(archive, path, key, phone="B")
    key.unlink()
    with lab.Client(path, "B") as b:
        lab._check(b._read()[2] == 0 and b.pending == 2, "Unexpected initial client state")
        write_line(writer, dict(sharing=False, proof=_proof(b)))
        request = read_line(reader)
        if request == {"action": "inspect"}:
            _inspect(b, root / "review.sqlite")
            write_line(writer, {"status": "verified"})
            request = read_line(reader)
        lab._fields(request, "action enrollment")
        lab._check(request["action"] == "enable", "Expected fresh enrollment")
        fresh = request["enrollment"].encode("ascii")
        b.opt_in(True)
        for attempt in range(2):
            if attempt:
                _next(reader, "retry")
            write_line(writer, dict(token=b.request(fresh).decode("ascii")))
            reply = _next(reader, "accept", "token")
            b.accept(fresh, reply["token"].encode("ascii"))
            write_line(writer, _proof(b))
