"""Two full-access synthetic reviewers edit the same recording while sharing is off."""

from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from . import dashboard, sync_lab as lab
from .consolidation import HistoryStore
from .sync_evidence import checkpoint, dashboard_digest
from .sync_peer import REVIEW, read_line, write_line
from .sync_permissions import ScopedRelay, populate, read


def _edit(client, person, reason, gui, replaces=()):
    review = dict(REVIEW, reason=reason)
    if gui:
        from .sync_coach import exercise_review
        key = exercise_review(client, person, review)
    else:
        view = client.snapshot()
        sid, = [k for k, row in view["sessions"].items() if row["scores"]]
        rid, = [k for k in view["sessions"][sid]["receipts"] if view["receipts"][k]["session"] == sid]
        key = client.review_assignment(rid, person, review=review, replaces=replaces,
                                       expected_revision=HistoryStore.revision(view))
    saved = client.snapshot()["decisions"][key]
    lab._check(saved["person"] == person and set(saved["replaces"]) == set(replaces)
               and saved["review"]["reason"] == reason and saved["review"]["by"] == review["by"],
               "Unexpected reviewed assignment")
    return key


def _disabled(client, key):
    try:
        client.request(key)
    except PermissionError:
        return
    raise ValueError("Offline client allowed an upload")


def _proof(client, revision, *, pending=False, moved=False):
    """Check both the household and each historical person's dashboard counts."""
    proof = checkpoint(client)
    view = client.snapshot()
    data = dashboard.sessions(view)
    ids = {p["local_id"]: k for k, p in view["people"].items()}
    counts = [len(data.select(person=ids[p])) for p in (lab.PERSON, lab.SECOND_PERSON)]
    if (pending and client.phone == "A") or (revision == 5 and moved):
        expected, totals = ids[lab.PERSON], [2, 0]
    elif pending or revision == 5:
        expected, totals = "unassigned", [1, 0]
    elif revision == 6:
        expected, totals = "review", [1, 0]
    else:
        expected, totals = ids[lab.SECOND_PERSON], [1, 1]
    scored, = [r for r in data.records if r.times]
    lab._check(proof["revision"] == revision and proof["pending"] == int(pending)
               and proof["receipts"] == 3 and not proof["candidates"]
               and proof["motor_ms"] == [500, 16000] and proof["decisions"] == revision + int(pending) - 2
               and proof["conflicts"] == int(revision == 6) and counts == totals
               and scored.person == expected and scored.duration_ms == 16000 and scored.coverage == 8
               and sorted(scored.times.values()) == [0] * 14 + [2500, 3500],
               "Unexpected review checkpoint")
    return dict(proof, profile_counts=counts, dashboard_sha256=dashboard_digest(data))


def _message(reader, action, extra=""):
    request = read_line(reader)
    lab._fields(request, "action " + extra)
    lab._check(request["action"] == action, "Unexpected conflict step")
    return request


def receive(first, root, reader, writer):
    """B gets its disposable enrollment. In the loss trial it also holds a sealed A backup."""
    lab._fields(first, "action key gui")
    lab._check(first["action"] in ("conflict", "loss") and type(first["gui"]) is bool,
               "Expected conflict trial")
    key = first["key"].encode("ascii")
    path = root / "review.sqlite"

    def upload(b):
        write_line(writer, dict(token=b.request(key).decode("ascii")))

    def accept(b, revision):
        reply = _message(reader, "accept", "token")
        b.accept(key, reply["token"].encode("ascii"))
        write_line(writer, _proof(b, revision))

    with lab.Client(path, "B") as b:
        _disabled(b, key)
        b.opt_in(True)
        upload(b)
        accept(b, 4)
        _message(reader, "offline")
        b.opt_in(False)
        _edit(b, None, "Clear the disputed recording", first["gui"])
        _disabled(b, key)
        before = checkpoint(b)
        lab._check(before["revision"] == 4 and before["pending"] == 1
                   and before["attribution"] == "unassigned", "Missing local correction")
    with lab.Client(path, "B") as b:
        _disabled(b, key)
        lab._check(checkpoint(b) == before, "Reopening changed the pending review")
        if first["action"] == "loss":
            from .sync_loss import hold_backup
            write_line(writer, _proof(b, 4, pending=True))
            hold_backup(b, root, reader, writer, upload, accept)
            return
        write_line(writer, dict(log_sha256=before["log_sha256"]))
        _message(reader, "enable")
        b.opt_in(True)
        upload(b)
        _message(reader, "retry")  # The relay committed this request. No reply was delivered.
    with lab.Client(path, "B") as b:
        lab._check(checkpoint(b) == before, "Missing pending edit after lost reply")
        upload(b)
        accept(b, 6)
        _message(reader, "pull")
        upload(b)
        accept(b, 7)


