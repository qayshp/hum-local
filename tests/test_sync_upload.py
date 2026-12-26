from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_lab, sync_upload
from hum_local.sync_upload import MAX_CHUNK, Uploads


OWNER = sha256(b"synthetic collection and device").hexdigest()
OTHER = sha256(b"different device").hexdigest()


class UploadTests(TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "uploads.sqlite"
        self.store = Uploads(self.path, create=True)

    def start(self, data):
        return self.store.begin(OWNER, len(data), sha256(data).hexdigest())

    def test_interrupted_request_and_lost_replies(self):
        with sync_lab.Client(self.path.parent / "a", "A") as client:
            client.capture()
            client.opt_in(True)
            token = client.request(Fernet.generate_key())
        key = self.start(token)
        self.assertEqual(self.store.offset(OWNER, key), 0)
        self.store.put(OWNER, key, 0, token[:33])  # Drop the reply.
        reopened = Uploads(self.path)
        self.assertEqual(reopened.offset(OWNER, key), 33)
        self.assertEqual(reopened.put(OWNER, key, 0, token[:33]), 33)
        self.assertEqual(reopened.put(OWNER, key, 33, token[33:]), len(token))
        self.assertEqual(reopened.complete(OWNER, key), token)
        retry = Uploads(self.path)
        self.assertEqual(retry.put(OWNER, key, 0, token[:33]), len(token))
        self.assertEqual(retry.complete(OWNER, key), token)

    def test_full_message_in_maximum_chunks(self):
        token = bytes(range(256)) * (sync_lab._MAX_MESSAGE // 256)
        key = self.start(token)
        for offset in range(0, len(token), MAX_CHUNK):
            part = token[offset:offset + MAX_CHUNK]
            self.assertEqual(self.store.put(OWNER, key, offset, part), offset + len(part))
        self.assertEqual(self.store.complete(OWNER, key), token)

    def test_interruption_before_chunk_commit_rolls_back_bytes_and_offset(self):
        key = self.start(b"abc")
        self.store.put(OWNER, key, 0, b"a")
        transaction = self.store._transaction

        @contextmanager
        def interrupt(**kwargs):
            with transaction(**kwargs) as db:
                yield db
                raise InterruptedError

        with patch.object(self.store, "_transaction", interrupt), self.assertRaises(InterruptedError):
            self.store.put(OWNER, key, 1, b"bc")
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT received, token FROM uploads").fetchone()
        self.assertEqual(row, (1, b"a\x00\x00"))
        reopened = Uploads(self.path)
        reopened.put(OWNER, key, 1, b"bc")
        self.assertEqual(reopened.complete(OWNER, key), b"abc")

    def test_rejects_gap_overrun_partial_overlap_and_changed_retry(self):
        key = self.start(b"abcde")
        self.store.put(OWNER, key, 0, b"abc")
        for offset, chunk in ((4, b"e"), (3, b"def"), (2, b"cd"), (0, b"abx")):
            with self.assertRaises(ValueError):
                self.store.put(OWNER, key, offset, chunk)
            self.assertEqual(self.store.offset(OWNER, key), 3)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.store.complete(OWNER, key)
        self.store.put(OWNER, key, 3, b"de")
        with self.assertRaises(ValueError):
            self.store.put(OWNER, key, 3, b"df")
        self.assertEqual(self.store.complete(OWNER, key), b"abcde")

    def test_digest_checked_each_time(self):
        key = self.start(b"abc")
        self.store.put(OWNER, key, 0, b"abc")
        self.assertEqual(self.store.complete(OWNER, key), b"abc")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE uploads SET token=?", (b"abd",))
        with self.assertRaisesRegex(ValueError, "digest"):
            self.store.complete(OWNER, key)

    def test_unknown_expired_and_wrong_owner_look_the_same(self):
        with patch.object(sync_upload.time, "time", return_value=1000) as clock:
            key = self.start(b"a")
            clock.return_value += 3599
            self.store.put(OWNER, key, 0, b"a")
            self.assertEqual(self.store.complete(OWNER, key), b"a")
            for owner, upload_id in ((OTHER, key), (OWNER, OTHER), (OWNER, key)):
                if (owner, upload_id) == (OWNER, key):
                    clock.return_value += 1
                for call, args in ((self.store.offset, ()), (self.store.put, (0, b"a")),
                                   (self.store.complete, ())):
                    with self.assertRaisesRegex(PermissionError, "^Upload unavailable$"):
                        call(owner, upload_id, *args)

    def test_store_reserves_declared_bytes_and_slots_until_expiry(self):
        with (patch.object(sync_upload.time, "time", return_value=1000) as clock,
              patch.object(sync_upload, "_MAX_BYTES", 5),
              patch.object(sync_upload, "_MAX_UPLOADS", 2)):
            first = self.start(b"abc")
            with self.assertRaisesRegex(ValueError, "quota"):
                self.store.begin(OTHER, 3, OTHER)
            self.store.put(OWNER, first, 0, b"abc")
            self.store.complete(OWNER, first)
            self.start(b"a")
            with self.assertRaisesRegex(ValueError, "quota"):
                Uploads(self.path).begin(OTHER, 1, OTHER)
            clock.return_value += 3600
            fresh = self.start(b"abcde")
            self.assertEqual(self.store.offset(OWNER, fresh), 0)
            with self.assertRaises(PermissionError):
                self.store.offset(OWNER, first)

    def test_malformed_declarations_and_chunks(self):
        for invalid in ("", OWNER.upper(), OWNER + "\n", OWNER[:-1], OWNER.encode(), None, []):
            with self.assertRaises(ValueError):
                self.store.begin(invalid, 1, OWNER)
            with self.assertRaises(ValueError):
                self.store.begin(OWNER, 1, invalid)
            with self.assertRaises(ValueError):
                self.store.offset(OWNER, invalid)
        for size in (True, 0, -1, 1.0, "1", sync_lab._MAX_MESSAGE + 1):
            with self.assertRaises(ValueError):
                self.store.begin(OWNER, size, OWNER)
        key = self.start(b"x" * (MAX_CHUNK + 1))
        for offset in (False, -1, 0.0, "0", 2**100):
            with self.assertRaises(ValueError):
                self.store.put(OWNER, key, offset, b"x")
        for chunk in (b"", "x", bytearray(b"x"), None, b"x" * (MAX_CHUNK + 1)):
            with self.assertRaises(ValueError):
                self.store.put(OWNER, key, 0, chunk)
        self.assertEqual(self.store.offset(OWNER, key), 0)

    def test_concurrent_conflicting_writes_cannot_replace_one_another(self):
        key = self.start(b"a")
        ready = Barrier(2)

        def send(data):
            ready.wait(timeout=5)
            try:
                self.store.put(OWNER, key, 0, data)
            except ValueError:
                return None
            return data

        with ThreadPoolExecutor(max_workers=2) as pool:
            winner, = (data for data in pool.map(send, (b"a", b"b")) if data)
        self.assertEqual(self.store.put(OWNER, key, 0, winner), 1)
        if winner == b"a":
            self.assertEqual(self.store.complete(OWNER, key), winner)
        else:
            with self.assertRaisesRegex(ValueError, "digest"):
                self.store.complete(OWNER, key)

    def test_refuses_to_initialize_over_existing_files_and_recovery_inputs(self):
        target = self.path.parent / "another"
        with self.assertRaises(FileNotFoundError):
            Uploads(target)
        for suffix in ("-wal", "-shm", "-journal", ""):
            prior = target.with_name(target.name + suffix)
            prior.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                Uploads(target, create=True)
            self.assertEqual(prior.read_bytes(), b"keep")
            prior.unlink()
        with self.assertRaises(ValueError):
            Uploads(self.path.with_name("another-WAL"), create=True)
        with closing(sqlite3.connect(target)) as db:
            db.execute("CREATE TABLE unrelated (id INTEGER)")
        before = target.read_bytes()
        with self.assertRaises(ValueError):
            Uploads(target)
        self.assertEqual(target.read_bytes(), before)
