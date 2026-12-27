"""Run two independent synthetic reviewers against a disposable loopback service."""

from contextlib import contextmanager
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
import sys
import tempfile

try:
    from . import scoped_dashboard, sync_conflict as review, sync_lab as lab
    from .sync_http import Gateway, Remote, redeem, serve
    from .sync_peer import REVIEW
    from .sync_permissions import query
    from .sync_recovery import _expect_denial
    from .sync_service import Service
    from .sync_upload import MAX_CHUNK
except ModuleNotFoundError as exc:
    if __name__ == "__main__" and exc.name in ("cryptography", "bleak"):
        raise SystemExit("Install the package with the recovery-drill extra.") from None
    raise


def _resume(client, remote, key, upload):
    data = lab.pair()[0]
    offset = remote.offset(upload)
    lab._check(offset == len(data) // 2, "Wrong restart offset")
    lab._check(remote.put(upload, 0, data[:offset]) == offset, "Retry moved the offset")
    for start in range(offset, len(data), MAX_CHUNK):
        chunk = data[start:start + MAX_CHUNK]
        lab._check(remote.put(upload, start, chunk) == start + len(chunk), "Incomplete upload")
    reply = remote.exchange("A", client.request(key), uploads={sha256(data).hexdigest(): upload})
    client.accept(key, reply)
    lab._check(not client.pending, "Capture not confirmed")
    return offset


def _person(view, local_id):
    person, = (k for k, row in view["people"].items() if row["local_id"] == local_id)
    return person


def _review(client, remote, key, action):
    """Each step opens the local journal afresh. No peer reads another's files."""
    if action == "capture":
        client.sync(remote, key)
        return
    if action == "baseline" and client.phone == "A":
        client.sync(remote, key)
        view = client.snapshot()
        handles = {h["installation"]: k for k, h in view["brushes"].items()}
        client.match(handles["B"], handles["A"], REVIEW)
        row, = (s for s in view["sessions"].values() if s["motor_ms"] == 500)
        client.assign(row["receipts"][0], _person(view, lab.PERSON), REVIEW)
    elif action == "offline":
        client.opt_in(False)
        target = _person(client.snapshot(), lab.PERSON) if client.phone == "A" else None
        review._edit(client, target, "Dispute the historical owner", False)
        review._disabled(client, key)
        return review._proof(client, 4, pending=True)
    elif action == "lose-reply":
        client.opt_in(True)
        # Discard a successful HTTP response before the local confirmation transaction.
        remote.exchange(client.phone, client.request(key))
        return review._proof(client, 4, pending=True)
    elif action == "conflict":
        lab._check(client.pending == 1, "Lost pending correction on reopen")
        client.opt_in(True)
    elif action == "resolve" and client.phone == "A":
        events, revision, _ = client._read()
        corrections = events[4:]
        lab._check(revision == 6 and [(e["phone"], e["base"]) for e in corrections]
                   == [("B", 4), ("A", 4)], "Expected concurrent reviews")
        review._edit(client, _person(client.snapshot(), lab.SECOND_PERSON),
                     "Restore the historical owner", False, [e["id"] for e in corrections])
    elif action == "revoked":
        _expect_denial(query, remote.query, client.phone, key, "dashboard")
        prior = client._read()[0][-1]["id"]
        review._edit(client, None, "Local correction after revocation", False, [prior])
        _expect_denial(remote.exchange, client.phone, client.request(key))
        client.opt_in(False)
        return review._proof(client, 7, pending=True)

    revision = {"baseline": 4, "conflict": 6, "resolve": 7, "retained": 7}[action]
    client.sync(remote, key)
    view = client.snapshot()
    lab._check(query(remote.query, client.phone, key, "dashboard")
               == scoped_dashboard.encode(view["sessions"], view["candidates"]),
               "Service dashboard differs from local history")
    return review._proof(client, revision)


def _worker(pipe, folder, phone):
    # Keep nested checkpoint files inside the parent's cleanup boundary, even on kill.
    tempfile.tempdir = str(folder)
    path = folder / "journal.sqlite"
    with pipe:
        try:
            action, port, invitation = pipe.recv()
            lab._check(action == "enroll", "Expected an invitation")
            with lab.Client(path, phone) as client:
                client.capture()
                key = redeem(port, phone, invitation)
                review._disabled(client, key)
                client.opt_in(True)
                pending = client.pending
            pipe.send(pending)
            upload = None
            while pipe.poll(90):
                action, port, _ = pipe.recv()
                if action == "end":
                    return
                remote = Remote(port, phone, key) if port is not None else None
                with lab.Client(path, phone) as client:
                    if action == "pause":
                        data = lab.pair()[0]
                        upload = remote.begin(len(data), sha256(data).hexdigest())
                        result = remote.put(upload, 0, data[:len(data) // 2])
                    elif action == "resume":
                        result = _resume(client, remote, key, upload)
                    else:
                        result = _review(client, remote, key, action)
                pipe.send(result)
            raise TimeoutError
        except Exception:
            # Never echo invitations, request data or remote errors via child stderr.
            raise SystemExit(1) from None


@contextmanager
def _peer(root, phone):
    folder = root / phone
    folder.mkdir(mode=0o700)
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    with parent, child:
        process = ctx.Process(target=_worker, args=(child, folder, phone))
        process.start()
        child.close()

        def send(action, port=None, invitation=None):
            try:
                parent.send((action, port, invitation))
                if not parent.poll(45):
                    raise TimeoutError("Reviewer timed out")
                return parent.recv()
            except (EOFError, BrokenPipeError, ConnectionResetError):
                raise ValueError(f"Reviewer {phone} failed during {action}") from None

        try:
            yield send
            parent.send(("end", None, None))
            process.join(timeout=5)
            lab._check(process.exitcode == 0, "Reviewer failed to close")
        finally:
            if process.is_alive():
                process.kill()
                process.join(timeout=5)
            process.close()


def _listen(pipe, root, authority, keys, issuing):
    """One ephemeral service process. Only the operator can start or stop it."""
    with pipe:
        try:
            tempfile.tempdir = str(root.parent)
            gateway = Gateway(Service(root, authority, keys))
            invitations = {name: gateway.invite(name) for name in lab._PHONES} if issuing else {}
            with serve(gateway) as port:
                pipe.send((port, invitations))
                lab._check(pipe.poll(120) and pipe.recv() == "stop", "Listener timed out")
            # The operator keeps synthetic credentials between service lifetimes.
            pipe.send(keys if issuing else {})
        except Exception:
            raise SystemExit(1) from None


@contextmanager
def _server(host, *, issuing=False):
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    with parent, child:
        process = ctx.Process(target=_listen, args=(child, host.root, host.authority, host.keys, issuing))
        process.start()
        child.close()
        try:
            lab._check(parent.poll(30), "Listener startup timed out")
            yield parent.recv()
            parent.send("stop")
            lab._check(parent.poll(15), "Listener shutdown timed out")
            issued = parent.recv()
            process.join(timeout=5)
            lab._check(process.exitcode == 0, "Listener failed to stop")
            if issuing:
                lab._check(issued.keys() == set(lab._PHONES), "Enrollment incomplete")
                host.keys.update(issued)
        finally:
            if process.is_alive():
                process.kill()
                process.join(timeout=5)
            process.close()


def _compare(host, a, b):
    head = host.head()
    lab._check(a == b and a["revision"] == head.revision and a["log_sha256"] == head.history,
               "Reviewer or service evidence differs")
    return a


def run():
    """No journal or capture moves through the operator's private control pipes."""
    with tempfile.TemporaryDirectory(prefix="hum-http-") as folder:
        root = Path(folder)
        stores = (root / "service", root / "decision.sqlite", {})
        with _peer(root, "A") as a, _peer(root, "B") as b:
            host = Service(*stores, create=True)
            with _server(host, issuing=True) as (port, invitations):
                for phone, send in (("A", a), ("B", b)):
                    lab._check(send("enroll", port, invitations[phone]) == 1,
                               "Missing queued capture")
                initial = host.head()
                cut = a("pause", port)

            host = Service(*stores)
            lab._check(initial.revision == 0 and host.head() == initial, "Partial capture published")
            with _server(host) as (port, _):
                lab._check(a("resume", port) == cut, "Resume skipped original bytes")
                b("capture", port)
                baseline = _compare(host, a("baseline", port), b("baseline", port))
                before = host.head()

            # Neither client has a running service or a port while editing and exporting.
            pending = [a("offline"), b("offline")]
            host = Service(*stores)
            lab._check(host.head() == before, "Offline edits reached the service")
            with _server(host) as (port, _):
                lost = b("lose-reply", port)
                committed = host.head()
                lab._check(lost == pending[1] and committed.revision == 5
                           and committed.history == lost["log_sha256"], "Lost acknowledgement mismatch")
            with _server(host) as (port, _):
                conflict = _compare(host, a("conflict", port), b("conflict", port))
                resolved = _compare(host, a("resolve", port), b("resolve", port))
                lab._check(resolved["dashboard_sha256"] == baseline["dashboard_sha256"],
                           "Review changed original dashboard")
                host.revoke("B")
                revoked = host.head()
                local = b("revoked", port)
                lab._check(a("retained", port) == resolved and host.head() == revoked,
                           "Denied operation changed shared history")

    return dict(resumed_bytes=cut, pending_before_sync=[p["pending"] for p in pending],
                missed_reply_revision=committed.revision, baseline=baseline, conflict=conflict,
                resolved=resolved, revoked_local=local)


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python -B -m hum_local.sync_http_trial")
    try:
        report = run()
    except Exception as error:
        raise SystemExit(f"Loopback trial stopped ({type(error).__name__}).") from None
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
