"""Rehearse Phase 4 across processes. All clients and grants are synthetic."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import multiprocessing
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

try:
    from .sync_evidence import checkpoint
    from .sync_lab import Client, HOUSEHOLD, PROFILES, Relay, SECOND_PERSON, _check, _encode
    from .sync_peer import REVIEW, TRUNCATED_EXIT, environment, read_line, write_line
except ModuleNotFoundError as exc:
    if __name__ == "__main__" and exc.name in ("cryptography", "bleak"):
        raise SystemExit("Install the package with the recovery-drill extra.") from None
    raise


def windows_command(host, workspace, *, trial=False):
    """Use a known SSH alias and an existing, dedicated Windows PowerShell workspace."""
    for name in (host, workspace):
        if not name or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
            raise ValueError("Expected a simple host alias and workspace basename")
    worker = "hum_local.sync_trial --worker" if trial else "hum_local.sync_peer"
    script = (
        "$ErrorActionPreference='Stop'; "
        f"$w=Join-Path $env:TEMP '{workspace}'; "
        "Set-Location -LiteralPath (Join-Path $w 'src'); "
        r"$py=Join-Path $w 'venv\Scripts\python.exe'; "
        "$env:PYTHONHOME=$null; $env:PYTHONPATH=$null; "
        "$env:TEMP=Join-Path $w 'tmp'; $env:TMP=$env:TEMP; "
        "$env:TMPDIR=$env:TEMP; $env:HUM_SYNC_TMP=$env:TEMP; "
        "if (!(Test-Path -LiteralPath $env:TEMP -PathType Container)) {exit 2}; "
        f"& $py -B -s -u -X utf8 -m {worker}; exit $LASTEXITCODE"
    )
    return ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "ConnectTimeout=12", "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes",
            "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=2", host, script]


@contextmanager
def _transport(command, root, *, trial=False):
    """Validate the peer before the caller sends any disposable secrets."""
    env = os.environ.copy()
    if not command:
        worker = ["hum_local.sync_trial", "--worker"] if trial else ["hum_local.sync_peer"]
        command = [sys.executable, "-B", "-u", "-m", *worker]
        env.update(TMPDIR=str(root), TEMP=str(root), TMP=str(root), HUM_SYNC_TMP=str(root))
    # Keep stdin and stdout private. No key, token or untrusted diagnostic goes
    # into command arguments, public evidence or error messages.
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=env) as proc, ThreadPoolExecutor(1) as io:
        def cut_stream(token):
            # Close stdin during the encrypted token, before the JSON line terminator.
            line = _encode(dict(action="accept", token=token))
            proc.stdin.write(line[:len(line) // 2])
            proc.stdin.close()
            _check(proc.wait(timeout=15) == TRUNCATED_EXIT, "Missing truncated-frame exit")

        def transact(data):
            write_line(proc.stdin, data)
            return read_line(proc.stdout)

        def send(**data):
            return io.submit(transact, data).result(timeout=45)

        timed_out = False
        try:
            info = io.submit(read_line, proc.stdout).result(timeout=45)
            local = environment()
            _check(info.keys() == local.keys() and info["modules"] == local["modules"]
                   and info["fixtures"] == local["fixtures"], "Peer source or inputs differ")
            _check(info["system"] == ("Windows" if command[0] == "ssh" else local["system"])
                   and all(re.fullmatch(r"[0-9][a-zA-Z0-9.+-]{0,30}", info[name])
                           for name in ("python", "sqlite", "cryptography", "bleak")),
                   "Unexpected peer platform")

            def cut(token):
                io.submit(cut_stream, token).result(timeout=45)

            yield send, info, cut
            if not proc.stdin.closed:
                proc.stdin.close()
                _check(proc.wait(timeout=15) == 0, "Peer exit failed")
        except (TimeoutError, subprocess.TimeoutExpired):
            timed_out = True
            raise
        finally:
            if proc.poll() is None and not timed_out:
                # On a refused checkpoint allow the remote worker to leave its
                # temporary directory via EOF. Killing SSH can strand plaintext.
                try:
                    proc.stdin.close()
                    proc.wait(timeout=10)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if proc.poll() is None:
                proc.kill()
                proc.wait()


@contextmanager
def _peer(command, root, run_id, key, *, resume):
    interrupted = False

    def step(action, *, expect="ok", **fields):
        nonlocal interrupted
        if action == "cut":
            _check(not resume, "Only cut the initial reply")
            cut(fields["token"])
            interrupted = True
            return
        result = send(action=action, **fields)
        if expect is None:
            if action == "upload":
                _check(result.keys() == {"token"} and type(result["token"]) is str,
                       "Expected an upload from B")
                return result["token"].encode("ascii")
            return result
        _check(result == {"status": expect}, f"Unexpected peer result for {action}")

    with _transport(command, root) as (send, info, cut):
        ready = send(run=run_id, resume=resume, key=key.decode("ascii"))
        _check(ready == {"status": "ready"}, "Peer failed to open journal")
        yield step, info
        if not interrupted:
            step("finish" if resume else "pause", expect="closed")


def _refused(operation):
    try:
        operation()
    except PermissionError:
        return
    raise ValueError("Expected a refusal")


def _initial_commit(path, keys, token, sender):
    """Run the first exchange in a relay process that exits before the retry."""
    with sender, Relay(path, keys) as relay:
        _refused(lambda: relay.exchange("B", token[:len(token) // 2]))
        _check(relay._read()[1] == 0, "A partial upload committed")
        reply = relay.exchange("B", token)
        _check(relay._read()[1] == 1, "Initial commit missing")
        sender.send_bytes(reply)


def _restart_after_commit(path, keys, token):
    context = multiprocessing.get_context("spawn")
    reader, sender = context.Pipe(duplex=False)
    process = context.Process(target=_initial_commit, args=(path, keys, token, sender))
    with reader, sender:
        process.start()
        sender.close()
        try:
            if not reader.poll(40):
                raise TimeoutError("Initial commit timed out")
            reply = reader.recv_bytes()
            process.join(timeout=10)
            _check(process.exitcode == 0, "Initial relay failed")
            return reply
        finally:
            if process.is_alive():
                process.kill()
                process.join()
            process.close()


def _send_b(peer, relay, *, cut_reply=False):
    token = peer("upload", expect=None)
    reply = relay.exchange("B", token).decode("ascii")
    if cut_reply:
        before = peer("checkpoint", expect=None)
        peer("accept", token=reply[:len(reply) // 2], expect="refused")
        _check(before == peer("checkpoint", expect=None), "Partial reply changed B")
        # Request a fresh exchange after the simulated interruption.
        _send_b(peer, relay)
    else:
        peer("accept", token=reply)


def _compare(a, peer, revision, attribution):
    result = checkpoint(a)
    _check(result == peer("checkpoint", expect=None), "Peers disagree")
    _check(result["revision"] == revision and result["pending"] == 0
           and result["sessions"] == 2 and result["receipts"] == 3
           and result["candidates"] == 0 and result["decisions"] == revision - 2
           and result["scores"] == [8] and result["motor_ms"] == [500, 16000]
           and result["attribution"] == attribution
           and result["conflicts"] == int(attribution == "review"), "Unexpected totals")
    return result


def _copy(relay, path):
    copy = sqlite3.connect(path)
    try:
        relay.db.backup(copy)
    finally:
        copy.close()


def _review(a, peer, path, keys):
    with Relay(path, keys) as relay:
        a.sync(relay, keys["A"])
        before = a.snapshot()
        _check(len(before["sessions"]) == 3 and len(before["candidates"]) == 1,
               "Unexpected initial import")
        handles = {v["installation"]: k for k, v in before["brushes"].items()}
        a.match(handles["B"], handles["A"], REVIEW)
        a.sync(relay, keys["A"])
        _send_b(peer, relay, cut_reply=True)
        matched = _compare(a, peer, 3, "assigned")
        _copy(relay, path.with_name("early.sqlite"))

    # The relay is closed. Both devices make changes based on revision 3.
    view = a.snapshot()
    (session_id, shared), = ((k, s) for k, s in view["sessions"].items() if s["scores"])
    owner = shared["person"]
    _check(view["people"][owner]["local_id"] == SECOND_PERSON
           and shared["scores"][0]["report"]["duration_ms"] == 15500, "Changed provenance")
    left = shared["receipts"][0]
    a.assign(left, owner, REVIEW)
    peer("unassign")
    pending = peer("checkpoint", expect=None)
    _check(pending["pending"] == a.pending == 1 and pending["revision"] == 3
           and pending["attribution"] == "unassigned", "Expected independent edits")

    with Relay(path, keys) as relay:
        _send_b(peer, relay)
        a.sync(relay, keys["A"])
        _send_b(peer, relay)
        conflict = _compare(a, peer, 5, "review")
        edits = [k for k, v in a.snapshot()["decisions"].items() if v["kind"] == "assign"]
        a.assign(left, owner, REVIEW, replaces=edits)
        a.sync(relay, keys["A"])
        _send_b(peer, relay)
        final = _compare(a, peer, 6, "assigned")
        _check(a.snapshot()["sessions"][session_id]["person"] == owner,
            "Resolution lost historical owner")
        _copy(relay, path.with_name("pre-revoke.sqlite"))
    return matched, conflict, final


def _offboard(a, peer, path, keys, final):
    # An older history cannot silently roll an advanced client backwards.
    with Relay(path.with_name("early.sqlite"), keys) as older:
        try:
            a.sync(older, keys["A"])
        except ValueError as error:
            _check(str(error) == "Relay history diverged", "Unexpected failure")
        else:
            raise ValueError("Accepted a rolled-back history")
        _check(checkpoint(a) == final, "Rollback changed local state")

    fetch = peer("upload", expect=None)
    with Relay(path, keys) as relay:
        relay.revoke("B")
        _refused(lambda: relay.exchange("B", fetch))
    peer("unassign")
    pending = peer("checkpoint", expect=None)
    upload = peer("upload", expect=None)
    # The restored SQLite file predates revocation. Withhold all keys until
    # current authorization is known, then supply only the retained grant.
    old = path.with_name("pre-revoke.sqlite")
    with Relay(old, {}) as isolated:
        _refused(lambda: a.sync(isolated, keys["A"]))
        _refused(lambda: isolated.exchange("B", upload))
    for current in (old, path):
        with Relay(current, dict(keys)) as relay:
            _refused(lambda: relay.exchange("B", fetch))
            _refused(lambda: relay.exchange("B", upload))
            a.sync(relay, keys["A"])
            _check(checkpoint(a) == final, "Denied change affected A")

    peer("disable")
    peer("upload", expect="disabled")
    offline = peer("checkpoint", expect=None)
    _check(offline == pending and offline.keys() == final.keys()
           and offline["pending"] == 1 and offline["revision"] == 6
           and offline["decisions"] == 5 and offline["sessions"] == 2 and offline["candidates"] == 0
           and offline["receipts"] == 3 and offline["scores"] == [8] and offline["conflicts"] == 1
           and offline["attribution"] == "review" and offline["motor_ms"] == [500, 16000]
           and all(re.fullmatch("[0-9a-f]{64}", offline[k]) and offline[k] != final[k]
                   for k in ("log_sha256", "view_sha256", "zip_sha256")),
           "Offline export lost pending work")
    return offline


def run(*, command=None, cut_stream=False):
    """A hosts the relay. B exits and reconnects through a new pipe or SSH session."""
    with TemporaryDirectory(prefix="hum-exchange-") as folder:
        root = Path(folder)
        path = root / "relay.sqlite"
        keys = {}
        run_id = str(uuid4())
        with Relay(path, keys) as relay:
            for phone in "AB":
                relay.enroll(phone, household=HOUSEHOLD, profiles=PROFILES,
                             expires=int(time.time()) + 1800)
        with Client(root / "a.sqlite", "A") as a:
            a.capture()
            _refused(lambda: a.request(keys["A"]))
            a.opt_in(True)
            with _peer(command, root, run_id, keys["B"], resume=False) as (peer, info):
                peer("capture")
                peer("upload", expect="disabled")
                peer("enable")
                first = peer("checkpoint", expect=None)
                token = peer("upload", expect=None)
                stale = _restart_after_commit(path, dict(keys), token)
                # Withhold the reply entirely or end the stream during delivery.
                if cut_stream:
                    peer("cut", token=stale.decode("ascii"))
            with _peer(command, root, run_id, keys["B"], resume=True) as (peer, restarted):
                _check(info == restarted, "Peer environment changed on restart")
                peer("accept", token=stale.decode("ascii"), expect="refused")
                _check(first["pending"] == 1 and first == peer("checkpoint", expect=None),
                       "B did not recover the queued operation")
                matched, conflict, final = _review(a, peer, path, keys)
                offline = _offboard(a, peer, path, keys, final)
        return dict(host=environment(), peer=info, interruption="mid-frame" if cut_stream else "withheld",
                    matched=matched, conflict=conflict,
                    resolved=final, revoked_local=offline)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--cut-stream", action="store_true",
                        help="Close the peer input stream halfway through a committed reply")
    parser.add_argument("--windows-ssh", nargs=2, metavar=("HOST_ALIAS", "TEMP_FOLDER"),
                        help="Use an existing trusted SSH alias and isolated PowerShell workspace")
    args = parser.parse_args()
    try:
        command = windows_command(*args.windows_ssh) if args.windows_ssh else None
        report = run(command=command, cut_stream=args.cut_stream)
    except (OSError, EOFError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"Sync drill stopped ({type(error).__name__}). Check dependencies, peer and state.\n")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
