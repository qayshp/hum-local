from datetime import UTC, datetime
import json
import os
from pathlib import Path
import subprocess
import sys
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


class PersistentStatusTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.root / "journal"
        self.relay = self.enterContext(lab.Relay(self.root / "relay", {}))
        self.key = self.relay.enroll("A", household=lab.HOUSEHOLD, profiles=lab.PROFILES,
                                     expires=int(time.time()) + 600)
        self.files = self.root / "private-archive", self.root / "private-key"
        recovery.keygen(self.files[1])
        with lab.Client(self.db, "A") as client:
            client.capture()
            client.opt_in(True)
            status = sync_status.ClientStatus(persistent=True)
            with patch.object(sync_status, "datetime") as clock:
                clock.now.return_value = datetime(2026, 12, 26, 1, 2, 3, tzinfo=UTC)
                status.sync(client, self.relay, self.key)
            receipt = next(iter(client.snapshot()["receipts"]))
            client.assign(receipt, None, REVIEW)
            status.backup(client, *self.files)

    def provider(self):
        return sync_status.ClientStatus(persistent=True, backup_files=self.files)

    def reopen(self, journal=None):
        with lab.Client(journal or self.db, "A") as client:
            return self.provider().describe(client)

    def test_fresh_process_reopens_pending_sync_and_verified_backup_without_a_relay(self):
        script = """
from pathlib import Path
import sys
from hum_local.sync_lab import Client
from hum_local.sync_status import ClientStatus
with Client(Path(sys.argv[1]), "A") as client:
    print(ClientStatus(persistent=True, backup_files=sys.argv[2:]).describe(client))
"""
        run = subprocess.run([sys.executable, "-B", "-Werror", "-X", "utf8", "-c", script,
                              str(self.db), *map(str, self.files)], capture_output=True, check=True,
                             encoding="utf-8", timeout=30, cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(run.stdout.strip(), "Local journal · Pending 1 · Last sync "
                         "2026-12-26 01:02:03Z · Backup verified")
        with lab.Client(self.db, "A") as client:
            (raw,), = client.db.execute("SELECT local_status FROM lab")
            self.assertTrue(all(item not in raw for item in
                                (b"private-", self.key, self.files[1].read_bytes()[-32:], b"reviewer")))
            data = json.loads(raw)
            self.assertEqual(data["sync"]["success"]["cursor"], 1)
            self.assertEqual(data["backup"]["success"]["cursor"], 1)
            self.assertIn("Backup unknown", sync_status.ClientStatus(persistent=True).describe(client))
            self.provider().sync(client, self.relay, self.key)
        self.assertIn("Pending 0", self.reopen())
        self.assertIn("Backup stale", self.reopen())

    def test_restart_revalidates_each_file_including_same_length_and_date(self):
        for item in self.files:
            previous = item.read_bytes()
            info = item.stat()
            item.unlink()
            self.assertIn("Backup missing", self.reopen())
            item.write_bytes(previous[:-1] + bytes([previous[-1] ^ 1]))
            os.utime(item, ns=(info.st_atime_ns, info.st_mtime_ns))
            self.assertIn("Backup changed", self.reopen())
            item.write_bytes(previous)
            self.assertIn("Backup verified", self.reopen())
        with patch.object(recovery, "_open", side_effect=ValueError("private")):
            text = self.reopen()
            self.assertIn("Backup check failed", text)
            self.assertNotIn("private", text)

    def test_stale_status_when_a_pending_edit_changes_only_the_local_digest(self):
        with lab.Client(self.db, "A") as client:
            receipt = next(iter(client.snapshot()["receipts"]))
            client.assign(receipt, None, REVIEW)
        self.assertIn("Pending 2 · Last sync 2026-12-26 01:02:03Z · Backup stale", self.reopen())

    def test_later_backup_attempt_cannot_be_overwritten_by_a_late_completion(self):
        restore = recovery.restore
        newer = self.root / "new-archive", self.files[1]
        with lab.Client(self.db, "A") as first, lab.Client(self.db, "A") as second:
            def supersede(*args, **kwargs):
                restore(*args, **kwargs)
                with patch.object(recovery, "restore", restore):
                    self.provider().backup(second, *newer)

            with patch.object(recovery, "restore", supersede), self.assertRaisesRegex(ValueError, "superseded"):
                self.provider().backup(first, self.root / "old-archive", self.files[1])
        self.assertIn("Backup changed", self.reopen())
        self.files = newer
        self.assertIn("Backup verified", self.reopen())

    def test_replaced_and_portably_restored_clients_start_without_local_evidence(self):
        restored = self.root / "restored"
        recovery.restore(self.files[0], restored, self.files[1], phone="A")
        self.assertIn("Pending 1 · Last sync unknown · Backup unknown", self.reopen(restored))
        self.db.rename(self.root / "old")
        self.assertIn("Pending 0 · Last sync unknown · Backup unknown", self.reopen())
        with lab.Client(self.db, "A") as client:
            self.assertNotIn("local_status", [r[1] for r in client.db.execute("PRAGMA table_info(lab)")])

    def test_failures_keep_previous_sync_but_never_advertise_an_unverified_backup(self):
        self.relay.revoke("A")
        with lab.Client(self.db, "A") as client:
            with self.assertRaises(PermissionError):
                self.provider().sync(client, self.relay, self.key)
            with self.assertRaises(FileExistsError):
                self.provider().backup(client, *self.files)
        text = self.reopen()
        self.assertIn("2026-12-26 01:02:03Z (attempt failed or interrupted)", text)
        self.assertIn("Backup failed or interrupted", text)
        self.assertIn("Pending 1", text)

    def test_failure_after_reply_does_not_promote_old_timestamp_to_current_position(self):
        with lab.Client(self.db, "A") as client:
            original = client.sync

            def interrupted(*args):
                original(*args)
                raise OSError("Interrupted")

            with patch.object(client, "sync", interrupted), self.assertRaises(OSError):
                self.provider().sync(client, self.relay, self.key)
        text = self.reopen()
        self.assertIn("Pending 0 · Last sync unknown (attempt failed or interrupted)", text)
        self.assertIn("Backup stale", text)

    def test_uncommitted_and_malformed_local_state_cannot_claim_success(self):
        with lab.Client(self.db, "A") as client:
            client.db.execute("BEGIN")
            self.assertIn("Pending unknown", self.provider().describe(client))
            with self.assertRaises(ValueError):
                self.provider().sync(client, self.relay, self.key)
            self.assertTrue(client.db.in_transaction)
            client.db.rollback()
            (raw,), = client.db.execute("SELECT local_status FROM lab")
            data = json.loads(raw)
            for bad in (b"broken", lab._encode(dict(data, writer="B")),
                        lab._encode(dict(data, household="other"))):
                client.db.execute("UPDATE lab SET local_status=?", (bad,))
                self.assertIn("Pending 1 · Last sync unknown · Backup unknown",
                              self.provider().describe(client))
