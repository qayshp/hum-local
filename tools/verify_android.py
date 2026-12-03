"""Verify an archived Colgate Connect Android release against the study inventory."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile


INVENTORY = Path(__file__).resolve().parents[1] / "evidence" / "android-archives.json"
SIGNER = "2c94993d1e6d34efdc90fcfee6b45b7530d1023b15388385682fdd7d7cab0019"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*command):
    return subprocess.check_output(command, text=True, encoding="utf-8", errors="replace")


def verify_apk(path, java, sdk, version, code, stamp):
    result = run(java, "-jar", sdk / "lib" / "apksigner.jar", "verify",
                 "--verbose", "--print-certs", path)
    expected = [
        "Number of signers: 1",
        f"Signer #1 certificate SHA-256 digest: {SIGNER}",
    ]
    if stamp:
        expected.extend(["Verified for SourceStamp: true",
                         f"Source Stamp Signer certificate SHA-256 digest: {stamp}"])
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
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    record = next((r for r in inventory["archives"] if r["sha256"] == digest), None)
    if record is None:
        parser.error(f"Archive SHA-256 is outside the recorded downloads: {digest}")
    version, code = record["version"], record["version_code"]
    expected = {a["name"]: a for a in record["apks"]}
    with tempfile.TemporaryDirectory() as temp:
        candidates = [args.archive]
        if record["format"] == "XAPK":
            candidates = []
            with zipfile.ZipFile(args.archive) as archive:
                for entry in archive.infolist():
                    if entry.filename.endswith(".apk"):
                        path = Path(temp) / Path(entry.filename).name
                        with archive.open(entry) as source, path.open("xb") as dest:
                            shutil.copyfileobj(source, dest)
                        candidates.append(path)
        if len(candidates) != len(expected):
            raise ValueError(f"Expected {len(expected)} APKs, found {len(candidates)}")
        verified = []
        for path in candidates:
            name = "base.apk" if record["format"] == "APK" else path.name
            member = expected[name]
            info = verify_apk(path, args.java, args.build_tools, version, code, member["source_stamp_sha256"])
            if info["sha256"] != member["sha256"]:
                raise ValueError(f"Unexpected component SHA-256 in {name}")
            verified.append(info)
    stamps = {a["source_stamp_sha256"] for a in expected.values()}
    print(json.dumps({"version": version, "archive_sha256": digest, "signer_sha256": SIGNER,
                      "source_stamp_sha256": stamps.pop() if len(stamps) == 1 else None,
                      "verified_apks": verified}, indent=2))


if __name__ == "__main__":
    main()
