#!/usr/bin/env python3
"""Send a signed request to the Kolibree gruware firmware catalog.

The catalog needs three things:

  * the app client credential, which is public in docs/unity-asset-recovery.md,
  * an account token in ``x-access-token``,
  * a signature over the exact absolute URL.

This tool computes the signature, sends the request and prints the status and
body. It never prints the token. It does not download a package, connect to a
brush or flash anything.

Usage::

    KOLIBREE_ACCESS_TOKEN=... python -B tools/request_gruware.py
    KOLIBREE_ACCESS_TOKEN=... python -B tools/request_gruware.py --serial SERIAL --candidates
    python -B tools/request_gruware.py --self-test

The token comes from ``KOLIBREE_ACCESS_TOKEN`` or from the first line of the
file named by ``--token-file``. A serial is an identifier. Pass it at the call
site; do not commit it.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CLIENT_ID = "SWNta3JHcjJJcDZZS1pCeXB1TmMxYnA0ekxyNnNiR3hwbjNabm5JT0JFMA=="
CLIENT_SECRET = "8CIuV7M0UykkDApYAM1Sdxxd7k6YOet3Jn7ZZLbw8r3PXMVqai1-zt9gLtVUjdVRO78TWjzB13smW7s-SgSNAg"

BASE_URL = "https://api.p.kolibree.com/v3/gruware/"
DEFAULT_URL = BASE_URL + "?model=he1&hardware=3.2"

# Known-good pair from the Unity asset catalog, used to check the signing code.
SELF_TEST_URL = "https://api.p.kolibree.com/v1/assetbundle/?os_device=IOS&loader_version=3.0.3"
SELF_TEST_SIG = "zZdKVcmJHe4UZniuSz9IbdsrcKNC/DvQar80bEKU0VU="

FIRMWARE = "2.0.18"


def sign(url: str, secret: str = CLIENT_SECRET) -> str:
    """Return base64(HMAC-SHA256(secret, exact absolute URL))."""
    digest = hmac.new(secret.encode(), url.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def catalog_url(**params: str) -> str:
    return BASE_URL + "?" + urllib.parse.urlencode(params)


def candidate_urls(serial: str | None) -> list[tuple[str, str]]:
    """Return (label, url) pairs in the order worth trying."""
    candidates = [
        ("no query: ask the server which inputs it wants", BASE_URL),
        ("two inputs, names used in the first probe", DEFAULT_URL),
        ("two inputs, hardwareVersion spelling", catalog_url(model="he1", hardwareVersion="3.2")),
        ("v2 route, two inputs", "https://api.p.kolibree.com/v2/gruware/?model=he1&hardware=3.2"),
    ]
    if serial:
        candidates += [
            (
                "four inputs, serial and fw_version",
                catalog_url(model="he1", hardware="3.2", serial=serial, fw_version=FIRMWARE),
            ),
            (
                "four inputs, serialNumber and firmwareVersion",
                catalog_url(
                    model="he1",
                    hardwareVersion="3.2",
                    serialNumber=serial,
                    firmwareVersion=FIRMWARE,
                ),
            ),
            (
                "four inputs, serial and firmware",
                catalog_url(model="he1", hardware="3.2", serial=serial, firmware=FIRMWARE),
            ),
        ]
    return candidates


def send(url: str, token: str, timeout: float) -> tuple[int, dict[str, str], bytes]:
    request = urllib.request.Request(
        url,
        headers={
            "x-client-id": CLIENT_ID,
            "x-client-sig": sign(url),
            "x-access-token": token,
            "Accept": "application/json",
            "User-Agent": "okhttp/4.12.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        headers = dict(error.headers) if error.headers else {}
        return error.code, headers, error.read()


def read_token(args: argparse.Namespace) -> str:
    if args.token_file:
        return Path(args.token_file).read_text(encoding="utf-8").splitlines()[0].strip()
    return os.environ.get("KOLIBREE_ACCESS_TOKEN", "").strip()


def save_record(
    directory: str,
    index: int,
    url: str,
    status: int,
    headers: dict[str, str],
    body: bytes,
) -> Path:
    text = body.decode("utf-8", "replace")
    try:
        parsed: object = json.loads(text)
    except json.JSONDecodeError:
        parsed = text
    record = {
        "url": url,
        "status": status,
        "headers": headers,
        "body": parsed,
    }
    path = Path(directory) / f"gruware-{index:02d}-{status}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", action="append", help="exact URL to sign and send; repeatable")
    parser.add_argument("--serial", help="handle serial for the four-input variants; not stored")
    parser.add_argument("--candidates", action="store_true", help="send the documented candidate forms")
    parser.add_argument("--token-file", help="file whose first line holds the account token")
    parser.add_argument("--save", metavar="DIR", help="write each answer, without the token, to DIR")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--self-test", action="store_true", help="check the signing code and exit")
    args = parser.parse_args()

    if sign(SELF_TEST_URL) != SELF_TEST_SIG:
        print("signing code does not match the known vector", file=sys.stderr)
        return 2
    if args.self_test:
        print(f"ok: {SELF_TEST_URL}\n    -> {SELF_TEST_SIG}")
        return 0

    token = read_token(args)
    if not token:
        print("set KOLIBREE_ACCESS_TOKEN or pass --token-file", file=sys.stderr)
        return 2

    if args.url:
        targets = [(f"given URL {index + 1}", url) for index, url in enumerate(args.url)]
    elif args.candidates:
        targets = candidate_urls(args.serial)
    else:
        targets = [("default two-input request", DEFAULT_URL)]

    failures = 0
    for index, (label, url) in enumerate(targets, start=1):
        print(f"\n[{index}/{len(targets)}] {label}\n{url}")
        try:
            status, headers, body = send(url, token, args.timeout)
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            print(f"  request failed: {error}")
            failures += 1
            continue
        text = body.decode("utf-8", "replace").strip()
        print(f"  HTTP {status}")
        if text:
            print("  " + text.replace("\n", "\n  ")[:4000])
        if args.save:
            path = save_record(args.save, index, url, status, headers, body)
            print(f"  saved {path}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
