"""Lose a whole synthetic coordinator. Only the surviving peer retains recovery inputs."""

from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet

from . import sync_generation as generation, sync_lab as lab
from .consolidation_bundle import new_output
from .sync_conflict import _disabled, _edit, _message, _proof
from .sync_peer import write_line
from .sync_permissions import ScopedRelay, populate, query
from .sync_recovery import _expect_denial

# Fixed names for the private test stores. Never take paths from a peer.
_HISTORY = ("archive", "earlier")
_ESCROW = ("recovery", "A", "probe")
_CURRENT = ("policy", "B")


def _pack(**parts):
    return {name: b64encode(raw).decode("ascii") for name, raw in parts.items()}


def _unpack(message, fields):
    lab._fields(message, " ".join(fields))
    return {name: b64decode(value, validate=True) for name, value in message.items()}


def _digests(archive, policy):
    return dict(archive_sha256=sha256(archive).hexdigest(), policy_sha256=sha256(policy).hexdigest())


def _revoked(relay, parts):
    """Even in possession of the historical key, A must be unable to read or upload."""
    lab._check(relay.db.execute("SELECT revoked FROM policy.grants WHERE phone='A'").fetchall()
               == [(1,)], "Wrong access decision")
    _expect_denial(relay.exchange, "A", parts["probe"])
    _expect_denial(query, relay.query, "A", parts["A"], "totals")
    lab._check(relay._access("B")[1] == lab.PROFILES, "Missing surviving client")


def _relay_proof(relay, revision):
    """Project accepted events in an isolated, disabled journal with no enrollment."""
    events, cursor, _ = relay._read()
    lab._check(cursor == revision == len(events), "Unexpected relay revision")
    with TemporaryDirectory() as scratch, lab.Client(Path(scratch) / "check", "B") as view:
        with view._write():
            view._commit(events, cursor)
        return _proof(view, revision, moved=True)


def _original(first, root, reader, writer):
    lab._fields(first, "action gui")
    lab._check(type(first["gui"]) is bool, "Expected GUI flag")
    keys = {}
    with (ScopedRelay(root / "history", keys, root / "policy", create=True) as relay,
          lab.Client(root / "a", "A") as a, lab.Client(root / "seed", "B") as seed):
        ids = populate(relay, a, seed)
        write_line(writer, dict(key=keys["B"].decode(), proof=_proof(a, 4)))
        request = _message(reader, "start", "token")
        reply = relay.exchange("B", request["token"].encode("ascii"))
        write_line(writer, dict(token=reply.decode()))
        _message(reader, "save")
        history, escrow = {}, {}
        if first["action"] == "generate":
            older_key = Fernet.generate_key()
            older = generation.seal(relay, older_key)
            lab._check(lab._decrypt(older_key, "generation", "relay", older)["events"] == relay._read()[0],
                       "Invalid earlier generation")
            history["older_archive"], escrow["older_key"] = older, older_key
        a.opt_in(False)
        other = a.snapshot()["sessions"][ids[500]]["person"]
        _edit(a, other, "Move to the other person", first["gui"])
        _disabled(a, keys["A"])
        a.opt_in(True)
        a.sync(relay, keys["A"])
        recovery = Fernet.generate_key()
        sealed = generation.seal(relay, recovery)
        earlier = generation.policy_snapshot(relay)
        write_line(writer, dict(history=_pack(archive=sealed, earlier=earlier, **history),
                                proof=_proof(a, 5, moved=True)))
        _message(reader, "revoke")
        old = keys["A"]
        probe = a.request(old)
        a.accept(old, relay.exchange("A", probe))  # A genuinely valid pre-revocation request.
        relay.revoke("A")
        _expect_denial(relay.exchange, "A", probe)
        policy = generation.policy_snapshot(relay)
        lab._check(earlier != policy and relay._read()[1] == 5, "Expected a policy-only change")
        write_line(writer, dict(current=_pack(policy=policy, B=keys["B"]),
                                escrow=_pack(recovery=recovery, A=old, probe=probe, **escrow),
                                expected=_digests(sealed, policy)))


def _open(parts, expected, path, *, earlier=False):
    policy = parts["earlier" if earlier else "policy"]
    # Keep both synthetic enrollment keys in this control. A must be denied by policy.
    return generation.restore(parts["archive"], parts["recovery"], policy, expected, path,
                              {name: parts[name] for name in ("A", "B")})


