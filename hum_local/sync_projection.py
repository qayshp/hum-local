"""Read-only projections of the synthetic relay log under a current grant."""

from base64 import b64encode
import json

from . import scoped_dashboard
from .consolidation_bundle import bundle_bytes
from .surfaces import surface_times
from .sync_lab import PROFILES, _replay


def _require(condition):
    if not condition:
        raise PermissionError("Unavailable")


def _visible(view, profiles, profile):
    if profiles == PROFILES and profile is None:
        return view["sessions"]
    # Grants name installation A's local IDs. The two names are identical,
    # and the brush default differs from the historical recording owner.
    allowed = {key for key, person in view["people"].items()
               if person["installation"] == "A" and person["local_id"] in profiles
               and (profile is None or person["local_id"] == profile)}
    return {key: row for key, row in view["sessions"].items()
            if row["attribution"] == "assigned" and row["person"] in allowed
            and row["sha256"] not in view["candidates"]}


def _summary(key, row):
    return dict(id=key, motor_ms=row["motor_ms"])


def select(events, profiles, *, resource, profile=None, session=None, revision=None):
    """Project only the latest attribution. Only full exports can read old revisions."""
    _require(type(profiles) is frozenset and profiles and profiles <= PROFILES)
    _require(profile is None or (type(profile) is str and profile in profiles))
    _require(type(resource) is str)
    if resource == "export":
        _require(profiles == PROFILES and profile is None and session is None)
        _require(revision is None or (type(revision) is int and 0 <= revision <= len(events)))
        state, objects, _ = _replay(events[:revision])
        return dict(zip_base64=b64encode(bundle_bytes(state, objects)).decode("ascii"))

    _require(revision is None)
    if resource in ("sessions", "totals", "dashboard"):
        _require(session is None)
    else:
        _require(resource in ("session", "surfaces", "frame") and type(session) is str)
    _, objects, view = _replay(events)
    rows = _visible(view, profiles, profile)
    if resource == "dashboard":
        return scoped_dashboard.encode(rows, view["candidates"])
    if resource == "sessions":
        return dict(sessions=[_summary(key, row) for key, row in sorted(rows.items())])
    if resource == "totals":
        return dict(sessions=len(rows), scored=sum(bool(row["scores"]) for row in rows.values()))

    _require(session in rows)
    row = rows[session]
    if resource == "session":
        return _summary(session, row)
    if resource == "surfaces":
        _require(len(row["scores"]) == 1)
        report = row["scores"][0]["report"]
        return dict(coverage_percent=report["coverage_percent"],
                    estimated_ms={s.zone: s.effective_ms for s in surface_times(report)})

    # Replay verified the frame digest and canonical encoding. Extract only
    # this frame from a member receipt's export, never the enclosing file.
    receipt = view["receipts"][row["receipts"][0]]
    source = view["sources"][next(iter(receipt["evidence"]))]
    document = json.loads(objects[source["object"]["sha256"]])
    for recording in document["recordings"]:
        if recording["sha256"].lower() == row["sha256"]:
            return dict(frame_base64=recording["frame_base64"])
    raise PermissionError("Unavailable")
