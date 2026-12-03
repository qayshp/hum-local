"""Summarize bundle metadata in an owner-supplied Colgate Connect IPA."""

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import plistlib
from zipfile import BadZipFile, ZipFile


def main_app_manifest(package, names):
    manifests = [
        name for name in names
        if len(name.parts) == 3 and name.parts[0] == "Payload"
        and name.parent.suffix == ".app" and name.name == "Info.plist"
    ]
    if len(manifests) != 1:
        raise ValueError("Expected one top-level Payload/*.app/Info.plist")
    manifest = manifests[0]
    if package.getinfo(str(manifest)).file_size > 4 * 1024 * 1024:
        raise ValueError("Unexpectedly large Info.plist")
    info = plistlib.loads(package.read(str(manifest)))
    if info.get("CFBundleIdentifier") != "com.colgate.hum":
        raise ValueError("Expected the adult com.colgate.hum bundle")
    return manifest, info


def inspect_ipa(path):
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)

    with ZipFile(path) as package:
        names = [PurePosixPath(item.filename) for item in package.infolist()]
        manifest, info = main_app_manifest(package, names)

        # Archive filenames can identify candidate frameworks and model resources.
        # Some zips contain no directory entries, so inspect every path component.
        bundled_components = set()
        for name in names:
            if name.is_relative_to(manifest.parent):
                for part in name.relative_to(manifest.parent).parts:
                    if part.endswith((".framework", ".appex", ".mlmodelc", ".mlmodel",
                                      ".onnx", ".tflite", ".momd", ".mlpackage")):
                        bundled_components.add(part)

        return {
            "sha256": digest.hexdigest(),
            "size_bytes": path.stat().st_size,
            "bundle_id": info["CFBundleIdentifier"],
            "version": info.get("CFBundleShortVersionString"),
            "build": info.get("CFBundleVersion"),
            "minimum_ios": info.get("MinimumOSVersion"),
            "background_modes": info.get("UIBackgroundModes", []),
            "declared_usage_keys": sorted(
                key for key in info if key.startswith(("NSBluetooth", "NSHealth"))
            ),
            "bundled_component_names": sorted(bundled_components),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        print(json.dumps([inspect_ipa(path) for path in args.ipa], indent=2))
    except (OSError, ValueError, BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"Could not inventory IPA: {exc}\n")


if __name__ == "__main__":
    main()
