"""Compare the Python Watch reader with three synthetic Core Data stores on macOS."""

import argparse
from base64 import b64decode
from datetime import date, datetime, timezone
from hashlib import file_digest, sha256
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from hum_local.watch_history import BRUSHING_MODEL_VERSIONS, extract_brushings, read_brushings


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat() if timestamp is not None else None


def expected(version, row):
    fields = row["assignedDate"]
    linked_profile = row["profile"]
    blob = row["jsonData"]
    return {
        "source": "Apple Watch Core Data",
        "model_version": version,
        "row_id": row["primaryKey"],
        "date": iso(row["date"]),
        "created_by_user_at": iso(row["createdByUserAt"]),
        "end_date": iso(row["endDate"]),
        "assigned_date": date(fields["year"], fields["month"], fields["day"]).isoformat() if fields is not None else None,
        "profile_local_id": linked_profile["primaryKey"] if linked_profile is not None else None,
        "profile_remote_id": row["profileRemoteObjectId"],
        "account_remote_id": row["accountRemoteObjectId"],
        "healthkit_uuid": row["healthKitUUID"],
        "reported_duration": row["duration"],
        "reported_goal_duration": row["goalDuration"],
        "reported_timezone_offset": row["timezoneOffset"],
        "saved_payload_bytes": len(b64decode(blob, validate=True)) if blob is not None else None,
        "json_data": {"encoding": "base64", "data": blob} if blob is not None else None,
    }


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def compare(folder, version):
    metadata = json.loads((folder / "native.json").read_text(encoding="utf-8"))
    native = metadata["native"]
    require(metadata["model"] == version == BRUSHING_MODEL_VERSIONS.get(bytes.fromhex(metadata["model_hash"])),
            "Unexpected Watch schema")
    require(metadata["main_only_rows"] == 1 and len(native) == 3, "Expected two WAL-only rows")
    require(all(r["profile"]["remoteObjectId"] != r["profileRemoteObjectId"]
                for r in native if r["profile"] is not None), "Expected different profile IDs")
    rows = sorted((expected(version, row) for row in native), key=lambda row: row["row_id"])
    require({r["saved_payload_bytes"] for r in rows} == {None, 0, 15}, "Expected three BLOB states")

    main = folder / "snapshot.sqlite"
    wal = folder / "snapshot.sqlite-wal"

    def hashes():
        return [sha256(p.read_bytes()).digest() for p in (main, wal)]

    before = hashes()
    alone = folder / "main-alone.sqlite"
    copyfile(main, alone)
    baseline, = [row for row in native if row["key"].endswith("-0")]
    require(list(read_brushings(alone)) == [expected(version, baseline)], "Checkpoint row differs")
    require(list(read_brushings(main)) == rows, "Reader differs from native rows")
    output = folder / "export.jsonl"
    require(extract_brushings(main, output) == 3, "Incomplete Watch export")
    require([json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()] == rows,
            "Export differs from native rows")
    require(hashes() == before and not (folder / "snapshot.sqlite-shm").exists(), "Snapshot changed")


def models(archive):
    manifest = json.loads((ROOT / "evidence/ios-archives.json").read_text(encoding="utf-8"))
    release, = [r for r in manifest["releases"] if (r["version"], r["build"]) == ("2.20.0", "69065")]
    with archive.open("rb") as stream:
        require(file_digest(stream, "sha256").hexdigest() == release["sha256"],
                "Expected the recorded iPhone 2.20.0 (69065) archive")
        with ZipFile(stream) as package:
            for version in (1, 2, 3):
                suffix = f"/WebServicesSDKLite.momd/WebServicesSDKLite_{version}.mom"
                entry, = [i for i in package.infolist() if "/Watch/" in i.filename and i.filename.endswith(suffix)]
                yield version, package.read(entry)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build-only", action="store_true", help="Compile without an IPA")
    mode.add_argument("--ipa", type=Path, help="Owner-supplied archive matching evidence/ios-archives.json")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("Use macOS with the Swift command line tools.")
    with TemporaryDirectory(prefix="hum-watch-trial-") as tmp:
        binary = Path(tmp).resolve() / "watch-fixture"
        subprocess.run(["xcrun", "swiftc", "-warnings-as-errors", HERE / "WatchFixture.swift", "-o", binary],
                       check=True)
        if args.build_only:
            print("Compiled Watch fixture only. No model loaded.")
            return
        for version, model in models(args.ipa):
            folder = binary.parent / str(version)
            folder.mkdir()
            (folder / "Watch.mom").write_bytes(model)
            subprocess.run([binary, str(version)], cwd=folder, check=True)
            compare(folder, version)
            print(f"Watch model {version} matched the reader and export with unchanged input files.")


if __name__ == "__main__":
    main()
