"""Offline family v1. Validate evidence before linking it. No Bluetooth or database."""

from collections import defaultdict
from datetime import datetime
import re
from uuid import UUID
from zlib import crc32

from .legacy_history import ZONES
from .shared_manifest import decode_manifest, encode_manifest, object_ref, verify_objects
from .stored_file import decode_stored_file


# All fields are required, including nullable ones. IDs are global within one family.
_FIELDS = {
    "people": "name",
    "handles": "label",
    "aliases": "source installation local_id kind label observed_at details target review",
    "assignments": "handle person start end review",
    "receipts": "handle_alias person_alias local_id kind at frame",
    "recordings": "handle receipts device_seconds uncertainty_ms",
    "sessions": "recording",
    "observations": "handle_alias person_alias local_id at candidate_session review",
    "measurements": "input receipt frame_sha256 metric zone value unit engine version",
    "corrections": "session person replaces review",
}


def _fields(row, names):
    if not isinstance(row, dict) or row.keys() != set(names.split()):
        raise ValueError(f"Expected exactly these fields: {names}")


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected nonblank text.")
    return value


def _time(value):
    pattern = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])"
    if not re.fullmatch(pattern, _text(value)):
        raise ValueError("Expected an ISO timestamp with offset.")
    return datetime.fromisoformat(value)


def _amount(value):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError("Expected a nonnegative integer or null.")


def _review(row):
    _fields(row, "by at reason")
    _text(row["by"])
    _time(row["at"])
    _text(row["reason"])


def validate_review(review: dict) -> None:
    """Check the same review evidence in a family snapshot or local import log."""
    _review(review)


def _lookup(rows, key):
    if _text(key) not in rows:
        raise ValueError("Missing or wrong type of family reference.")
    return rows[key]


def _ids(values):
    if not isinstance(values, list) or len({_text(v) for v in values}) != len(values):
        raise ValueError("Expected a list of distinct identifiers.")
    return set(values)


def _index(payload):
    _fields(payload, " ".join(_FIELDS))
    seen = set()
    tables = {}
    for table, fields in _FIELDS.items():
        if not isinstance(payload[table], list):
            raise ValueError(f"Expected an array for {table}.")
        rows = tables[table] = {}
        for row in payload[table]:
            _fields(row, "id " + fields)
            key = _text(row["id"])
            parsed = UUID(key)
            if parsed.version != 4 or key != str(parsed) or key in seen:
                raise ValueError("Expected a unique canonical UUIDv4.")
            rows[key] = row
            seen.add(key)
    return tables


def _identities(tables):
    for row in tables["people"].values():
        _text(row["name"])
    for row in tables["handles"].values():
        _text(row["label"])
    seen = set()
    for alias in tables["aliases"].values():
        kind = alias["kind"]
        if kind not in ("person", "handle"):
            raise ValueError("Unknown alias kind.")
        key = (kind, _text(alias["source"]), _text(alias["installation"]), _text(alias["local_id"]))
        if key in seen:
            raise ValueError("Repeated source alias.")
        seen.add(key)
        _text(alias["label"])
        _time(alias["observed_at"])
        details = alias["details"]
        if kind == "handle":
            _fields(details, "manufacturer model hardware firmware serial_sha256")
            for field, value in details.items():
                if value is not None:
                    _text(value)
                    if field == "serial_sha256" and not re.fullmatch("[a-f0-9]{64}", value):
                        raise ValueError("Invalid serial fingerprint.")
        elif details is not None:
            raise ValueError("A person alias cannot carry brush details.")
        if alias["target"] is not None:
            _lookup(tables["people" if kind == "person" else "handles"], alias["target"])
            _review(alias["review"])
        elif alias["review"] is not None:
            raise ValueError("A confirmed alias needs a target.")

    for row in tables["assignments"].values():
        _lookup(tables["handles"], row["handle"])
        _lookup(tables["people"], row["person"])
        _review(row["review"])
        start = _time(row["start"])
        if row["end"] is not None and _time(row["end"]) <= start:
            raise ValueError("Assignment end must follow start.")


