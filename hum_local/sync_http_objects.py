"""Separate synthetic capture metadata from its original export for HTTP transfer."""

from base64 import b64decode, b64encode
import re

from . import sync_lab as lab


def _captures(events):
    lab._check(type(events) is list and len(events) <= 256, "Invalid event list")
    for event in events:
        lab._fields(event, "id phone sequence base action body")
        if event["action"] == "capture":
            yield event["body"]


def split(events):
    """Replace inline bytes in a freshly decoded message. Return only referenced objects."""
    objects = {}
    for body in _captures(events):
        lab._fields(body, "state encoded")
        raw = b64decode(body.pop("encoded"), validate=True)
        ref = lab.object_ref(raw)
        body["original"] = ref
        objects[ref["sha256"]] = raw
    return objects


def join(events, fetch):
    """Reassemble only after every digest and length match. Never accept inline bytes."""
    for body in _captures(events):
        lab._fields(body, "state original")
        ref = body["original"]
        lab._fields(ref, "size sha256")
        lab._check(type(ref["size"]) is int and 0 < ref["size"] <= lab._MAX_PHONE_BYTES
                   and type(ref["sha256"]) is str and re.fullmatch("[0-9a-f]{64}", ref["sha256"]),
                   "Invalid original reference")
        raw = fetch(ref)
        lab._check(lab.object_ref(raw) == ref, "Incorrect original")
        del body["original"]
        body["encoded"] = b64encode(raw).decode("ascii")
