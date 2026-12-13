#!/usr/bin/env python3
"""Build the public preservation package for the 12 recovered Unity bundles.

The package follows the layout in docs/unity-asset-recovery.md:
README.md, manifest.json, SHA256SUMS, android/ (6 files), ios/ (6 files).

Every source file is checked against evidence/unity-asset-bundles.json before
it is copied. The ZIP uses fixed timestamps and a sorted file order, so the
same input gives the same archive.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "private" / "colgate-unity-assets"
EVIDENCE = ROOT / "evidence" / "unity-asset-bundles.json"
NAME = "colgate-unity-assets-2026-12-13"
DIST = ROOT / "dist"
STAGE = DIST / NAME
ARCHIVE = DIST / f"{NAME}.zip"
FIXED_TIME = (2026, 12, 13, 0, 0, 0)
REPO = "https://github.com/qayshp/hum-local"

README = """# Colgate Connect Unity game bundles

Recovered on 2026-12-13 from the live production asset catalog of Colgate
Connect, loader version 3.0.3. These are the separately downloaded Unity
AssetBundles for the three in-app games: GoPirate 2.5, Rabbids 2.7 and
Archaeology 2.3. They are not inside the Android APK or the iOS IPA; the app
downloads them at run time.

The set holds 12 files and {total:,} bytes: six bundles for Android and six
for iOS. Every file starts with `UnityFS\\0` and is a Unity 5.x AssetBundle.
UnityPy 1.25.4 parsed them and counted the objects in `manifest.json`.

Colgate retired the app. This package is a research and preservation copy. It
is not a redistribution license; see "Rights and limits" below.

## Contents

```text
{name}/
  README.md          this file
  manifest.json      the recovery evidence record
  SHA256SUMS         SHA-256 of every other file in this package
  android/           six Android bundles
  ios/               six iOS bundles
```

`manifest.json` is a copy of `evidence/unity-asset-bundles.json` from the
repository. It holds the exact catalog requests, the response bodies, the
source URL, byte length, SHA-256 and parsed object count for each bundle.

## Files and checksums

Sizes are bytes. The SHA-256 is over the exact downloaded file.

| File | Game | Version | Bytes | SHA-256 |
| --- | --- | --- | ---: | --- |
{rows}

## Source

The catalog is `GET https://api.p.kolibree.com/v1/assetbundle/`, with
`loader_version=3.0.3` and `os_device=ANDROID` or `os_device=IOS`. Each
response gives a `scenes_url` and a `projectassets_url` on CloudFront. The
bundle objects are public and need no client header.

{sources}

## Verify

```sh
sha256sum -c SHA256SUMS              # Linux
shasum -a 256 -c SHA256SUMS          # macOS
```

Check the Unity header in every bundle. A correct file prints nothing:

```sh
for f in android/* ios/*; do
  [ "$(head -c 7 "$f")" = UnityFS ] || echo "bad header: $f"
done
```

## Provenance

- The catalog credential was read from the signed Android 2.17.0 (6825) base
  APK, 78,368,538 bytes, SHA-256
  `402b1702981fc32215f6ab6f3043bc6331bc47c47be1518df7befa922bf6ee7c`.
- The APKPure ARMv7 XAPK for that release is 127,331,375 bytes, SHA-256
  `43687db6cfede06325a6d68a08b120f13d8a82afb7d5415b99687d896889d3aa`.
- The app's `assets/versions.json` declares Loader 3.0.3, Rabbids 2.7,
  GoPirate 2.5 and Archaeology 2.3.
- The catalog answered HTTP 200 for both platforms on 2026-12-13. The exact
  request headers and signatures are in `manifest.json`.

The catalog used an app-level client credential, not an account token. It
does not read user data. The credential appears in `manifest.json` and in the
repository record because the owner chose not to redact this retired app.

## Rights and limits

- The bundles are Colgate's copyrighted content. This package documents
  recovery and preservation. It grants no right to redistribute or to reuse
  the art, audio or code.
- The 12 CDN URLs were live on 2026-12-13. The service may remove them. This
  package and the Internet Archive copy are the durable record.
- The bundles were parsed and counted, not launched. Offline play, the loader
  cache path and a brush test remain unverified.

