"""Local HTTP adapter for synthetic clients. Only the operator issues invitations."""

from base64 import b64decode, b64encode
from hmac import compare_digest
import time
from uuid import uuid4

from cryptography.fernet import Fernet

from . import sync_lab as lab
from .sync_http_objects import join, split
from .sync_http_wire import request, serve
from .sync_upload import MAX_CHUNK

_CHUNK = 1024
_ENROLL = "/v1/enroll"
_UPLOADS = "/v1/uploads"
_CHANGES = "/v1/changes"
_OBJECTS = "/v1/objects/"
_DASHBOARD = "/v1/dashboard"


def _require(ok):
    if not ok:
        raise PermissionError("Unavailable")


def _pack(key, direction, phone, method, path, nonce, data):
    return lab._encrypt(key, direction, phone, method=method, path=path, nonce=nonce, data=data)


def _unpack(key, direction, phone, method, path, token):
    msg = lab._decrypt(key, direction, phone, token)
    lab._fields(msg, "method path nonce data")
    _require(msg["method"] == method and msg["path"] == path)
    lab._check(lab._valid_id(msg["nonce"]) and type(msg["data"]) is dict, "Invalid HTTP message")
    return msg["nonce"], msg["data"]


def _call(port, key, phone, method, path, data):
    _require(phone in lab._PHONES)
    nonce = str(uuid4())
    token = _pack(key, "http-request", phone, method, path, nonce, data)
    response = request(port, method, path, phone.encode("ascii") + b"." + token)
    received, result = _unpack(key, "http-reply", phone, method, path, response)
    _require(received == nonce)
    return result


def redeem(port, phone, invitation):
    result = _call(port, invitation, phone, "POST", _ENROLL, {})
    lab._fields(result, "key")
    key = result["key"].encode("ascii")
    Fernet(key)
    return key


class Gateway:
    """One serialized dispatcher per listener, two possible fictional clients."""

    def __init__(self, service):
        self.service = service
        self._invites = {}
        self._prepared = {}

    def invite(self, phone, *, profiles=lab.PROFILES, lifetime=60, replace=False):
        lab._check(phone in lab._PHONES and type(profiles) in (set, frozenset)
                   and profiles and profiles <= lab.PROFILES and type(lifetime) is int
                   and 0 < lifetime <= 300 and type(replace) is bool, "Invalid invitation")
        with self.service._locked() as (_, _, relay):
            grant = relay.db.execute("SELECT revoked, profiles FROM policy.grants WHERE phone=?",
                                     (phone,)).fetchone()
            if replace:
                _require(grant and grant[0] == 1 and profiles <= lab._profiles(grant[1]))
            else:
                _require(grant is None)
        code = Fernet.generate_key()
        self._invites[phone] = (code, frozenset(profiles), time.monotonic() + lifetime, replace)
        return code

    def _access(self, phone, key, *, full=True, expected=None):
        with self.service._locked(expected=expected) as (_, head, relay):
            active, profiles = relay._access(phone)
            _require(compare_digest(active, key) and (not full or profiles == lab.PROFILES))
            return head

    def __call__(self, method, path, body):
        phone, dot, token = body.partition(b".")
        _require(dot and phone in (b"A", b"B"))
        phone = phone.decode("ascii")
        if path == _ENROLL:
            invitation = self._invites.get(phone)
            _require(invitation and method == "POST")
            key, profiles, deadline, replace = invitation
        else:
            key = self.service.keys.get(phone)
            _require(key)
        nonce, data = _unpack(key, "http-request", phone, method, path, token)
        if path == _ENROLL:
            lab._fields(data, "")
            _require(time.monotonic() < deadline and self._invites.pop(phone, None) == invitation)
            enroll = self.service.reenroll if replace else self.service.enroll
            active = enroll(phone, household=lab.HOUSEHOLD, profiles=profiles,
                            expires=int(time.time()) + 600)
            result = dict(key=active.decode("ascii"))
            expected = self._access(phone, active, full=False)
        else:
            active = key
            expected = self._access(phone, key, full=path != _DASHBOARD)
            if path == _DASHBOARD:
                result = self._dashboard(phone, expected, data)
            elif path == _CHANGES:
                result, expected = self._changes(phone, key, data)
            elif path.startswith(_OBJECTS):
                result = self._original(phone, expected, path[len(_OBJECTS):], data)
            else:
                result = self._upload(phone, key, method, path, data)
        reply = _pack(key, "http-reply", phone, method, path, nonce, result)
        self._access(phone, active, full=path not in (_DASHBOARD, _ENROLL), expected=expected)
        return reply

    def _upload(self, phone, key, method, path, data):
        # Keep the upload store synthetic even if a caller skips Remote.
        fixture = lab.pair()[lab._PHONES.index(phone)]
        if path == _UPLOADS:
            lab._fields(data, "sha256 size")
            lab._check(data == lab.object_ref(fixture), "Expected this client's synthetic export")
            uid = self.service.begin(phone, key, data["size"], data["sha256"], reuse=True)
            return dict(upload=uid)
        uid = path[len(_UPLOADS) + 1:]
        if method == "GET":
            lab._fields(data, "")
            return dict(offset=self.service.offset(phone, key, uid))
        lab._fields(data, "offset chunk")
        offset = data["offset"]
        chunk = b64decode(data["chunk"], validate=True)
        lab._check(type(offset) is int and 0 <= offset < len(fixture)
                   and fixture[offset:offset + len(chunk)] == chunk, "Wrong original range")
        return dict(offset=self.service.put(phone, key, uid, offset, chunk))

    def _changes(self, phone, key, data):
        lab._fields(data, "changes uploads")
        token = self.service.exchange_originals(phone, key, data["changes"], data["uploads"])
        result = lab._decrypt(key, "reply", phone, token)
        history = lab._prefix(result["events"])
        head = self._access(phone, key)
        _require(history == head.history)
        split(result["events"])
        return dict(reply=result, generation=head.generation, history=history), head

    def _original(self, phone, head, digest, data):
        lab._fields(data, "generation offset")
        _require(data["generation"] == head.generation)
        with self.service._locked(expected=head) as (_, _, relay):
            _require(relay._access(phone)[1] == lab.PROFILES)
            events, _, _ = relay._read()
            original = lab._replay(events)[1].get(digest)
            _require(original is not None)
            offset = data["offset"]
            lab._check(type(offset) is int and 0 <= offset < len(original), "Bad range")
            return dict(chunk=b64encode(original[offset:offset + _CHUNK]).decode("ascii"))

    def _dashboard(self, phone, head, data):
        # A queued ticket contains no rows. Release once, only while the same
        # authorization and assignment decision is current. Keep one per device.
        if "query" in data:
            lab._fields(data, "query")
            token = data["query"].encode("ascii")
            message = lab._decrypt(self.service.keys[phone], "query", phone, token)
            _require(message.get("selection") == {"resource": "dashboard"})
            reply = self.service.query(phone, token)
            ticket = str(uuid4())
            self._prepared[phone] = (ticket, head, time.monotonic() + 10, reply)
            return dict(ticket=ticket)
        lab._fields(data, "ticket")
        prepared = self._prepared.get(phone)
        _require(prepared and data["ticket"] == prepared[0])
        del self._prepared[phone]
        _require(head == prepared[1] and time.monotonic() < prepared[2])
        return dict(reply=prepared[3].decode("ascii"))