def _retain(root, reader, writer, enrollment):
    """Keep the current decision apart from the pre-revocation generation."""
    history = _message(reader, "retain", "history")
    for name, raw in _unpack(history["history"], _HISTORY).items():
        with new_output(root / name) as out:
            out.write(raw)
    sealed = (root / "archive").read_bytes()
    write_line(writer, dict(archive_sha256=sha256(sealed).hexdigest()))
    current = _message(reader, "pin", "current escrow expected")
    for group, names in (("current", _CURRENT), ("escrow", _ESCROW)):
        for name, raw in _unpack(current[group], names).items():
            with new_output(root / name) as out:
                out.write(raw)
    parts = _read_parts(root)
    lab._check(parts["B"] == enrollment, "Enrollment changed")
    expected = _digests(sealed, parts["policy"])
    lab._check(expected == current["expected"], "Current authority differs")
    # Check the actual retained bytes on the peer before the original process exits.
    with (TemporaryDirectory(dir=root) as scratch,
          _open(parts, expected, Path(scratch) / "verification") as relay):
        _revoked(relay, parts)
        proof = _relay_proof(relay, 5)
    with new_output(root / "witness") as out:
        out.write(lab._encode(expected))
    write_line(writer, proof)


def _read_parts(root):
    return {name: (root / name).read_bytes() for name in _HISTORY + _CURRENT + _ESCROW}


def _custody(first, root, reader, writer):
    lab._fields(first, "action gui key")
    gui, key = first["gui"], first["key"].encode("ascii")
    lab._check(type(gui) is bool, "Expected GUI flag")
    path = root / "survivor.sqlite"
    with lab.Client(path, "B") as b:
        b.opt_in(True)
        write_line(writer, dict(token=b.request(key).decode()))
        seed = _message(reader, "seed", "token")
        b.accept(key, seed["token"].encode("ascii"))
        baseline = _proof(b, 4)
        b.opt_in(False)
        _edit(b, None, "Clear the assignment on B", gui)
        _disabled(b, key)
        pending = _proof(b, 4, pending=True)
        write_line(writer, baseline)
    if first["action"] == "custody":
        _retain(root, reader, writer, key)
        _message(reader, "recover")
        write_line(writer, _pack(**_read_parts(root)))
        _message(reader, "witness")
        write_line(writer, json.loads((root / "witness").read_bytes()))
    _message(reader, "send")
    with lab.Client(path, "B") as b:
        _disabled(b, key)
        lab._check(_proof(b, 4, pending=True) == pending, "Offline edit changed across recovery")
        b.opt_in(True)
        write_line(writer, dict(token=b.request(key).decode()))
        _message(reader, "retry")  # Coordinator committed but B never received the reply.
    with lab.Client(path, "B") as b:
        lab._check(_proof(b, 4, pending=True) == pending, "Unconfirmed edit changed")
        write_line(writer, dict(token=b.request(key).decode()))
        reply = _message(reader, "accept", "token")
        b.accept(key, reply["token"].encode("ascii"))
        write_line(writer, _proof(b, 6))
        _message(reader, "resolve")
        view = b.snapshot()
        owner, = [k for k, p in view["people"].items() if p["local_id"] == lab.SECOND_PERSON]
        edits = [event["id"] for event in b._read()[0][4:]]
        _edit(b, owner, "Reviewed both decisions after recovery", gui, edits)
        write_line(writer, dict(token=b.request(key).decode()))
        reply = _message(reader, "accept", "token")
        b.accept(key, reply["token"].encode("ascii"))
        write_line(writer, _proof(b, 7))


def _positive_control(parts, root):
    """Isolated lab copy. The same probe and key must actually work before revocation."""
    previous = _digests(parts["archive"], parts["earlier"])
    with (TemporaryDirectory(dir=root) as scratch,
          _open(parts, previous, Path(scratch) / "control", earlier=True) as control):
        before = control._read()
        control.exchange("A", parts["probe"])
        totals = query(control.query, "A", parts["A"], "totals")
        lab._check(before == control._read() and totals == dict(sessions=2, scored=1),
                   "Invalid historical permission control")


