"""Synthetic cold restore with three separately retained inputs and unanimous receipts."""

from contextlib import ExitStack
from hashlib import sha256
from tempfile import TemporaryDirectory
from pathlib import Path

from . import sync_coordinator as coordinator, sync_lab as lab
from .sync_conflict import _message
from .sync_peer import write_line


# The expected reason stays in the driver. The replacement receives only the offers.
_CASES = {
    "missing_archive": "missing",
    "missing_permission": "missing",
    "missing_key": "missing",
    "older_archive": "digest",
    "older_permission": "digest",
    "permission_rollback": "disagreement",
    "majority_rollback": "disagreement",
    "older_key": "decryption",
    "wrong_enrollment": "enrollment",
}
_INPUTS = {"archive": ("archive",), "permission": ("policy",), "key": ()}


def _offer(offer, role, fields):
    lab._fields(offer, "role witness data")
    lab._check(offer["role"] == role, "Unexpected custodian")
    lab._fields(offer["witness"], "archive_sha256 policy_sha256")
    return coordinator._unpack(offer["data"], fields)


def _check_offers(offers):
    """Refuse missing or disagreeing inputs before asking for the recovery key."""
    lab._fields(offers, "archive permission key")
    if any(v is None for v in offers.values()):
        return "missing", None
    expected = offers["archive"]["witness"]
    parts = {}
    for role, fields in _INPUTS.items():
        parts.update(_offer(offers[role], role, fields))
        if offers[role]["witness"] != expected:
            return "disagreement", None
    if coordinator._digests(**parts) != expected:
        return "digest", None
    return None, parts


def _check_enrollments(relay, parts):
    rows = relay.db.execute("SELECT phone, key_id FROM policy.grants").fetchall()
    return len(rows) == 2 and dict(rows) == {
        name: sha256(parts[name]).hexdigest() for name in ("A", "B")
    }


def _attempt(root, offers, reader, writer):
    reason, parts = _check_offers(offers)
    if reason:
        return reason
    expected = offers["key"]["witness"]
    write_line(writer, dict(status="ready", witness=expected))
    supplied = _message(reader, "unlock", "release earlier")
    key_offer = supplied["release"]
    parts.update(_offer(key_offer, "key", ("recovery", "A", "B", "probe")))
    lab._check(key_offer["witness"] == expected, "Key receipt changed")
    parts.update(coordinator._unpack(supplied["earlier"], ("earlier",)))
    # A disposable staging directory is the entire lifetime of this test service.
    # No reads or uploads from the surviving client are accepted until all checks pass.
    with TemporaryDirectory(dir=root) as scratch:
        try:
            staged = coordinator._open(parts, expected, Path(scratch) / "relay")
        except PermissionError as exc:
            if str(exc) != "Invalid lab message":
                raise
            return "decryption"
        with staged as relay:
            if not _check_enrollments(relay, parts):
                return "enrollment"
            coordinator._positive_control(parts, root)
            coordinator.resume(relay, parts, reader, writer)
    return None


def receive(first, root, reader, writer):
    """Rebuild using only freshly supplied custodian offers, never a prior attempt."""
    lab._check(first == {"action": "rebuild"}, "Invalid replacement request")
    write_line(writer, dict(status="isolated"))
    for _ in range(len(_CASES) + 1):
        request = _message(reader, "check", "offers")
        reason = _attempt(root, request["offers"], reader, writer)
        if reason is None:
            return
        lab._check(not any(root.iterdir()), "Rejected restore left a store behind")
        write_line(writer, dict(status="refused", reason=reason))
    raise ValueError("No usable recovery inputs")


def _prepare(stores, survivor, gui):
    """Deposit only each role's inputs and wait for independent readbacks before loss."""
    from .sync_trial import channel

    with channel() as old:
        setup = old(action="generate", gui=gui)
        upload = survivor(action="survivor", key=setup["key"], gui=gui)
        initial = survivor(action="seed", **old(action="start", **upload))
        coordinator._same(setup["proof"], initial)
        saved = old(action="save")
        changed = old(action="revoke")
        history = saved["history"]
        prior = coordinator._digests(**coordinator._unpack(
            dict(archive=history["archive"], policy=history["earlier"]), ("archive", "policy")))
        payloads = {
            "archive": dict(archive=history["archive"], older_archive=history["older_archive"]),
            "permission": dict(policy=changed["current"]["policy"], earlier=history["earlier"]),
            "key": dict(changed["escrow"], B=changed["current"]["B"]),
        }
        for role, store in stores.items():
            deposit = dict(action="deposit", role=role, payload=payloads[role],
                           witness=changed["expected"], prior=prior)
            ack = store(**deposit)
            coordinator._same(ack, dict(stored=role, digest=sha256(lab._encode(deposit)).hexdigest()))
    return setup["proof"], saved["proof"]


def _collect(stores, fresh, case):
    offers = {}
    for role, store in stores.items():
        if case == f"missing_{role}":
            offers[role] = None
            continue
        slot = "current"
        if case == f"older_{role}" and role != "key":
            slot = "older"
        if ((case == "permission_rollback" and role == "permission")
                or (case == "majority_rollback" and role in ("archive", "permission"))):
            slot = "rollback"
        offers[role] = store(action="offer", slot=slot)

    result = fresh(action="check", offers=offers)
    if case in _CASES and _CASES[case] not in ("decryption", "enrollment"):
        return result, None
    # The trusted driver and the replacement must independently agree on the
    # bytes offered. The test custodian cannot authenticate the driver.
    reason, parts = _check_offers(offers)
    lab._check(reason is None, "Custody checks disagree")
    expected = coordinator._digests(**parts)
    coordinator._same(result, dict(status="ready", witness=expected))
    slot = {"older_key": "older", "wrong_enrollment": "wrong_enrollment"}.get(case, "current")
    release = stores["key"](action="release", expected=expected, slot=slot)
    control = stores["permission"](action="offer", slot="older")
    earlier = dict(earlier=control["data"]["policy"])
    return fresh(action="unlock", release=release, earlier=earlier), expected["archive_sha256"]


def trial(connect, *, gui=False):
    """Keep recovery keys on the original host, separate from both peer stores."""
    from .sync_trial import channel

    with ExitStack() as stack:
        survivor = stack.enter_context(connect())
        stores = dict(archive=stack.enter_context(connect()),
                      permission=stack.enter_context(connect()),
                      key=stack.enter_context(channel()))
        baseline, saved = _prepare(stores, survivor, gui)
        with connect() as fresh:
            coordinator._same(fresh(action="rebuild"), dict(status="isolated"))
            refused = {}
            for case, expected in _CASES.items():
                result, _ = _collect(stores, fresh, case)
                coordinator._same(result, dict(status="refused", reason=expected))
                refused[case] = result["reason"]
            restored, digest = _collect(stores, fresh, "current")
            coordinator._same(saved, restored)
            conflict, resolved = coordinator.compare_retries(fresh, survivor, baseline)
        for role, store in stores.items():
            coordinator._same(store(action="retire"), dict(retired=role))

    return dict(gui=gui, old_coordinator_removed=True, revoked_denied=True,
                refused=refused, missed_reply_revision=6, archive_sha256=digest,
                baseline=baseline, saved=saved, restored=restored, conflict=conflict, resolved=resolved)
