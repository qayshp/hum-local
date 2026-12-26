from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch
from uuid import uuid4

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_peer as peer, sync_process as drill


class ProcessTests(TestCase):
    def test_mid_frame_disconnect_requires_specific_exit_and_recovers(self):
        report = drill.run(cut_stream=True)
        self.assertEqual(report["interruption"], "mid-frame")
        self.assertEqual(report["resolved"]["revision"], 6)
        self.assertEqual(report["resolved"]["receipts"], 3)
        self.assertEqual(report["resolved"]["pending"], 0)

    def test_real_restart_retries_and_cross_process_convergence(self):
        with TemporaryDirectory() as root:
            env = dict(os.environ, TMPDIR=root, TEMP=root, TMP=root)
            run = subprocess.run([sys.executable, "-B", "-Werror", "-m", "hum_local.sync_process"],
                                 capture_output=True, env=env, timeout=75)
            self.assertEqual(run.returncode, 0, "The local process drill failed")
            report = json.loads(run.stdout)
            self.assertEqual(report["interruption"], "withheld")
            self.assertEqual(report["peer"], report["host"])
            stages = [report[k] for k in ("matched", "conflict", "resolved", "revoked_local")]
            self.assertEqual([s["revision"] for s in stages], [3, 5, 6, 6])
            self.assertEqual([s["pending"] for s in stages], [0, 0, 0, 1])
            self.assertEqual([s["conflicts"] for s in stages], [0, 1, 0, 1])
            for name in ("log_sha256", "view_sha256", "zip_sha256"):
                self.assertEqual(len({s[name] for s in stages}), 4)
            for s in stages:
                self.assertEqual([s["receipts"], s["sessions"], s["scores"]], [3, 2, [8]])
            self.assertFalse(list(Path(root).glob("hum-*")))
            for excluded in (b'"key"', b'"token"', b'"reason"', b'"encoded"', b'"run"'):
                self.assertNotIn(excluded, run.stdout)

    def test_framing_handles_crlf_and_rejects_incomplete_or_noncanonical_input(self):
        self.assertEqual(peer.read_line(BytesIO(b'{"action":"capture"}\r\n')), {"action": "capture"})
        with self.assertRaises(EOFError):
            peer.read_line(BytesIO())
        for invalid in (b'{"x":1}', b'{"x":0,"x":1}\n', b'[1]\n', b'x' * peer.MAX_LINE + b'\n'):
            with self.assertRaises(ValueError):
                peer.read_line(BytesIO(invalid))

    def test_windows_invocation_rejects_paths_and_shell_arguments(self):
        for name in ("", "../../trial", "bad name", "-oForwardAgent=yes", "';exit", "host\n"):
            for args in [(name, "lab"), ("alias", name)]:
                with self.assertRaises(ValueError):
                    drill.windows_command(*args)
        command = drill.windows_command("test-host", "trial_1")
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertIn("BatchMode=yes", command)
        self.assertIn("ForwardAgent=no", command)
        self.assertIn("-T", command)

    def test_only_matching_run_and_key_reopen_a_paused_peer(self):
        with TemporaryDirectory() as folder, patch.object(peer, "gettempdir", return_value=folder):
            key = Fernet.generate_key().decode("ascii")
            start = dict(run=str(uuid4()), resume=False, key=key)

            def serve(hello, *steps):
                stream = BytesIO()
                peer.write_line(stream, hello)
                for action in steps:
                    peer.write_line(stream, {"action": action})
                peer.serve(BytesIO(stream.getvalue()), BytesIO())

            with patch.dict(os.environ, HUM_SYNC_TMP=str(Path(folder) / "other")):
                with self.assertRaises(ValueError):
                    serve(start, "pause")
            with patch.dict(os.environ, HUM_SYNC_TMP=folder):
                with self.assertRaises(ValueError):
                    serve(dict(start, run="../oops"), "pause")
                serve(start, "capture", "pause")
                with self.assertRaises(FileExistsError):
                    serve(start, "pause")
                resume = dict(start, resume=True)
                for change in (dict(run=str(uuid4())), dict(key=Fernet.generate_key().decode("ascii"))):
                    with self.assertRaises(ValueError):
                        serve(resume | change, "finish")
                with self.assertRaises(ValueError):
                    serve(resume, "delete")
                serve(resume, "finish")
                self.assertFalse(list(Path(folder).iterdir()))

    def test_source_mismatch_stops_before_enrollment(self):
        with TemporaryDirectory() as folder, patch.object(drill, "environment",
                                                          return_value=dict(peer.environment(), modules="x")):
            with self.assertRaisesRegex(ValueError, "Peer source"):
                with drill._peer(None, Path(folder), str(uuid4()), Fernet.generate_key(), resume=False):
                    self.fail("Peer should not start")
            self.assertFalse(list(Path(folder).glob("hum-*")))
