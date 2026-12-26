"""One short-lived custodian per process for the synthetic recovery trial."""

from hashlib import sha256
import json
import re

from . import sync_lab as lab
from .consolidation_bundle import new_output
from .sync_coordinator import _pack, _unpack
from .sync_peer import read_line, write_line


_PARTS = {
    "archive": ("archive", "older_archive"),
    "permission": ("policy", "earlier"),
    "key": ("recovery", "older_key", "A", "B", "probe"),
}


def _deposit(first, root):
    lab._fields(first, "action role payload witness prior")
    role, payload = first["role"], first["payload"]
    lab._check(first["action"] == "deposit" and type(role) is str and role in _PARTS,
               "Expected one custody role")
    current, prior = first["witness"], first["prior"]
    for record in (current, prior):
        lab._fields(record, "archive_sha256 policy_sha256")
        lab._check(all(type(value) is str and re.fullmatch("[0-9a-f]{64}", value)
                       for value in record.values()), "Invalid custody digest")
    lab._check(current["archive_sha256"] == prior["archive_sha256"] and current != prior,
               "Expected a permission-only change")
    lab._check(type(payload) is dict and all(type(value) is str and value for value in payload.values()),
               "Expected nonempty custody inputs")
    parts = _unpack(payload, _PARTS[role])
    lab._check(_pack(**parts) == payload, "Noncanonical custody inputs")
    if role == "archive":
        lab._check(sha256(parts["archive"]).hexdigest() == current["archive_sha256"],
                   "Archive differs from witness")
    elif role == "permission":
        lab._check(sha256(parts["policy"]).hexdigest() == current["policy_sha256"]
                   and sha256(parts["earlier"]).hexdigest() == prior["policy_sha256"],
                   "Permissions differ from witness")

    lab._check(not any(root.iterdir()), "Expected empty custody storage")
    parts.update(witness=lab._encode(current), prior=lab._encode(prior))
    for name, raw in parts.items():
        with new_output(root / name) as out:
            out.write(raw)
    checks = {name: sha256(raw).digest() for name, raw in parts.items()}

    # Keep only checksums in this reader. Neither an offer nor a release can
    # fall back to the original message if a retained file disappears or changes.
    def read(name):
        raw = (root / name).read_bytes()
        lab._check(sha256(raw).digest() == checks[name], "Custody file changed")
        return raw

    saved = dict(action="deposit", role=role, witness=json.loads(read("witness")),
                 prior=json.loads(read("prior")),
                 payload=_pack(**{name: read(name) for name in _PARTS[role]}))
    return role, read, sha256(lab._encode(saved)).hexdigest()


def receive(first, root, reader, writer):
    role, read, digest = _deposit(first, root)
    write_line(writer, dict(stored=role, digest=digest))
    while True:
        request = read_line(reader)
        if request == {"action": "retire"}:
            write_line(writer, dict(retired=role))
            return
        if request.get("action") == "offer":
            lab._fields(request, "action slot")
            slot = request["slot"]
            lab._check(slot in ("current", "older", "rollback"), "Unknown offer")
            witness = json.loads(read("prior" if slot == "rollback" else "witness"))
            data = {}
            if role == "archive":
                data = _pack(archive=read("older_archive" if slot == "older" else "archive"))
            elif role == "permission":
                data = _pack(policy=read("policy" if slot == "current" else "earlier"))
        elif role == "key" and request.get("action") == "release":
            lab._fields(request, "action expected slot")
            slot = request["slot"]
            lab._check(slot in ("current", "older", "wrong_enrollment"), "Unknown release")
            witness = json.loads(read("witness"))
            if request["expected"] != witness:
                raise PermissionError("Release requires the current custody witness")
            data = _pack(recovery=read("older_key" if slot == "older" else "recovery"),
                         A=read("A"), B=read("A" if slot == "wrong_enrollment" else "B"),
                         probe=read("probe"))
        else:
            raise ValueError("Unexpected custody request")
        write_line(writer, dict(role=role, witness=witness, data=data))
