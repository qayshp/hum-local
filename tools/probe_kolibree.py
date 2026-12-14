"""Sign and send one Kolibree API request without printing the credential.

The client signature covers the exact absolute URL, including the scheme, the
trailing slash and the query string in its order. Read the app pair from
KOLIBREE_CLIENT_ID and KOLIBREE_CLIENT_SECRET. Use --anonymous for the
unsigned request, which tells a route that needs no credential from one that
does.

    python -B tools/probe_kolibree.py --self-test
    KOLIBREE_CLIENT_ID=... KOLIBREE_CLIENT_SECRET=... \
        python -B tools/probe_kolibree.py "https://api.p.kolibree.com/v1/firmware/?fw=2.0.18&model=kltb003"

The pair is never printed, written or recorded. --save keeps the status,
headers and body of one request so a link can be recorded before it expires.
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

# Two signatures recorded from requests the production pair received HTTP 200 for.
SELF_TESTS = (
    ("https://api.p.kolibree.com/v1/assetbundle/?os_device=ANDROID&loader_version=3.0.3",
     "J49OTVUy9tW8Uhc1SDd9+gzCzyD7Lubwljfq64H5ezM="),
    ("https://api.p.kolibree.com/v1/assetbundle/?os_device=IOS&loader_version=3.0.3",
     "zZdKVcmJHe4UZniuSz9IbdsrcKNC/DvQar80bEKU0VU="),
)
AGENT = "okhttp/4.12.0"


def signature(url, secret):
    """Base64 HMAC-SHA256 over the exact URL."""
    return base64.b64encode(
        hmac.new(secret.encode("utf-8"), url.encode("utf-8"), hashlib.sha256).digest()
    ).decode("ascii")


def headers(url, client_id, secret, extra):
    merged = {"Accept": "application/json", "User-Agent": AGENT}
    if client_id and secret:
        merged["x-client-id"] = client_id
        merged["x-client-sig"] = signature(url, secret)
    merged.update(extra)
    return merged


def send(url, request_headers, timeout):
    request = urllib.request.Request(url, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return answer.status, dict(answer.headers), answer.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def describe(body):
    """Return the error code and message of a JSON answer, or the first bytes of another."""
    text = body.decode("utf-8", "replace")
    try:
        record = json.loads(text)
    except ValueError:
        return text[:200]
    if not isinstance(record, dict):
        return text[:200]
    code = record.get("internal_error_code")
    message = record.get("message") or record.get("display_message") or ""
    if code is None:
        return text[:400]
    return f"E{code}: {message}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", help="exact URL, signed as written")
    parser.add_argument("--header", action="append", default=[], metavar="NAME:VALUE",
                        help="extra header, repeatable")
    parser.add_argument("--anonymous", action="store_true", help="send without the client pair")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--save", type=Path, help="directory for one JSON record of the answer")
    parser.add_argument("--self-test", action="store_true", help="check the signing code only")
    args = parser.parse_args()

    client_id = os.environ.get("KOLIBREE_CLIENT_ID", "")
    secret = os.environ.get("KOLIBREE_CLIENT_SECRET", "")

    if args.self_test:
        if not secret:
            parser.error("KOLIBREE_CLIENT_SECRET is needed for the self test")
        failed = 0
        for url, expected in SELF_TESTS:
            got = signature(url, secret)
            same = got == expected
            failed += not same
            print(f"{'match' if same else 'DIFFERENT'}  {url}")
        if failed:
            sys.exit("The signing code or the secret differs from the recorded vectors")
        return

    if not args.url:
        parser.error("give a URL, or --self-test")
    if not args.anonymous and not (client_id and secret):
        parser.error("set KOLIBREE_CLIENT_ID and KOLIBREE_CLIENT_SECRET, or pass --anonymous")

    extra = {}
    for item in args.header:
        name, _, value = item.partition(":")
        extra[name.strip()] = value.strip()

    sent = headers(args.url, "" if args.anonymous else client_id, "" if args.anonymous else secret, extra)
    status, answer_headers, body = send(args.url, sent, args.timeout)

    print(f"{status}  {describe(body)}")
    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^A-Za-z0-9]+", "-", args.url.split("://", 1)[-1])[:80].strip("-")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        record = {
            "utc": stamp,
            "url": args.url,
            "status": status,
            "headers": {k: v for k, v in answer_headers.items() if k.lower() != "set-cookie"},
            "body": body.decode("utf-8", "replace"),
        }
        path = args.save / f"{stamp}-{slug}.json"
        path.write_text(json.dumps(record, indent=2), encoding="utf8")
        print(f"saved {path}")


if __name__ == "__main__":
    main()
