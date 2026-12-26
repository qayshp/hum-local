from datetime import UTC, datetime
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_lab as lab, sync_recovery as recovery, sync_status


REVIEW = dict(by="fixture reviewer", at="2026-12-26T00:00:00Z", reason="Test")


class ClientStatusTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.client = self.enterContext(lab.Client(self.root / "client", "A"))
        self.relay = self.enterContext(lab.Relay(self.root / "relay", {}))
        self.grant = dict(household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                          expires=int(time.time()) + 600)
        self.key = self.relay.enroll("A", **self.grant)
        self.key_file = self.root / "private-recovery-key"
        self.archive = self.root / "private-archive"
        recovery.keygen(self.key_file)
        self.status = sync_status.ClientStatus()

    def describe(self):
        return self.status.describe(self.client)

    def sync(self):
        self.status.sync(self.client, self.relay, self.key)

    def backup(self):
        self.status.backup(self.client, self.archive, self.key_file)

    def edit(self):
        receipt = next(iter(self.client.snapshot()["receipts"]))
        self.client.assign(receipt, None, REVIEW)

    def test_status_is_local_to_one_open_client_and_session(self):
        self.assertIn("This session", self.describe())
        self.assertIn("Pending 0", self.describe())
        self.client.capture()
        self.assertIn("Pending 1", self.describe())
        self.client.opt_in(True)
        self.sync()
        self.backup()
        with lab.Client(self.root / "client", "A") as reopened:
            with self.assertRaises(ValueError):
                self.status.describe(reopened)
            fresh = sync_status.ClientStatus().describe(reopened)
            self.assertIn("Pending 0", fresh)
            self.assertIn("Last sync unknown", fresh)
            self.assertIn("Backup unknown", fresh)

    def test_sync_records_success_only_and_keeps_last_success_after_denial(self):
        self.client.capture()
        with self.assertRaises(PermissionError):
            self.sync()
        self.assertIn("Last sync unknown", self.describe())
        self.assertIn("failed", self.describe())
        self.client.opt_in(True)
        with patch.object(sync_status, "datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 26, 1, 2, 3, tzinfo=UTC)
            self.sync()
            clock.now.assert_called_once_with(UTC)
        self.assertIn("Last sync 2026-12-26 01:02:03Z", self.describe())
        self.assertNotIn("failed", self.describe())
        self.edit()
        self.relay.revoke("A")
        with self.assertRaises(PermissionError):
            self.sync()
        self.assertIn("Last sync 2026-12-26 01:02:03Z", self.describe())
        self.assertIn("failed", self.describe())
        self.assertIn("Pending 1", self.describe())

    def test_lost_reply_is_not_a_success_and_failure_details_stay_private(self):
        self.client.capture()
        self.client.opt_in(True)
        exchange = self.relay.exchange

        def lose_reply(*args):
            exchange(*args)
            raise OSError("private diagnostic")

        with patch.object(self.relay, "exchange", lose_reply), self.assertRaises(OSError):
            self.sync()
        text = self.describe()
        self.assertTrue(self.key.decode() not in text and "private" not in text)
        self.assertIn("Pending 1", text)
        self.assertIn("Last sync unknown", text)
        self.sync()
        self.assertIn("Pending 0", self.describe())
        self.assertNotIn("failed", self.describe())
        self.assertEqual(self.relay._read()[1], 1)

    def test_success_can_leave_an_edit_pending_and_backup_stale(self):
        self.client.capture()
        self.client.opt_in(True)
        exchange = self.relay.exchange

        def edit_during_sync(*args):
            reply = exchange(*args)
            self.edit()
            return reply

        with patch.object(self.relay, "exchange", edit_during_sync):
            self.sync()
        self.assertNotIn("Last sync unknown", self.describe())
        self.assertIn("Pending 1", self.describe())
        self.backup()
        self.assertIn("Backup verified", self.describe())
        self.edit()
        self.assertIn("Pending 2", self.describe())
        self.assertIn("Backup stale", self.describe())

    def test_backup_restores_pending_work_and_tracks_cursor_even_with_same_log(self):
        self.client.capture()
        self.client.opt_in(True)
        before = self.client._read()
        with patch.object(recovery, "restore", wraps=recovery.restore) as restore:
            self.backup()
        self.assertEqual(restore.call_count, 1)
        self.assertFalse(restore.call_args.args[1].parent.exists())
        self.assertTrue(before == self.client._read())
        self.assertIn("Backup verified", self.describe())
        self.assertIn("Pending 1", self.describe())
        self.client.opt_in(False)
        self.assertIn("Backup verified", self.describe())
        self.client.opt_in(True)
        self.sync()
        self.assertTrue(before[0] == self.client._read()[0])
        self.assertIn("Pending 0", self.describe())
        self.assertIn("Backup stale", self.describe())

    def test_empty_exchange_keeps_backup_current_and_remote_capture_changes_it(self):
        self.client.opt_in(True)
        self.backup()
        self.sync()
        self.assertIn("Backup verified", self.describe())
        with lab.Client(self.root / "other", "B") as other:
            other.capture()
            other.opt_in(True)
            other.sync(self.relay, self.relay.enroll("B", **self.grant))
        self.sync()
        self.assertIn("Pending 0", self.describe())
        self.assertIn("Backup stale", self.describe())

    def test_refresh_detects_missing_or_replaced_files_even_with_same_timestamp(self):
        self.client.capture()
        self.backup()
        for path in (self.archive, self.key_file):
            original = path.read_bytes()
            info = path.stat()
            path.unlink()
            self.assertIn("Backup missing", self.describe())
            path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
            self.assertIn("Backup changed", self.describe())
            path.write_bytes(original)
            self.assertIn("Backup verified", self.describe())
            self.assertNotIn("private", self.describe())

    def test_failed_write_preserves_existing_generation_and_allows_retry(self):
        self.backup()
        original = self.archive.read_bytes()
        with self.assertRaises(FileExistsError):
            self.backup()
        self.assertTrue(self.archive.read_bytes() == original)
        self.assertIn("Backup failed", self.describe())
        self.assertNotIn("private", self.describe())
        self.status.backup(self.client, self.root / "next", self.key_file)
        self.assertIn("Backup verified", self.describe())

    def test_missing_or_different_restore_cannot_be_verified(self):
        with patch.object(recovery, "restore", return_value=None), self.assertRaises(ValueError):
            self.backup()
        self.assertIn("Backup failed", self.describe())
        self.client.capture()

        def wrong_restore(archive, destination, key_file, *, phone):
            with lab.Client(destination, phone) as other:
                other.capture()  # Same count and cursor, distinct IDs.

        with patch.object(recovery, "restore", wrong_restore), self.assertRaises(ValueError):
            self.status.backup(self.client, self.root / "next", self.key_file)
        self.assertIn("Backup failed", self.describe())

    def test_replacement_during_restore_blocks_success(self):
        restore = recovery.restore

        def replace_after_restore(*args, **kwargs):
            restore(*args, **kwargs)
            self.archive.write_bytes(b"changed")

        with patch.object(recovery, "restore", replace_after_restore), self.assertRaises(ValueError):
            self.backup()
        self.assertIn("Backup failed", self.describe())

    def test_uncommitted_changes_are_neither_advertised_nor_sent(self):
        self.client.capture()
        self.client.opt_in(True)
        self.client.db.execute("BEGIN")
        self.client.db.execute("UPDATE lab SET revision=1")
        self.assertIn("Pending unknown", self.describe())
        with self.assertRaises(ValueError):
            self.sync()
        with self.assertRaises(ValueError):
            self.backup()
        self.assertTrue(self.client.db.in_transaction)
        self.client.db.rollback()
        self.assertIn("Pending 1", self.describe())
        self.assertEqual(self.relay._read()[1], 0)
        self.assertFalse(self.archive.exists())

    def test_unreadable_journal_does_not_claim_empty_queue_or_verified_backup(self):
        self.client.capture()
        self.backup()
        self.client.db.execute("DELETE FROM changes")
        self.assertIn("Pending unknown", self.describe())
        self.assertIn("Backup unknown", self.describe())
