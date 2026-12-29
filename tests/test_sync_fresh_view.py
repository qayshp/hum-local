"""Delay an encrypted dashboard after the service has finished authorizing it."""

import gc
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_fresh_view, sync_lab as lab
from hum_local.scoped_dashboard import decode
from hum_local.sync_conflict import _edit
from hum_local.sync_fresh_view import queued_dashboard
from hum_local.sync_permissions import populate, query
from hum_local.sync_recovery import keygen
from hum_local.sync_service import Service
from hum_local.sync_status import ClientStatus


def _reader(pipe):
    """A separate restricted process receives no client journal or service paths."""
    def exchange(phone, request):
        pipe.send_bytes(request)
        reply = pipe.recv_bytes()
        if not reply:
            raise PermissionError("Unavailable")
        return reply

    with pipe:
        try:
            data = queued_dashboard(exchange, "B", pipe.recv_bytes())
        except PermissionError:
            pipe.send_bytes(b"unavailable")
        else:
            pipe.send_bytes(lab._encode([len(data.records), len(data.people), len(data.brushes)]))


class QueuedDashboardTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.service = Service(self.root / "service", self.root / "authority", {}, create=True)
        self.journal = self.root / "reviewer"
        with lab.Client(self.journal, "A") as a, lab.Client(self.root / "fixture", "B") as b:
            ids = populate(self.service, a, b)
            self.first = a.snapshot()["sessions"][ids[500]]["person"]
        self.service.restrict("B", {lab.SECOND_PERSON})
        self.key = self.service.keys["B"]

    def move(self):
        with lab.Client(self.journal, "A") as a:
            _edit(a, self.first, "Reassign the scored session", False)
            a.sync(self.service, self.service.keys["A"])

    def test_control_request_nonce_alone_accepts_a_delayed_reply(self):
        def delay(phone, request):
            reply = self.service.query(phone, request)
            self.move()  # No service locks or rendering hooks remain here.
            return reply

        old = decode(query(delay, "B", self.key, "dashboard"))
        self.assertEqual([(r.duration_ms, r.coverage) for r in old.records], [(16000, 8)])
        self.assertEqual(query(self.service.query, "B", self.key, "dashboard")["records"], [])

    def delayed_reader(self, change, *, deny=False):
        context = get_context("spawn")
        parent, child = context.Pipe()
        worker = context.Process(target=_reader, args=(child,))

        def receive():
            self.assertTrue(parent.poll(30), "Restricted reader stopped responding")
            return parent.recv_bytes()

        with parent, child:
            worker.start()
            child.close()
            try:
                parent.send_bytes(self.key)
                request = receive()
                held = self.service.query("B", request)
                change()
                parent.send_bytes(held)
                fresh = receive()
                self.assertTrue(fresh != request)
                if deny:
                    with self.assertRaises(PermissionError):
                        self.service.query("B", fresh)
                    parent.send_bytes(b"")
                else:
                    parent.send_bytes(self.service.query("B", fresh))
                result = receive()
                worker.join(timeout=30)
                self.assertEqual(worker.exitcode, 0)
                return result
            finally:
                if worker.is_alive():
                    worker.terminate()
                    worker.join()
                worker.close()

    def test_pending_reassignment_crosses_restart_and_delivery(self):
        files = self.root / "archive", self.root / "recovery-key"
        keygen(files[1])
        before = self.service.head()
        with lab.Client(self.journal, "A") as a:
            status = ClientStatus(persistent=True)
            status.sync(a, self.service, self.service.keys["A"])
            a.opt_in(False)
            _edit(a, self.first, "Move while offline", False)
            status.backup(a, *files)
            saved = status.describe(a)
            self.assertIn("Pending 1", saved)
            self.assertNotIn("unknown", saved)
            self.assertIn("Backup verified", saved)

        def publish():
            self.service = Service(self.service.root, self.service.authority, dict(self.service.keys))
            with lab.Client(self.journal, "A") as a:
                reopened = ClientStatus(persistent=True, backup_files=files)
                self.assertEqual(reopened.describe(a), saved)
                self.assertFalse(a._read()[2])
                a.opt_in(True)
                reopened.sync(a, self.service, self.service.keys["A"])

        self.assertEqual(self.delayed_reader(publish), b"[0,0,0]")
        after = self.service.head()
        self.assertEqual((before.revision, after.revision), (4, 5))
        self.assertEqual(before.policy, after.policy)
        with lab.Client(self.journal, "A") as a:
            confirmed = ClientStatus(persistent=True, backup_files=files).describe(a)
            self.assertIn("Pending 0", confirmed)
            self.assertNotIn("unknown", confirmed)
            self.assertIn("Backup stale", confirmed)

    def test_revocation_with_unchanged_history_denies_fresh_read(self):
        before = self.service.head()
        result = self.delayed_reader(lambda: self.service.revoke("B"), deny=True)
        self.assertEqual(result, b"unavailable")
        after = self.service.head()
        self.assertEqual(before.history, after.history)
        self.assertEqual(after.policy_revision, before.policy_revision + 1)
        reopened = Service(self.service.root, self.service.authority, dict(self.service.keys))
        with self.assertRaises(PermissionError):
            queued_dashboard(reopened.query, "B", self.key)

    def test_old_writer_cannot_supply_the_second_reply_even_if_grants_match(self):
        before = self.service.head()
        successor = []

        def replace():
            successor.append(self.service.takeover(self.root / "successor"))

        self.assertEqual(self.delayed_reader(replace, deny=True), b"unavailable")
        host, = successor
        after = host.head()
        self.assertEqual((after.policy, after.history), (before.policy, before.history))
        self.assertEqual(after.epoch, before.epoch + 1)
        data = queued_dashboard(host.query, "B", self.key)
        self.assertEqual([(r.duration_ms, r.coverage) for r in data.records], [(16000, 8)])

    def test_expiry_without_a_new_history_policy_or_writer(self):
        before = self.service.head()
        initial = lab.time.time()
        with patch.object(lab.time, "time", return_value=initial) as clock:
            def delay(phone, request):
                reply = self.service.query(phone, request)
                clock.return_value = initial + 601
                return reply

            with self.assertRaises(PermissionError):
                queued_dashboard(delay, "B", self.key)
            self.assertEqual(clock.return_value, initial + 601)
        self.assertEqual(self.service.head(), before)

    def test_replay_cannot_stand_in_for_the_foreground_reply(self):
        held = []

        def replay(phone, request):
            if not held:
                held.append(self.service.query(phone, request))
            return held[0]

        with self.assertRaisesRegex(ValueError, "Unrelated response"):
            queued_dashboard(replay, "B", self.key)

    def test_unavailable_foreground_has_no_fallback_to_the_queued_session(self):
        calls = []

        def lose(phone, request):
            calls.append(phone)
            if len(calls) == 2:
                raise ConnectionError("Interrupted")
            return self.service.query(phone, request)

        with patch.object(sync_fresh_view, "decode", wraps=decode) as display:
            with self.assertRaises(ConnectionError):
                queued_dashboard(lose, "B", self.key)
            self.assertEqual(calls, ["B", "B"])
            display.assert_not_called()

    def test_expired_second_reply_requires_explicit_refresh(self):
        now = [0]
        calls = []

        def delay_again(phone, request):
            reply = self.service.query(phone, request)
            calls.append(phone)
            if len(calls) == 2:
                self.move()
                now[0] += 5
            return reply

        with self.assertRaises(TimeoutError):
            queued_dashboard(delay_again, "B", self.key, clock=lambda: now[0])
        self.assertEqual(calls, ["B", "B"])
        self.assertEqual(queued_dashboard(self.service.query, "B", self.key).records, [])

    def test_tk_clears_details_before_each_exchange_and_only_paints_fresh_data(self):
        try:
            import tkinter as tk
            from hum_local.scoped_view import ScopedViewer
        except ImportError:
            self.skipTest("Tk is not installed")
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Tk display unavailable")
        # Run after destroy on the Tk thread. Otherwise a later HTTP worker
        # can collect cycles holding Tcl variables and abort the interpreter.
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        root.withdraw()
        window = ScopedViewer(root, lambda: queued_dashboard(self.service.query, "B", self.key))
        old = window.pane
        old.open.invoke()
        detail = window.detail
        self.assertIn("Coverage 8.0%", detail.get("1.0", "end"))
        observed = []

        def delay(phone, request):
            observed.append((old.winfo_exists(), detail.winfo_exists(), window.body.winfo_children()))
            reply = self.service.query(phone, request)
            if len(observed) == 1:
                self.move()
            elif len(observed) == 3:
                self.service.revoke("B")
            return reply

        window.fetch = lambda: queued_dashboard(delay, "B", self.key)
        self.assertTrue(window.refresh())
        pane = window.pane
        self.assertEqual((pane.records, pane.dataset.people, pane.dataset.brushes), ([], {}, {}))
        self.assertEqual(pane.metrics[0][0]["text"], "0")
        self.assertTrue(pane.open.instate(["disabled"]))
        self.assertFalse(window.refresh())
        self.assertEqual(observed, [(0, 0, [])] * 4)
        self.assertIn("unavailable", window.status.get())
        self.assertFalse(window.body.winfo_children())
        self.assertIsNone(window.pane)
        self.assertIsNone(window.detail)
        root.update()