def _source_rows(tables, table):
    """A local export ID can recur on another installation, or for another brush."""
    seen = set()
    for row in tables[table].values():
        _time(row["at"])
        alias = _lookup(tables["aliases"], row["handle_alias"])
        if alias["kind"] != "handle":
            raise ValueError("Expected a handle alias.")
        if row["person_alias"] is not None:
            person = _lookup(tables["aliases"], row["person_alias"])
            if person["kind"] != "person" or any(
                person[k] != alias[k] for k in ("source", "installation")
            ):
                raise ValueError("Expected a profile from the same source.")
        key = (alias["id"], _text(row["local_id"]))
        if key in seen:
            raise ValueError(f"Repeated source row in {table}.")
        seen.add(key)
        yield row, alias["target"]


def _recordings(tables, objects):
    receipts = tables["receipts"]
    verify_objects((r["frame"] for r in receipts.values()), objects)
    decoded = {digest: decode_stored_file(raw) for digest, raw in objects.items()}
    if any(frame.header_status != 0 for frame in decoded.values()):
        raise ValueError("Cannot interpret unsuccessful recordings.")

    # Unknown handles have no safe cross-receipt match, even for identical bytes.
    groups = defaultdict(set)
    for receipt, handle in _source_rows(tables, "receipts"):
        if receipt["kind"] not in ("transfer", "export"):
            raise ValueError("Unknown receipt kind.")
        digest = receipt["frame"]["sha256"]
        groups[handle or receipt["id"], digest].add(receipt["id"])

    for row in tables["recordings"].values():
        members = _ids(row["receipts"])
        if not members:
            raise ValueError("A recording needs receipt evidence.")
        first = _lookup(receipts, row["receipts"][0])
        digest = first["frame"]["sha256"]
        if row["handle"] is not None:
            _lookup(tables["handles"], row["handle"])
        if groups.pop((row["handle"] or first["id"], digest), None) != members:
            raise ValueError("Recording must contain exactly one verified handle and frame group.")
        _amount(row["uncertainty_ms"])
        if type(row["device_seconds"]) is not int or row["device_seconds"] != decoded[digest].timestamp_seconds:
            raise ValueError("Device time differs from the original.")
    if groups:
        raise ValueError("Receipt without a recording.")


def _sessions(tables):
    used = set()
    for row in tables["sessions"].values():
        _lookup(tables["recordings"], row["recording"])
        if row["recording"] in used:
            raise ValueError("Recording counted twice.")
        used.add(row["recording"])
    if used != tables["recordings"].keys():
        raise ValueError("Recording missing a session.")
    for row, handle in _source_rows(tables, "observations"):
        if row["candidate_session"] is not None:
            session = _lookup(tables["sessions"], row["candidate_session"])
            if row["review"] is not None:
                _review(row["review"])
                if handle is None or tables["recordings"][session["recording"]]["handle"] != handle:
                    raise ValueError("Confirmed observation needs the same confirmed handle.")
        elif row["review"] is not None:
            raise ValueError("An observation review needs a candidate session.")

    earlier = {}
    for row in tables["corrections"].values():
        _lookup(tables["sessions"], row["session"])
        if row["person"] is not None:
            _lookup(tables["people"], row["person"])
        _review(row["review"])
        for key in _ids(row["replaces"]):
            if _lookup(earlier, key)["session"] != row["session"]:
                raise ValueError("Corrections must supersede edits to the same session.")
        earlier[row["id"]] = row


def _measurements(tables):
    inputs = tables["recordings"] | tables["observations"]
    for row in tables["measurements"].values():
        source = _lookup(inputs, row["input"])
        if row["input"] in tables["recordings"]:
            receipt = _lookup(tables["receipts"], row["receipt"])
            if (receipt["id"] not in source["receipts"]
                    or receipt["frame"]["sha256"] != row["frame_sha256"]):
                raise ValueError("Measurement input differs from verified receipt.")
        elif row["receipt"] is not None or row["frame_sha256"] is not None:
            raise ValueError("A live observation cannot supply a frame.")
        _text(row["engine"])
        _text(row["version"])
        metric = row["metric"]
        if metric not in ("prompt", "motor", "processed", "surface", "estimate", "score"):
            raise ValueError("Unknown measurement.")
        if metric == "surface":
            if row["zone"] not in ZONES:
                raise ValueError("Unknown surface.")
        elif row["zone"] is not None:
            raise ValueError("Only a surface time has a zone.")
        _amount(row["value"])
        if metric == "score":
            if row["unit"] != "percent" or (row["value"] is not None and row["value"] > 100):
                raise ValueError("Invalid percentage.")
        elif row["unit"] not in ("s", "ms", "us"):
            raise ValueError("Expected a duration unit.")