def trial(connect, *, gui=False, service=None):
    """A hosts the relay. B starts empty and pulls the fixture before editing."""
    with TemporaryDirectory(prefix="hum-review-") as folder, connect() as send:
        root = Path(folder)
        keys = {} if service is None else service.keys
        host = (ScopedRelay(root / "relay", keys, root / "policy", create=True)
                if service is None else nullcontext(service))
        with (host as relay,
              lab.Client(root / "a", "A") as a):
            with lab.Client(root / "seed", "B") as seed:
                ids = populate(relay, a, seed)
            initial = a.snapshot()
            first = initial["sessions"][ids[500]]["person"]
            second = initial["sessions"][ids[16000]]["person"]

            def forward(action, **params):
                result = send(action=action, **params)
                lab._fields(result, "token")
                return relay.exchange("B", result["token"].encode("ascii"))

            def compare(reply, revision):
                observed = send(action="accept", token=reply.decode("ascii"))
                expected = _proof(a, revision)
                lab._check(lab._encode(observed) == lab._encode(expected), "Peer review evidence differs")
                for profile, count in zip((lab.PERSON, lab.SECOND_PERSON), expected["profile_counts"]):
                    totals = read(a, relay, keys["A"], "totals", profile=profile)
                    lab._check(totals == dict(sessions=count, scored=count if profile == lab.SECOND_PERSON else 0),
                               "Relay disagrees with dashboard")
                return expected

            baseline = compare(forward("conflict", key=keys["B"].decode("ascii"), gui=gui), 4)
            a.opt_in(False)
            reassigned = _edit(a, first, "Move to the other person", gui)
            _disabled(a, keys["A"])
            peer_edit = send(action="offline")
            lab._check(a.pending == 1 and relay._read()[1] == 4, "Offline corrections escaped")
            forward("enable")  # Drop B's first acknowledgement.
            committed, cursor, _ = relay._read()
            lab._check(cursor == 5 and peer_edit == dict(log_sha256=lab._prefix(committed)),
                       "First upload differs from B's pending journal")
            cleared = committed[-1]["id"]
            a.opt_in(True)
            a.sync(relay, keys["A"])
            conflict = compare(forward("retry"), 6)
            edits = a._read()[0][4:]
            lab._check([(e["phone"], e["id"], e["base"]) for e in edits]
                       == [("B", cleared, 4), ("A", reassigned, 4)], "Expected concurrent corrections")

            resolution = _edit(a, second, "Restore the historical owner", gui, [cleared, reassigned])
            a.sync(relay, keys["A"])
            resolved = compare(forward("pull"), 7)
            final = a.snapshot()
            lab._check(final["sessions"] == initial["sessions"] and final["receipts"] == initial["receipts"]
                       and {resolution, reassigned, cleared} <= final["decisions"].keys(),
                       "Review did not preserve the original evidence and decisions")
    return dict(gui=gui, baseline=baseline, conflict=conflict, resolved=resolved,
                pending_before_sync=[1, 1], missed_reply_revision=5)
