"""Verify an archived Colgate Connect Android release against the study inventory."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile


# Keyed by the outer archive's SHA-256. Split-APK hashes and signatures are
# checked on the inner APKs because the XAPK wrapper has no Android signature.
RELEASES = {
    "e7c7feb9d8bb9930d3a674af7755fe91ac12cfbef4059631d52e9311512f6bd3":
        ("2.11.0", "6654", 1),
    "c0661b7ec1b0bc6934ebdcedd61540745f877e3b721d44f3d4264cab5cc0f41e":
        ("2.13.0", "6715", 20),
    "0c8c8524a814031d48f1f75770d77c30ed79854cb03372f90ad7d1ae07f9bd45":
        ("2.27.0", "7002", 4),
}
SIGNER = "2c94993d1e6d34efdc90fcfee6b45b7530d1023b15388385682fdd7d7cab0019"
SOURCE_STAMP = "3257d599a49d2c961a471ca9843f59d341a405884583fc087df4237b733bbd6d"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*command):
    return subprocess.check_output(command, text=True, encoding="utf-8", errors="replace")


def verify_apk(path, java, sdk, version, code):
    result = run(java, "-jar", sdk / "lib" / "apksigner.jar", "verify",
                 "--verbose", "--print-certs", path)
    expected = (
        "Number of signers: 1",
        f"Signer #1 certificate SHA-256 digest: {SIGNER}",
        "Verified for SourceStamp: true",
        f"Source Stamp Signer certificate SHA-256 digest: {SOURCE_STAMP}",
    )
    if any(line not in result.splitlines() for line in expected):
        raise ValueError(f"Unexpected signer or source stamp in {path.name}")
    aapt = sdk / ("aapt2.exe" if (sdk / "aapt2.exe").is_file() else "aapt2")
    package = run(aapt, "dump", "badging", path).splitlines()[0]
    if f"name='com.colgate.hum' versionCode='{code}'" not in package:
        raise ValueError(f"Unexpected package identity in {path.name}")
    if " split='" not in package and f"versionName='{version}'" not in package:
        raise ValueError(f"Unexpected base version in {path.name}")
    return {"name": path.name, "sha256": sha256(path), "package": package}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--build-tools", type=Path, required=True,
                        help="Android SDK build-tools version directory (tested with 35.0.0)")
    parser.add_argument("--java", default="java", help="Java executable")
    args = parser.parse_args()
    digest = sha256(args.archive)
    if digest not in RELEASES:
        parser.error(f"Archive SHA-256 is outside the three recorded downloads: {digest}")
    version, code, expected_count = RELEASES[digest]
    with tempfile.TemporaryDirectory() as temp:
        candidates = [args.archive]
        if expected_count > 1:
            candidates = []
            with zipfile.ZipFile(args.archive) as archive:
                for entry in archive.infolist():
                    if entry.filename.endswith(".apk"):
                        path = Path(temp) / Path(entry.filename).name
                        with archive.open(entry) as source, path.open("xb") as dest:
                            shutil.copyfileobj(source, dest)
                        candidates.append(path)
        if len(candidates) != expected_count:
            raise ValueError(f"Expected {expected_count} APKs, found {len(candidates)}")
        verified = [verify_apk(p, args.java, args.build_tools, version, code) for p in candidates]
    print(json.dumps({"version": version, "archive_sha256": digest, "signer_sha256": SIGNER,
                      "source_stamp_sha256": SOURCE_STAMP, "verified_apks": verified}, indent=2))


if __name__ == "__main__":
    main()
