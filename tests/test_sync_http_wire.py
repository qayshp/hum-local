from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from io import StringIO
import os
import socket
from unittest import TestCase
from unittest.mock import Mock, patch

from hum_local import sync_http_wire as wire


UPLOAD = "/v1/uploads/" + "ab" * 32
OBJECT = "/v1/objects/" + "09" * 32
MAXIMUM = 2 * 1024 * 1024 + 16
POST = b"POST /v1/changes HTTP/1.1\r\n"
GET = b"GET /v1/dashboard HTTP/1.1\r\n"
BINARY = b"Content-Type: application/octet-stream\r\nContent-Length: "


def raw(port, data):
    with socket.create_connection(("127.0.0.1", port), timeout=4) as peer:
        peer.sendall(data)
        peer.shutdown(socket.SHUT_WR)
        with peer.makefile("rb") as stream:
            return stream.read()


class LoopbackWireTests(TestCase):
    def test_ipv4_loopback_only_with_an_os_assigned_port(self):
        bind = wire._Server.server_bind
        addresses = []

        def record(server):
            addresses.append((server.socket.family, server.server_address))
            bind(server)
            addresses.append((server.socket.family, server.socket.getsockname()))

        with patch.object(wire._Server, "server_bind", record), wire.serve(Mock()) as port:
            self.assertGreater(port, 0)
            self.assertEqual(addresses, [(socket.AF_INET, ("127.0.0.1", 0)),
                                         (socket.AF_INET, ("127.0.0.1", port))])
        with (patch.object(wire._Server, "server_bind", side_effect=OSError("private")),
              self.assertRaisesRegex(OSError, "^Lab listener unavailable$"), wire.serve(Mock())):
            self.fail("Unexpected listener")

    def test_binary_and_header_round_trips_on_every_route(self):
        binary = bytes(range(256)) * (MAXIMUM // 256) + bytes(range(16))
        token = b"{" + b"x" * 8190 + b"}"
        dispatch = Mock(side_effect=lambda method, path, data: data)
        with (wire.serve(dispatch) as port,
              patch.dict(os.environ, HTTP_PROXY="http://127.0.0.1:1", NO_PROXY=""),
              patch.object(socket, "getaddrinfo", side_effect=AssertionError("unexpected lookup"))):
            for method, path, data in (
                    ("POST", "/v1/enroll", b"opaque\x00\xff"),
                    ("POST", "/v1/uploads", b"reserve"),
                    ("PUT", UPLOAD, b"part\r\n\r\n"),
                    ("GET", UPLOAD, b"offset"),
                    ("POST", "/v1/changes", binary),
                    ("GET", OBJECT, b'{"opaque": "header"}'),
                    ("GET", "/v1/dashboard", token)):
                self.assertEqual(wire.request(port, method, path, data), data)
                dispatch.assert_called_once_with(method, path, data)
                dispatch.reset_mock()

    def test_http_client_get_has_no_body_and_no_cache_or_cors(self):
        dispatch = Mock(return_value=b"\x00\xff")
        with (wire.serve(dispatch) as port,
              closing(HTTPConnection("127.0.0.1", port, timeout=4)) as client):
            client.request("GET", OBJECT, headers={"X-Hum-Request": "opaque"})
            with client.getresponse() as reply:
                self.assertEqual(reply.status, 200)
                self.assertEqual(reply.getheader("Cache-Control"), "no-store")
                self.assertEqual(reply.getheader("Connection"), "close")
                self.assertIsNone(reply.getheader("Access-Control-Allow-Origin"))
                self.assertEqual(reply.getheader("Content-Type"), "application/octet-stream")
                self.assertEqual(reply.read(), b"\x00\xff")
            dispatch.assert_called_once_with("GET", OBJECT, b"opaque")

    def test_invalid_parameters_fail_before_opening_a_socket(self):
        with patch.object(socket, "socket", side_effect=AssertionError("unexpected socket")):
            for port in (None, True, "123", 0, -1, 65536):
                with self.assertRaises(ValueError):
                    wire.request(port, "GET", OBJECT, b"x")
            for method, path in (("get", OBJECT), ("HEAD", OBJECT), ("GET", UPLOAD.upper()),
                                 ("DELETE", UPLOAD), ("PUT", OBJECT), ("POST", UPLOAD),
                                 ("GET", OBJECT[:-1]), ("GET", OBJECT + "?a=b"),
                                 ("GET", OBJECT + "\n"), ("GET", "//v1/dashboard"),
                                 ("POST", "http://127.0.0.1/v1/changes"),
                                 ("GET", b"/v1/dashboard"), (None, OBJECT)):
                with self.assertRaises(ValueError):
                    wire.request(123, method, path, b"x")
            for token in (b"", b"a\r\nb", b" x", b"x ", b"x\t", b"\xff", b"\x00", b"x" * 8193):
                with self.assertRaises(ValueError):
                    wire.request(123, "GET", OBJECT, token)
            for data in (b"x" * (MAXIMUM + 1), "x", bytearray(b"x"), None):
                with self.assertRaises(ValueError):
                    wire.request(123, "PUT", UPLOAD, data)

    def test_raw_invalid_frames_do_not_reach_dispatch(self):
        dispatch = Mock(return_value=b"")
        with wire.serve(dispatch) as port:
            host = f"Host: 127.0.0.1:{port}\r\n".encode()
            get = b"X-Hum-Request: opaque\r\n\r\n"
            post = BINARY + b"1\r\n\r\nx"
            cases = [
                GET + get, GET + b"Host: localhost\r\n" + get,
                GET + host + host.lower() + get, GET + host + b"\r\n",
                GET + host + b"X-Hum-Request: " + b"x" * 8193 + b"\r\n\r\n",
                GET + host + b"X-Hum-Request: old\r\n" + get,
                GET + host + b"Content-Length: 0\r\n" + get,
                GET + host + b"Content-Length: 1\r\n" + get + b"x",
                GET + host + b"X-Hum-Request: x\r\n folded\r\n\r\n",
                POST + host + b"Content-Length: 1\r\n\r\nx",
                POST + host + b"Content-Type: text/plain\r\nContent-Length: 1\r\n\r\nx",
                POST + host + b"X-Hum-Request: token\r\n" + post,
                POST + host + b"content-length: 1\r\n" + post,
                POST + host + b"Content-Length : 1\r\n" + post,
                POST + host + b"Transfer-Encoding: chunked\r\n" + post,
                POST + host + b"Expect: 100-continue\r\n" + post,
                POST + host + b"Origin: null\r\n" + post,
                GET + host + b"Sec-Fetch-Site: cross-site\r\n" + get,
                GET + host + b"Cookie: token\r\n" + get,
                b"OPTIONS /v1/dashboard HTTP/1.1\r\n" + host + get,
                b"GET //v1/dashboard HTTP/1.1\r\n" + host + get,
                b"GET /v1/dashboard?token HTTP/1.1\r\n" + host + get,
                b"GET /v1/dashboard HTTP/1.0\r\n" + host + get,
                b"GET /v1/dashboard HTTP/1.1\n" + host + get,
            ]
            for length in (b"-1", b"+1", b"01", b"1, 1", b"2", b"2097169", b"9" * 5000):
                cases.append(POST + host + BINARY + length + b"\r\n\r\nx")
            for index, data in enumerate(cases):
                with self.subTest(case=index):
                    self.assertTrue(raw(port, data).startswith(b"HTTP/1.1 400 "))
            dispatch.assert_not_called()

    def test_generic_errors_only_in_replies_exceptions_and_logs(self):
        logs = StringIO()
        secret = "invented-private-marker"
        dispatch = Mock()
        with redirect_stdout(logs), redirect_stderr(logs), wire.serve(dispatch) as port:
            data = POST + f"Host: 127.0.0.1:{port}\r\n".encode() + BINARY + b"1\r\n\r\nx"
            for error, expected, status in ((ValueError, ValueError, 400),
                                            (PermissionError, PermissionError, 403),
                                            (OSError, OSError, 503),
                                            (RuntimeError, OSError, 503)):
                dispatch.side_effect = error(secret)
                reply = raw(port, data)
                self.assertTrue(reply.startswith(f"HTTP/1.1 {status} ".encode()))
                self.assertNotIn(secret.encode(), reply)
                self.assertEqual(reply.partition(b"\r\n\r\n")[2], b"")
                with self.assertRaises(expected) as caught:
                    wire.request(port, "GET", OBJECT, secret.encode())
                self.assertNotIn(secret, str(caught.exception))
            dispatch.side_effect = None
            for invalid in (b"x" * (MAXIMUM + 1), secret, None):
                dispatch.return_value = invalid
                with self.assertRaisesRegex(OSError, "^Lab service unavailable$"):
                    wire.request(port, "GET", OBJECT, b"x")
        self.assertEqual(logs.getvalue(), "")

    def test_incomplete_request_times_out_and_listener_closes_on_error(self):
        dispatch = Mock(return_value=b"done")
        with self.assertRaisesRegex(RuntimeError, "stop"):
            with wire.serve(dispatch) as port:
                with (patch.object(wire, "_IO_SECONDS", 0.2),
                      socket.create_connection(("127.0.0.1", port), timeout=4) as peer):
                    peer.sendall(GET)
                    with peer.makefile("rb") as stream:
                        self.assertTrue(stream.readline().startswith(b"HTTP/1.1 503 "))
                dispatch.assert_not_called()
                self.assertEqual(wire.request(port, "GET", OBJECT, b"x"), b"done")
                raise RuntimeError("stop")
        with self.assertRaisesRegex(OSError, "^Lab service unavailable$"):
            wire.request(port, "GET", OBJECT, b"x")

    def test_client_refuses_redirects_and_ambiguous_or_truncated_replies(self):
        def respond(handler):
            wire._receive(handler.request, handler.server.server_address[1])
            handler.request.sendall(reply)

        head = (b"HTTP/1.1 200 OK\r\nConnection: close\r\nCache-Control: no-store\r\n"
                b"X-Content-Type-Options: nosniff\r\n" + BINARY)
        with patch.object(wire._Handler, "handle", respond), wire.serve(Mock()) as port:
            for reply in (b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1/\r\n\r\n",
                          head + b"1\r\nContent-Length: 1\r\n\r\nx",
                          head + b"1\r\nTransfer-Encoding: chunked\r\n\r\nx",
                          head + b"2097169\r\n\r\n",
                          head + b"2\r\n\r\nx"):
                with self.assertRaisesRegex(OSError, "^Lab service unavailable$"):
                    wire.request(port, "GET", OBJECT, b"opaque")
