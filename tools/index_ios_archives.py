"""Index verified iPhone IPAs with optional coverage checks against an ipatool list."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import plistlib
import sys
from zipfile import BadZipFile, ZipFile

from inspect_ios_ipa import main_app_manifest


def stream_digest(stream):
    digest = sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.digest()


def archive_record(path):
    with ZipFile(path) as archive:
        names = [PurePosixPath(entry.filename) for entry in archive.infolist()]
        manifest, app = main_app_manifest(archive, names)
        store = plistlib.loads(archive.read("iTunesMetadata.plist"))
        if str(store["itemId"]) != "1505852279" or "iPhoneOS" not in app["CFBundleSupportedPlatforms"]:
            raise ValueError("unexpected App Store item or platform")
        for store_key, app_key in [
            ("softwareVersionBundleId", "CFBundleIdentifier"),
            ("bundleShortVersionString", "CFBundleShortVersionString"),
            ("bundleVersion", "CFBundleVersion"),
        ]:
            if str(store[store_key]) != str(app[app_key]):
                raise ValueError(f"store and app disagree on {app_key}")

        # Read every file to EOF, which also checks the ZIP CRC. Build a separate,
        # path-sensitive app fingerprint. Apple can personalize SC_Info files
        # even when it delivers identical executable and resource contents.
        app_content = sha256()
        kml = manifest.parent / "Frameworks" / "KLKML.framework"
        kml_resources = sha256()
        kml_count = 0
        previous = None
        for entry in sorted(archive.infolist(), key=lambda e: e.filename):
            if entry.filename == previous:
                raise ValueError("duplicate ZIP member name")
            previous = entry.filename
            if entry.is_dir():
                continue
            with archive.open(entry) as stream:
                member_digest = stream_digest(stream)
            member = PurePosixPath(entry.filename)
            if member.parts[0] == "Payload" and "SC_Info" not in member.parts[:-1]:
                app_content.update(entry.filename.encode("utf-8") + b"\0" + member_digest)
            if member.parent.parent == kml and member.parent.name in ("ConfigFiles", "GRUWeightFiles"):
                relative_name = str(member.relative_to(kml)).encode("utf-8")
                kml_resources.update(relative_name + b"\0" + member_digest)
                kml_count += 1

        with path.open("rb") as stream:
            file_hash = stream_digest(stream).hex()
        return {
            "external_version_id": str(store["softwareVersionExternalIdentifier"]),
            "version": str(app["CFBundleShortVersionString"]),
            "build": str(app["CFBundleVersion"]),
            "minimum_ios": app["MinimumOSVersion"],
            "storefront_id": str(store["s"]),
            "size_bytes": path.stat().st_size,
            "ipa_sha256": file_hash,
            "app_content_sha256": app_content.hexdigest(),
            "kml_resource_count": kml_count,
            "kml_resource_sha256": kml_resources.hexdigest() if kml_count else "",
        }


def store_response(path, required_field):
    # ipatool --format json emits one JSON object per line.
    for line in path.read_text().splitlines():
        if line.strip():
            record = json.loads(line)
            if record.get("success") and required_field in record:
                return record
    raise ValueError(f"missing successful store response with {required_field}")


def listed_ids(path):
    record = store_response(path, "externalVersionIdentifiers")
    return {str(value) for value in record["externalVersionIdentifiers"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipas", type=Path, nargs="+")
    parser.add_argument("--listed-ids", type=Path, help="private ipatool JSON list-versions output")
    parser.add_argument("--metadata-dir", type=Path,
                        help="private directory of version-ID.jsonl get-version-metadata responses")
    args = parser.parse_args()
    try:
        rows = sorted((archive_record(path) for path in args.ipas),
                      key=lambda row: int(row["external_version_id"]))
        ids = {row["external_version_id"] for row in rows}
        if len(ids) != len(rows):
            raise ValueError("multiple input archives for the same external ID")
        if args.listed_ids and ids != listed_ids(args.listed_ids):
            raise ValueError("archive IDs differ from the authenticated list")
        if args.metadata_dir:
            for row in rows:
                external_id = row["external_version_id"]
                path = args.metadata_dir / f"version-{external_id}.jsonl"
                record = store_response(path, "externalVersionID")
                if str(record["externalVersionID"]) != external_id or record["displayVersion"] != row["version"]:
                    raise ValueError(f"authenticated version lookup disagrees for {external_id}")
                row["store_metadata_date_utc"] = record["releaseDate"]
    except (OSError, ValueError, KeyError, BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"Could not verify archive inventory: {exc}\n")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
