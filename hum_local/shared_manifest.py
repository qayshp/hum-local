"""Versioned JSON and exact object inventories for the offline prototypes."""

import hashlib
import json
import math
import re
from collections.abc import Iterable


FORMAT = "hum-local-collection"
VERSION = 1
KINDS = ("family", "research", "consolidated")


def _fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _check_value(value):
    # JSON otherwise silently converts tuples and non-string dictionary keys.
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("Expected a JSON string key")
            key.encode("utf-8")
            _check_value(item)
    elif type(value) is list:
        for item in value:
            _check_value(item)
    elif type(value) is str:
        value.encode("utf-8")
    elif type(value) is float:
        if not math.isfinite(value):
            raise ValueError("Expected a finite number")
    elif value is not None and type(value) not in (bool, int):
        raise ValueError("Unsupported JSON value")


def _check_payload(kind, payload):
    if kind not in KINDS or type(payload) is not dict:
        raise ValueError("Expected a known collection and a JSON object")
    _check_value(payload)


def encode_manifest(kind: str, payload: dict) -> bytes:
    """Stable UTF-8 for this writer. Keep the original bytes when backing up."""
    _check_payload(kind, payload)
    document = dict(format=FORMAT, version=VERSION, kind=kind, payload=payload)
    return json.dumps(document, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def decode_manifest(raw: bytes, kind: str) -> dict:
    """Require the caller's intended collection independently of the input."""
    if type(raw) is not bytes:
        raise ValueError("Expected UTF-8 bytes")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_fields)
        if (type(doc) is not dict or set(doc) != {"format", "version", "kind", "payload"}
                or doc["format"] != FORMAT or doc["kind"] != kind
                or type(doc["version"]) is not int or doc["version"] != VERSION):
            raise ValueError("Unexpected collection format, kind or version")
        _check_payload(kind, doc["payload"])
    except RecursionError as exc:
        raise ValueError("Collection nesting too deep") from exc
    return doc["payload"]


def object_ref(data: bytes) -> dict:
    if type(data) is not bytes:
        raise ValueError("Expected immutable bytes")
    return {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def validate_ref(ref: dict) -> None:
    if (type(ref) is not dict or set(ref) != {"sha256", "size"}
            or type(ref["size"]) is not int or ref["size"] < 0
            or type(ref["sha256"]) is not str
            or not re.fullmatch("[0-9a-f]{64}", ref["sha256"])):
        raise ValueError("Invalid SHA-256 or byte length")


def verify_objects(refs: Iterable[dict], objects: dict[str, bytes]) -> None:
    """Require every referenced local object and reject accidental extra files."""
    if type(objects) is not dict:
        raise ValueError("Expected a dictionary of original bytes")
    sizes = {}
    for ref in refs:
        validate_ref(ref)
        digest, size = ref["sha256"], ref["size"]
        if sizes.setdefault(digest, size) != size:
            raise ValueError("Conflicting lengths for the same object")
    if sizes.keys() != objects.keys():
        raise ValueError("Object inventory is incomplete or contains extra files")
    for digest, data in objects.items():
        if object_ref(data) != {"sha256": digest, "size": sizes[digest]}:
            raise ValueError("Object digest or size mismatch")
