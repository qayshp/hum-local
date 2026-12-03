"""Inventory packaged Android brushing-model resources by their original bytes.

Group archive forms that contain exactly the same resources. Each resource row
records the IDs of its asset sets. The trusted archive inventory binds each base
APK's digest to a prior publisher-signature check.
"""

import argparse
from collections import defaultdict
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile


INVENTORY = Path(__file__).resolve().parents[1] / "evidence" / "android-archives.json"
RESOURCE_PREFIXES = ("gru_data_", "kpi_angles_", "kpi_speed_", "zone_validator_")


def model_assets(base):
    assets = {}
    with ZipFile(base) as apk:
        for entry in apk.infolist():
            directory, _, name = entry.filename.rpartition("/")
            if directory != "res/raw" or not name.startswith(RESOURCE_PREFIXES):
                continue
            if entry.filename in assets:
                raise ValueError(f"Duplicate APK resource {entry.filename}")
            with apk.open(entry) as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            assets[entry.filename] = (entry.file_size, digest)
    return tuple((name, *assets[name]) for name in sorted(assets))


def archive_assets(path, record, package):
    format_name = record["format"]
    if format_name not in ("APK", "XAPK"):
        raise ValueError(f"Unexpected archive format {format_name}")
    base_name = "base.apk" if format_name == "APK" else f"{package}.apk"
    base_entries = [item for item in record["apks"] if item["name"] == base_name]
    if len(base_entries) != 1:
        raise ValueError(f"Expected one base record for {base_name}")
    base_digest = base_entries[0]["sha256"]
    with path.open("rb") as source:
        if source.seek(0, 2) != record["bytes"]:
            raise ValueError("Archive length differs from the signed archive inventory")
        source.seek(0)
        archive_digest = file_digest(source, "sha256").hexdigest()
        if archive_digest != record["sha256"]:
            raise ValueError("Archive SHA-256 differs from the signed archive inventory")
        if format_name == "APK":
            if archive_digest != base_digest:
                raise ValueError("Base APK SHA-256 differs from the signed archive inventory")
            return model_assets(source)
        with ZipFile(source) as outer:
            base_members = [entry for entry in outer.infolist() if entry.filename == base_name]
            if len(base_members) != 1:
                raise ValueError(f"Expected one {base_name} in the XAPK")
            base = outer.read(base_members[0])
        if sha256(base).hexdigest() != base_digest:
            raise ValueError("Base APK SHA-256 differs from the signed archive inventory")
        return model_assets(BytesIO(base))


def inventory(directory, reference):
    package = reference["package"]
    sets = defaultdict(list)
    for record in sorted(reference["archives"], key=lambda item: (item["version_code"], item["file"])):
        path = directory / record["file"]
        try:
            assets = archive_assets(path, record, package)
        except (ValueError, KeyError, OSError, BadZipFile) as error:
            raise ValueError(f"{path.name}: {error}") from error
        sets[assets].append({field: record[field] for field in ("version", "version_code", "format", "file")})

    catalog = defaultdict(list)
    asset_sets = []
    for number, (assets, archives) in enumerate(sets.items(), start=1):
        asset_sets.append({"id": number, "archives": archives})
        for asset in assets:
            catalog[asset].append(number)
    return {
        "schema_version": 1,
        "package": package,
        "archive_inventory": INVENTORY.name,
        "signer_sha256": reference["signer_sha256"],
        "raw_resource_prefixes": RESOURCE_PREFIXES,
        "asset_sets": asset_sets,
        "assets": [{"name": name, "bytes": size, "sha256": digest, "asset_sets": catalog[(name, size, digest)]}
                   for name, size, digest in sorted(catalog)],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, help="directory containing the verified APK and XAPK files")
    parser.add_argument("--json", type=Path, required=True, help="output inventory path")
    args = parser.parse_args(argv)
    try:
        reference = json.loads(INVENTORY.read_text(encoding="utf-8"))
        sources = {(args.archives / record["file"]).resolve() for record in reference["archives"]}
        sources.add(INVENTORY.resolve())
        if args.json.resolve() in sources:
            raise ValueError("Choose an output path separate from the input inventory and APK/XAPK archives")
        result = inventory(args.archives, reference)
        args.json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, f"Model inventory failed: {error}\n")
    print(f"Inventoried {len(reference['archives'])} archives in {len(result['asset_sets'])} asset sets.")


if __name__ == "__main__":
    main()
