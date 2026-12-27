"""Small HTTP/1.1 subset for the synthetic lab. One exchange per loopback connection.

The caller authenticates the opaque messages. The port is neither a credential
nor a way to isolate one local user from another. No real records or keys.
"""

from contextlib import contextmanager
import re
import socket
from socketserver import BaseRequestHandler, TCPServer
from threading import Thread
from time import monotonic


_HOST = "127.0.0.1"
_MAX_BODY = 2 * 1024 * 1024 + 16
_MAX_HEAD = 16 * 1024
_IO_SECONDS = 3
_REPLY_SECONDS = 15
_BINARY = "application/octet-stream"
_COMMON = {"connection": "close", "cache-control": "no-store"}
_RESPONSE = {**_COMMON, "content-type": _BINARY, "x-content-type-options": "nosniff"}
_OK = "HTTP/1.1 200 OK"
_BAD = "HTTP/1.1 400 Bad Request"
_DENIED = "HTTP/1.1 403 Forbidden"
_UNAVAILABLE = "HTTP/1.1 503 Service Unavailable"


def _require(condition):
    if not condition:
        raise ValueError("Invalid lab request")


def _route(method, path):
    _require(type(method) is str and type(path) is str)
    if method == "POST":
        _require(path in ("/v1/enroll", "/v1/uploads", "/v1/changes"))
    elif method == "PUT":
        _require(re.fullmatch(r"/v1/uploads/[0-9a-f]{64}", path))
    else:
        _require(method == "GET" and (path == "/v1/dashboard"
                 or re.fullmatch(r"/v1/(uploads|objects)/[0-9a-f]{64}", path)))


def _header_token(data):
    _require(1 <= len(data) <= 8192 and data.isascii() and data.strip() == data
             and data.decode("ascii").isprintable())


def _send(sock, line, fields, data):
    headers = "".join(f"{name}: {value}\r\n" for name, value in fields.items())
    sock.settimeout(_IO_SECONDS)
    sock.sendall(f"{line}\r\n{headers}\r\n".encode("ascii") + data)


def _read(sock, size, deadline):
    # A peer trickling bytes cannot extend the overall read deadline.
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError
    sock.settimeout(remaining)
    chunk = sock.recv(size)
    _require(chunk)
    return chunk


def _head(sock, deadline):
    # Parse the original request target and reject duplicates and folding before
    # a general purpose HTTP parser can normalize or combine them.
    data = bytearray()
    while b"\r\n\r\n" not in data:
        _require(len(data) < _MAX_HEAD)
        data.extend(_read(sock, _MAX_HEAD - len(data), deadline))
    head, _, start = data.partition(b"\r\n\r\n")
    line, *rows = head.decode("ascii").split("\r\n")
    fields = {}
    for row in rows:
        name, separator, value = row.partition(": ")
        name = name.lower()
        _require(separator and name not in fields)
        fields[name] = value
    return line, fields, start


def _body(sock, data, length, deadline):
    _require(re.fullmatch(r"0|[1-9][0-9]{0,6}", length))
    size = int(length)
    _require(len(data) <= size <= _MAX_BODY)
    while len(data) < size:
        data.extend(_read(sock, size - len(data), deadline))
    return bytes(data)


def _receive(sock, port):
    deadline = monotonic() + _IO_SECONDS
    line, fields, start = _head(sock, deadline)
    method, path, version = line.split(" ")
    _route(method, path)
    _require(version == "HTTP/1.1" and fields.pop("host", "") == f"{_HOST}:{port}")
    # Allow only this lab's headers and the default encoding of http.client.
    # This also excludes Origin, browser fetch metadata, cookies and upgrades.
    _require(fields.pop("accept-encoding", "identity") == "identity")
    for name, value in _COMMON.items():
        _require(fields.pop(name, value) == value)
    if method == "GET":
        token = fields.pop("x-hum-request", "").encode("ascii")
        _require(not fields and not start)
        _header_token(token)
        return method, path, token
    length = fields.pop("content-length", "")
    _require(fields == {"content-type": _BINARY})
    return method, path, _body(sock, start, length, deadline)


class _Handler(BaseRequestHandler):
    def handle(self):
        data = b""
        try:
            args = _receive(self.request, self.server.server_address[1])
            result = self.server.dispatch(*args)
            if type(result) is not bytes or len(result) > _MAX_BODY:
                raise OSError
            line, data = _OK, result
        except ValueError:
            line = _BAD
        except PermissionError:
            line = _DENIED
        except Exception:
            line = _UNAVAILABLE
        _send(self.request, line, {**_RESPONSE, "content-length": len(data)}, data)


class _Server(TCPServer):
    address_family = socket.AF_INET

    def verify_request(self, request, client_address):
        return client_address[0] == _HOST

    def handle_error(self, request, client_address):
        # Never send a disconnected peer's request or a traceback to stderr.
        pass


@contextmanager
def serve(dispatch):
    """Run a single worker until context exit. The callback must return or raise."""
    _require(callable(dispatch))
    try:
        server = _Server((_HOST, 0), _Handler)
    except OSError:
        raise OSError("Lab listener unavailable") from None
    with server:
        server.dispatch = dispatch
        worker = Thread(target=server.serve_forever, args=(0.05,))
        worker.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            worker.join()


def request(port: int, method: str, path: str, body: bytes) -> bytes:
    """Contact only the numeric loopback address, without proxies or redirects."""
    _require(type(port) is int and 1 <= port <= 65535)
    _route(method, path)
    _require(type(body) is bytes and len(body) <= _MAX_BODY)
    fields = {**_COMMON, "host": f"{_HOST}:{port}"}
    if method == "GET":
        _header_token(body)
        fields["x-hum-request"] = body.decode("ascii")
        body = b""
    else:
        fields.update({"content-type": _BINARY, "content-length": str(len(body))})
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(_IO_SECONDS)
            sock.connect((_HOST, port))
            _send(sock, f"{method} {path} HTTP/1.1", fields, body)
            deadline = monotonic() + _REPLY_SECONDS
            line, headers, start = _head(sock, deadline)
            length = headers.pop("content-length", "")
            _require(headers == _RESPONSE and line in (_OK, _BAD, _DENIED, _UNAVAILABLE))
            result = _body(sock, start, length, deadline)
            _require(line == _OK or not result)
    except (OSError, ValueError):
        raise OSError("Lab service unavailable") from None
    if line == _DENIED:
        raise PermissionError("Lab access denied")
    if line == _BAD:
        raise ValueError("Invalid lab request")
    if line == _UNAVAILABLE:
        raise OSError("Lab service unavailable")
    return result
