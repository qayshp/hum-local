"""Exercise each custodian's private files and exact pipe messages with invented bytes."""

from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_custodian as worker, sync_lab as lab


ARCHIVE = dict(archive=b"new history", older_archive=b"old history")
PERMISSION = dict(policy=b"revoked", earlier=b"granted")
KEY = dict(recovery=b"new", older_key=b"old", A=b"one", B=b"two", probe=b"request")
PARTS = dict(archive=ARCHIVE, permission=PERMISSION, key=KEY)
CURRENT = dict(archive_sha256=sha256(ARCHIVE["archive"]).hexdigest(),
               policy_sha256=sha256(PERMISSION["policy"]).hexdigest())
PRIOR = dict(CURRENT, policy_sha256=sha256(PERMISSION["earlier"]).hexdigest())


def _payload(**parts):
    return {name: b64encode(raw).decode() for name, raw in parts.items()}


def _deposit(role):
    return dict(action="deposit", role=role, witness=CURRENT, prior=PRIOR, payload=_payload(**PARTS[role]))


def _release(slot="current", expected=CURRENT):
    return dict(action="release", slot=slot, expected=expected)


class CustodianTests(TestCase):
    def _exchange(self, first, *requests):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.output = BytesIO()
        finish = b'{"action":"finish"}\n'
        incoming = BytesIO(b"".join(lab._encode(item) + b"\n" for item in requests)
                           + b'{"action":"retire"}\n' + finish)
        worker.receive(first, root, incoming, self.output)
        self.assertEqual(incoming.read(), finish)
        replies = [json.loads(line) for line in self.output.getvalue().splitlines()]
        role = first["role"]
        self.assertEqual(replies.pop(0), dict(stored=role, digest=sha256(lab._encode(first)).hexdigest()))
        self.assertEqual(replies.pop(), dict(retired=role))
        return root, replies

    def test_each_role_retains_only_its_own_files_and_offers_no_keys(self):
        offers = [dict(action="offer", slot=slot) for slot in ("current", "older", "rollback")]
        for role, parts in PARTS.items():
            with self.subTest(role=role):
                root, replies = self._exchange(_deposit(role), *offers)
                self.assertEqual({p.name: p.read_bytes() for p in root.iterdir()},
                                 dict(parts, witness=lab._encode(CURRENT), prior=lab._encode(PRIOR)))
                if os.name == "posix":
                    self.assertTrue(all(p.stat().st_mode & 0o077 == 0 for p in root.iterdir()))
                data = {
                    "archive": [dict(archive=parts_raw) for parts_raw in
                                (ARCHIVE["archive"], ARCHIVE["older_archive"], ARCHIVE["archive"])],
                    "permission": [dict(policy=policy) for policy in
                                   (PERMISSION["policy"], PERMISSION["earlier"], PERMISSION["earlier"])],
                    "key": [{}, {}, {}],
                }[role]
                self.assertEqual(replies, [dict(role=role, witness=witness, data=_payload(**raw))
                                           for witness, raw in zip((CURRENT, CURRENT, PRIOR), data)])

    def test_key_release_and_deliberate_substitutions(self):
        _, replies = self._exchange(_deposit("key"), _release(), _release("older"),
                                    _release("wrong_enrollment"))
        valid = {name: KEY[name] for name in ("recovery", "A", "B", "probe")}
        releases = (valid, dict(valid, recovery=KEY["older_key"]), dict(valid, B=KEY["A"]))
        self.assertEqual(replies, [dict(role="key", witness=CURRENT, data=_payload(**raw))
                                   for raw in releases])

    def test_no_key_release_on_prior_or_incomplete_witness(self):
        for expected in (PRIOR, {}, dict(CURRENT, archive_sha256="0" * 64), dict(CURRENT, extra=1)):
            with self.assertRaises(PermissionError):
                self._exchange(_deposit("key"), _release(expected=expected))
            self.assertEqual(len(self.output.getvalue().splitlines()), 1)

    def test_wrong_role_and_extra_or_unknown_requests_only_acknowledge_storage(self):
        for role, request in (
            ("archive", _release()), ("permission", _release()), ("key", _release("rollback")),
            ("key", dict(_release(), path="unexpected")), ("key", dict(action="retire", extra=True)),
            ("archive", dict(action="offer", slot="current", role="key")),
            ("permission", dict(action="offer", slot="unknown")), ("archive", _deposit("key")),
        ):
            with self.assertRaises(ValueError):
                self._exchange(_deposit(role), request)
            self.assertEqual(len(self.output.getvalue().splitlines()), 1)

    def test_bad_deposit_fails_before_writing_any_file(self):
        original = _deposit("key")
        payload = original["payload"]
        for bad in (
            dict(original, action="offer"), dict(original, role="archive"), dict(original, role="other"),
            dict(original, path="unexpected"), dict(original, witness=dict(CURRENT, extra="bad")),
            dict(original, prior=CURRENT), dict(original, prior=dict(PRIOR, archive_sha256="0" * 64)),
            dict(original, prior=dict(PRIOR, policy_sha256="x" * 64)),
            dict(original, payload=dict(payload, policy="YQ==")), dict(original, payload={}),
            *(dict(original, payload=dict(payload, probe=value)) for value in ("", "?", "YQ=", 1)),
            dict(_deposit("archive"), payload=_payload(**dict(ARCHIVE, archive=b"bad"))),
            dict(_deposit("permission"), payload=_payload(**dict(PERMISSION, policy=b"bad"))),
            dict(_deposit("permission"), payload=_payload(**dict(PERMISSION, earlier=b"bad"))),
        ):
            with TemporaryDirectory() as temp:
                output = BytesIO()
                with self.assertRaises(ValueError):
                    worker.receive(bad, Path(temp), BytesIO(), output)
                self.assertEqual(output.getvalue(), b"")
                self.assertFalse(list(Path(temp).iterdir()))

    def test_corruption_before_acknowledgement_or_after_storage_stops_disclosure(self):
        real_read = Path.read_bytes
        for role, name, request in (("archive", "archive", dict(action="offer", slot="current")),
                                    ("permission", "prior", dict(action="offer", slot="rollback")),
                                    ("key", "witness", _release()), ("key", "B", _release())):
            for corrupt_at in (1, 2):
                reads = 0

                def damaged(path):
                    nonlocal reads
                    if path.name == name:
                        reads += 1
                        if reads == corrupt_at:
                            return b"corrupt"
                    return real_read(path)

                with (patch.object(Path, "read_bytes", damaged),
                      self.assertRaisesRegex(ValueError, "file changed")):
                    self._exchange(_deposit(role), request)
                self.assertEqual(len(self.output.getvalue().splitlines()), corrupt_at - 1)

    def test_missing_key_after_deposit_cannot_be_released_from_memory(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        output = BytesIO()

        def request_release(stream):
            (root / "recovery").unlink()
            return _release()

        with patch.object(worker, "read_line", request_release), self.assertRaises(FileNotFoundError):
            worker.receive(_deposit("key"), root, BytesIO(), output)
        self.assertEqual(len(output.getvalue().splitlines()), 1)