## Related records

- Recovery record and chronology: {repo}/blob/main/docs/unity-asset-recovery.md
- Evidence file: {repo}/blob/main/evidence/unity-asset-bundles.json
- Android game page: {repo}/blob/main/docs/android-games.md
- iPhone game page: {repo}/blob/main/docs/ios-games.md
"""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_evidence() -> dict:
    with EVIDENCE.open(encoding="utf-8") as handle:
        return json.load(handle)


def bundle_rows(evidence: dict) -> list[tuple[str, dict]]:
    items = []
    for platform in ("ANDROID", "IOS"):
        folder = platform.lower()
        for entry in evidence["bundles"][platform]:
            name = f"{entry['game']}_{entry['bundle']}"
            items.append((f"{folder}/{name}", entry))
    return sorted(items)


def build(evidence: dict) -> None:
    rows = bundle_rows(evidence)
    if len(rows) != 12:
        sys.exit(f"expected 12 bundles in the evidence file, found {len(rows)}")

    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "android").mkdir(parents=True)
    (STAGE / "ios").mkdir(parents=True)

    total = 0
    table = []
    sources = []
    for relative, entry in rows:
        source = SOURCE / relative
        if not source.is_file():
            sys.exit(f"missing source file: {source}")
        size = source.stat().st_size
        digest = sha256(source)
        if size != entry["bytes"]:
            sys.exit(f"size mismatch for {relative}: {size} != {entry['bytes']}")
        if digest != entry["sha256"]:
            sys.exit(f"SHA-256 mismatch for {relative}: {digest}")
        if source.read_bytes()[:7] != b"UnityFS":
            sys.exit(f"missing UnityFS header: {relative}")

        shutil.copyfile(source, STAGE / relative)
        total += size
        game = entry["game"].replace("archaeology", "Archaeology").replace(
            "gopirate", "GoPirate"
        ).replace("rabbids", "Rabbids")
        table.append(
            f"| `{relative}` | {game} | {entry['version']} | "
            f"{size:,} | `{digest}` |"
        )
        sources.append(f"- `{relative}` — {entry['url']}")

    if total != evidence["preservation"]["total_bytes"]:
        sys.exit(f"total mismatch: {total} != {evidence['preservation']['total_bytes']}")

    shutil.copyfile(EVIDENCE, STAGE / "manifest.json")

    readme = README.format(
        total=total,
        name=NAME,
        rows="\n".join(table),
        sources="\n".join(sources),
        repo=REPO,
    )
    (STAGE / "README.md").write_text(readme, encoding="utf-8")

    checksum_lines = []
    for path in sorted(p for p in STAGE.rglob("*") if p.is_file()):
        if path.name == "SHA256SUMS":
            continue
        checksum_lines.append(f"{sha256(path)}  {path.relative_to(STAGE).as_posix()}")
    (STAGE / "SHA256SUMS").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    if ARCHIVE.exists():
        ARCHIVE.unlink()
    files = sorted(p for p in STAGE.rglob("*") if p.is_file())
    with zipfile.ZipFile(ARCHIVE, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in files:
            info = zipfile.ZipInfo(f"{NAME}/{path.relative_to(STAGE).as_posix()}", FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o644 & 0xFFFF) << 16
            archive.writestr(info, path.read_bytes())

    print(f"staged {len(files)} files, {total:,} bytes in {STAGE.relative_to(ROOT)}")
    print(f"archive {ARCHIVE.relative_to(ROOT)}: {ARCHIVE.stat().st_size:,} bytes")
    print(f"archive sha256 {sha256(ARCHIVE)}")
    print(f"checksum lines {len(checksum_lines)}")

    with zipfile.ZipFile(ARCHIVE) as archive:
        bad = archive.testzip()
        if bad:
            sys.exit(f"corrupt ZIP member: {bad}")
        names = sorted(archive.namelist())
        expected = sorted(f"{NAME}/{p.relative_to(STAGE).as_posix()}" for p in files)
        if names != expected:
            sys.exit("ZIP member list does not match the staged files")
    print("zip test ok")


if __name__ == "__main__":
    build(load_evidence())