def _replacement(first, root, reader, writer):
    lab._fields(first, "action expected parts")
    parts = _unpack(first["parts"], _HISTORY + _CURRENT + _ESCROW)
    expected = first["expected"]
    lab._check(expected == _digests(parts["archive"], parts["policy"]), "Recovery inputs differ")
    # The old grant file matches the *same* history. Demand the later decision first.
    lab._check(parts["policy"] != parts["earlier"], "Missing policy change")
    try:
        with _open(parts, expected, root / "stale", earlier=True):
            raise RuntimeError("Earlier permissions admitted")
    except ValueError as exc:
        if str(exc) != "Missing or outdated coordinator generation":
            raise
    lab._check(not (root / "stale").exists(), "Stale restore created a relay")
    with _open(parts, expected, root / "active") as relay:
        _positive_control(parts, root)
        resume(relay, parts, reader, writer)


def resume(relay, parts, reader, writer):
    """Authorize and exercise a fully staged coordinator before handing off the result."""
    _revoked(relay, parts)
    write_line(writer, _relay_proof(relay, 5))
    committed = None
    for action, revision in (("send", 6), ("retry", 6), ("resolve", 7)):
        request = _message(reader, action, "token")
        reply = relay.exchange("B", request["token"].encode("ascii"))
        events, cursor, _ = relay._read()
        lab._check(cursor == revision, "Wrong number of commits")
        if action == "send":
            lab._check([(e["phone"], e["base"]) for e in events[4:]] == [("A", 4), ("B", 4)],
                       "Expected conflicting offline edits")
            committed = events
            before_retry = _relay_proof(relay, 6)
            write_line(writer, dict(status="committed"))  # Withhold the reply.
            continue
        if action == "retry":
            lab._check(events == committed and _relay_proof(relay, 6) == before_retry,
                       "Retry changed the history")
        else:
            lab._check(events[:6] == committed and events[-1]["base"] == 6
                       and set(events[-1]["body"]["replaces"]) == {e["id"] for e in committed[4:]},
                       "Incomplete conflict resolution")
        _revoked(relay, parts)
        write_line(writer, dict(token=reply.decode(), proof=_relay_proof(relay, revision)))


def receive(first, root, reader, writer):
    roles = {"original": _original, "generate": _original, "replacement": _replacement,
             "custody": _custody, "survivor": _custody}
    roles[first["action"]](first, root, reader, writer)


def _same(left, right):
    lab._check(lab._encode(left) == lab._encode(right), "Recovery evidence differs")


def _before_loss(peer, gui):
    """The original worker must exit and its entire directory must disappear here."""
    from .sync_trial import channel

    with channel() as old:
        setup = old(action="original", gui=gui)
        upload = peer(action="custody", key=setup["key"], gui=gui)
        initial = peer(action="seed", **old(action="start", **upload))
        _same(setup["proof"], initial)
        saved = old(action="save")
        received = peer(action="retain", history=saved["history"])
        digest = sha256(_unpack(saved["history"], _HISTORY)["archive"]).hexdigest()
        _same(received, dict(archive_sha256=digest))
        changed = old(action="revoke")
        _same(saved["proof"], peer(action="pin", **changed))
    # Only comparison evidence returns to the harness. The replacement obtains
    # its keys, generation and trusted decision exclusively from the peer.
    return setup["proof"], saved["proof"]


def trial(connect, *, gui=False):
    from .sync_trial import channel

    with connect() as peer:
        baseline, saved = _before_loss(peer, gui)
        with channel() as fresh:
            recovered = peer(action="recover")
            expected = peer(action="witness")
            restored = fresh(action="replacement", expected=expected, parts=recovered)
            del recovered
            _same(saved, restored)
            conflict, resolved = compare_retries(fresh, peer, baseline)
    return dict(gui=gui, old_coordinator_removed=True, stale_policy_denied=True, revoked_denied=True,
                missed_reply_revision=6, archive_sha256=expected["archive_sha256"], baseline=baseline,
                saved=saved, restored=restored, conflict=conflict, resolved=resolved)


def compare_retries(fresh, peer, baseline):
    _same(fresh(action="send", **peer(action="send")), dict(status="committed"))

    def compare(action):
        response = fresh(action=action, **peer(action=action))
        observed = peer(action="accept", token=response["token"])
        _same(observed, response["proof"])
        return response["proof"]

    conflict = compare("retry")
    resolved = compare("resolve")
    _same(baseline["dashboard_sha256"], resolved["dashboard_sha256"])
    return conflict, resolved