def validate(raw: bytes, objects: dict[str, bytes]) -> dict:
    """Return the unchanged family payload only after checking all evidence."""
    payload = decode_manifest(raw, "family")
    tables = _index(payload)
    _identities(tables)
    _recordings(tables, objects)
    _sessions(tables)
    _measurements(tables)
    return payload


def fingerprint_warnings(payload: dict) -> dict[str, str]:
    """Flag missing and conflicting observations without rewriting reviewed links."""
    by_handle, by_serial = defaultdict(set), defaultdict(set)
    warnings = {}
    for alias in payload["aliases"]:
        if alias["kind"] != "handle":
            continue
        serial = alias["details"]["serial_sha256"]
        if serial is None:
            warnings[alias["id"]] = "missing"
        elif alias["target"] is not None:
            by_handle[alias["target"]].add(serial)
            by_serial[serial].add(alias["target"])
    for alias in payload["aliases"]:
        if alias["kind"] == "handle" and alias["target"] is not None:
            serial = alias["details"]["serial_sha256"]
            if serial and (len(by_handle[alias["target"]]) > 1 or len(by_serial[serial]) > 1):
                warnings[alias["id"]] = "conflict"
    return warnings


def attribution(payload: dict, session_id: str) -> tuple[str, str | None]:
    """Read one session in a validated payload. Never consult a current default."""
    tables = _index(payload)
    session = _lookup(tables["sessions"], session_id)
    edits = [r for r in payload["corrections"] if r["session"] == session_id]
    choices = set()
    if not edits:
        recording = tables["recordings"][session["recording"]]
        sources = [tables["receipts"][key] for key in recording["receipts"]]
        sources.extend(r for r in payload["observations"]
                       if r["candidate_session"] == session_id and r["review"] is not None)
        choices = {tables["aliases"][r["person_alias"]]["target"]
                   for r in sources if r["person_alias"] is not None}
    return resolve_attribution(choices, edits)


def resolve_attribution(choices, edits) -> tuple[str, str | None]:
    """Combine explicit evidence and validated corrections in either history format."""
    if edits:
        replaced = {key for edit in edits for key in edit["replaces"]}
        choices = {edit["person"] for edit in edits if edit["id"] not in replaced}
        if choices == {None}:
            return "unassigned", None
    if not choices:
        return "unknown", None
    if len(choices) != 1 or None in choices:
        return "review", None
    return "assigned", choices.pop()


