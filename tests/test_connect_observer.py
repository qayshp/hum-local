from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from runpy import run_path
import socket
from threading import Thread
from unittest import TestCase


observer = run_path(str(Path(__file__).resolve().parents[1] / "tools" / "bluetooth-lab" /
                        "connect_observer.py"))
category = observer["category"]
Observer = observer["Observer"]


class ConnectObserverTests(TestCase):
    def test_exact_target_only(self):
        self.assertEqual(category(b"CONNECT api.p.kolibree.com:443 HTTP/1.1\r\n"), "api")
        self.assertEqual(category(b"CONNECT CONTROL.INVALID:443 HTTP/1.0\r\n"), "control")
        for target in (b"api.p.kolibree.com.invalid:443", b"api.p.kolibree.com:80",
                       b"api.p.kolibree.com:443/path", b"arbitrary.invalid:443"):
            self.assertEqual(category(b"CONNECT " + target + b" HTTP/1.1\r\n"), "other_connect")

    def test_unrecognized_lines(self):
        for line in (b"", b"CONNECT", b"GET /private HTTP/1.1", b"\xff\x00", b"CONNECT x extra HTTP/1.0"):
            self.assertEqual(category(line), "other")

    def test_loopback_rejection_and_output(self):
        log = StringIO()
        with Observer(0) as server, redirect_stdout(log):
            self.assertEqual(server.server_address[0], "127.0.0.1")
            server.timeout = 3
            for message in (b"CONNECT control.invalid:443 HTTP/1.1\r\n\r\n",
                            b"GET /private HTTP/1.1\r\nHost: confidential.invalid\r\n\r\n"):
                worker = Thread(target=server.handle_request)
                worker.start()
                with socket.create_connection(server.server_address, timeout=3) as client:
                    client.sendall(message)
                    self.assertTrue(client.recv(128).startswith(b"HTTP/1.1 502 Local test"))
                worker.join(timeout=4)
                self.assertFalse(worker.is_alive())
        output = [json.loads(line) for line in log.getvalue().splitlines()]
        self.assertEqual([entry["counts"] for entry in output], [{"control": 1}, {"control": 1, "other": 1}])
        for entry in output:
            self.assertEqual(set(entry), {"elapsed_s", "counts"})
            self.assertIsInstance(entry["elapsed_s"], (int, float))
