"""Count selected CONNECT attempts from a disposable guest. Never forward traffic."""

import argparse
from collections import Counter
import json
from socketserver import StreamRequestHandler, TCPServer
import time


def category(line):
    """Allow only fixed categories in output, even for unexpected input."""
    parts = line.rstrip(b"\r\n").split()
    if len(parts) != 3 or parts[0] != b"CONNECT" or parts[2] not in (b"HTTP/1.0", b"HTTP/1.1"):
        return "other"
    target = parts[1].lower()
    if target == b"control.invalid:443":
        return "control"
    if target == b"api.p.kolibree.com:443":
        return "api"
    return "other_connect"


class Reject(StreamRequestHandler):
    timeout = 2
    rbufsize = 0

    def handle(self):
        try:
            line = self.rfile.readline(512)
            if not line:
                return
            self.server.observe(category(line) if line.endswith(b"\n") else "other")
            self.wfile.write(b"HTTP/1.1 502 Local test\r\nConnection: close\r\nContent-Length: 0\r\n\r\n")
        except OSError:
            return


class Observer(TCPServer):
    def __init__(self, port):
        self.counts = Counter()
        self.start = time.monotonic()
        super().__init__(("127.0.0.1", port), Reject)

    def observe(self, result):
        self.counts[result] += 1
        print(json.dumps({"elapsed_s": round(time.monotonic() - self.start, 2),
                          "counts": dict(self.counts)}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18865)
    args = parser.parse_args()
    with Observer(args.port) as server:
        print("Listening on loopback port", server.server_address[1], flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