def example() -> tuple[bytes, dict[str, bytes]]:
    """Synthetic deterministic family. Real writers allocate random UUIDv4 once."""
    def uid(n):
        return f"00000000-0000-4000-8000-{n:012x}"

    def review(reason):
        return dict(by="fixture reviewer", at="2024-07-10T09:00:00Z", reason=reason)

    def frame(angle):
        # Classic v2, one active half-second sample, same device time in both frames.
        data = bytes.fromhex("01021200000000f15365000100f40101") + bytes([angle]) + bytes(7)
        return data + crc32(data).to_bytes(4, "little")

    originals = [frame(0), frame(1)]
    first, second = map(object_ref, originals)
    at = "2023-11-14T14:13:20.125-08:00"

    def alias(n, installation, key, kind, label, target, details=None):
        return dict(id=uid(n), source="fixture", installation=installation, local_id=key,
                    kind=kind, label=label, details=details, observed_at=at, target=uid(target),
                    review=review("Checked profile history" if kind == "person" else "Checked physical label"))

    def receipt(n, brush, key, ref, person=None, kind="transfer"):
        return dict(id=uid(n), handle_alias=uid(brush), person_alias=person,
                    local_id=key, kind=kind, at=f"2024-05-01T12:00:{n}Z", frame=ref)

    def measurement(n, source, metric, value, unit, zone=None, version="1"):
        return dict(id=uid(n), input=uid(source), metric=metric, zone=zone,
                    receipt=uid(22) if source == 30 else None,
                    frame_sha256=first["sha256"] if source == 30 else None,
                    value=value, unit=unit, engine="fixture", version=version)

    brush = dict(model="HE1", manufacturer="Fixture", hardware="3", firmware="2", serial_sha256="a" * 64)
    switch = "2024-03-01T00:00:00Z"
    payload = dict(
        people=[dict(id=uid(1), name="Sam"), dict(id=uid(2), name="Sam")],
        handles=[dict(id=uid(3), label="Shared"), dict(id=uid(4), label="Replacement")],
        aliases=[
            alias(5, "A", "profile1", "person", "Robin", 1),
            alias(6, "B", "profile2", "person", "Sam", 1),
            alias(7, "A", "profile2", "person", "Sam", 2),
            alias(8, "A", "bt1", "handle", "Shared", 3, brush),
            alias(9, "B", "bt2", "handle", "Shared", 3, dict(brush, serial_sha256=None)),
            alias(10, "A", "bt2", "handle", "New", 4, dict(brush, serial_sha256="b" * 64)),
        ],
        assignments=[
            dict(id=uid(11), handle=uid(3), person=uid(1), start=at, end=switch, review=review("Shared")),
            dict(id=uid(12), handle=uid(3), person=uid(2), start=at, end=None, review=review("Shared")),
            dict(id=uid(13), handle=uid(4), person=uid(1), start=switch, end=None, review=review("Replaced")),
        ],
        receipts=[
            receipt(20, 8, "1", first, uid(5)), receipt(21, 8, "2", first),
            receipt(22, 9, "1", first, uid(6)), receipt(23, 9, "2", second, kind="export"),
            receipt(24, 10, "1", first, uid(7), kind="export"),
        ],
        recordings=[
            dict(id=uid(30), handle=uid(3), receipts=[uid(20), uid(21), uid(22)],
                 device_seconds=1700000000, uncertainty_ms=None),
            dict(id=uid(31), handle=uid(3), receipts=[uid(23)], device_seconds=1700000000, uncertainty_ms=200),
            dict(id=uid(32), handle=uid(4), receipts=[uid(24)], device_seconds=1700000000, uncertainty_ms=None),
        ],
        sessions=[dict(id=uid(n + 10), recording=uid(n)) for n in (30, 31, 32)],
        observations=[dict(id=uid(50), handle_alias=uid(8), person_alias=uid(7),
                           local_id="live1", at=at, candidate_session=uid(40), review=None)],
        measurements=[
            measurement(60, 50, "prompt", 2, "s"), measurement(61, 50, "motor", 500, "ms"),
            measurement(62, 30, "processed", 450, "ms"), measurement(63, 30, "estimate", 400, "ms"),
            measurement(64, 30, "surface", 0, "ms", "LoMolLeOcc"),
            measurement(65, 30, "surface", None, "ms", "LoMolRiOcc"),
            measurement(66, 30, "score", 0, "percent"), measurement(67, 30, "score", 1, "percent", version="2"),
        ],
        corrections=[dict(id=uid(70), session=uid(42), person=None, replaces=[],
                          review=review("Attribution withdrawn"))],
    )
    return encode_manifest("family", payload), {object_ref(data)["sha256"]: data for data in originals}


if __name__ == "__main__":
    raw, objects = example()
    family = validate(raw, objects)
    print("Synthetic family. No devices or personal records used.")
    print("Original objects:", len(objects))
    print("Receipts per recording:", [len(r["receipts"]) for r in family["recordings"]])
    print("Session attribution:", [attribution(family, s["id"])[0] for s in family["sessions"]])
    print("Fingerprint warnings:", list(fingerprint_warnings(family).values()))