class Remote:
    """Local transport for one synthetic full client or restricted viewer."""

    def __init__(self, port, phone, key):
        self.port, self.phone, self._key = port, phone, key
        self._partial = {}

    def _request(self, method, path, **values):
        try:
            return _call(self.port, self._key, self.phone, method, path, values)
        except (PermissionError, ValueError):
            self._partial.clear()
            raise

    def begin(self, size, digest):
        result = self._request("POST", _UPLOADS, size=size, sha256=digest)
        lab._fields(result, "upload")
        return result["upload"]

    def offset(self, uid):
        result = self._request("GET", _UPLOADS + "/" + uid)
        lab._fields(result, "offset")
        return result["offset"]

    def put(self, uid, offset, chunk):
        result = self._request("PUT", _UPLOADS + "/" + uid, offset=offset,
                               chunk=b64encode(chunk).decode("ascii"))
        lab._fields(result, "offset")
        return result["offset"]

    def _send(self, digest, raw):
        uid = self.begin(len(raw), digest)
        for start in range(self.offset(uid), len(raw), MAX_CHUNK):
            chunk = raw[start:start + MAX_CHUNK]
            lab._check(self.put(uid, start, chunk) == start + len(chunk), "Incorrect upload position")
        return uid

    def _download(self, ref, generation):
        # Retain only a partial range across a transport interruption. A fresh
        # authorized metadata response must still identify this exact generation.
        marker = generation, ref["sha256"]
        raw = self._partial.get(marker, bytearray())
        while len(raw) < ref["size"]:
            result = self._request("GET", _OBJECTS + ref["sha256"], generation=generation, offset=len(raw))
            lab._fields(result, "chunk")
            chunk = b64decode(result["chunk"], validate=True)
            lab._check(len(chunk) == min(_CHUNK, ref["size"] - len(raw)), "Incomplete original")
            raw.extend(chunk)
            if len(raw) < ref["size"]:
                self._partial[marker] = raw
        self._partial.pop(marker, None)
        return bytes(raw)

    def exchange(self, phone, token, *, uploads=None):
        _require(phone == self.phone)
        changes = lab._decrypt(self._key, "request", phone, token)
        lab._fields(changes, "nonce cursor prefix pending")
        originals = split(changes["pending"])
        if uploads is None:
            uploads = {digest: self._send(digest, raw) for digest, raw in originals.items()}
        result = self._request("POST", _CHANGES, changes=changes, uploads=uploads)
        lab._fields(result, "generation history reply")
        reply = result["reply"]
        lab._fields(reply, "events nonce")
        _require(reply["nonce"] == changes["nonce"])
        self._partial = {k: v for k, v in self._partial.items() if k[0] == result["generation"]}
        join(reply["events"], lambda ref: self._download(ref, result["generation"]))
        lab._check(lab._prefix(reply["events"]) == result["history"], "Mismatched history")
        return lab._encrypt(self._key, "reply", phone, **reply)

    def prepare(self, token):
        result = self._request("GET", _DASHBOARD, query=token.decode("ascii"))
        lab._fields(result, "ticket")
        return result["ticket"]

    def release(self, ticket):
        result = self._request("GET", _DASHBOARD, ticket=ticket)
        lab._fields(result, "reply")
        return result["reply"].encode("ascii")

    def query(self, phone, token):
        _require(phone == self.phone)
        return self.release(self.prepare(token))
