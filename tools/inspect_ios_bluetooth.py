"""Report readable iPhone Bluetooth interfaces in Colgate Connect IPAs (macOS/Xcode)."""

import argparse
import csv
from hashlib import sha256
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import BadZipFile, ZipFile

from inspect_ios_ipa import main_app_manifest


# dyld_info labels local Objective-C method starts even when nm has no globals.
METHOD = re.compile(r"^\s*0x[\dA-Fa-f]+\s+[-+]\[([^ ]+) ([^\]]+)\]$", re.M)
FILE_ACTIONS = ("countFiles", "selectNextFile", "retrieveSelectedFile",
                "eraseSelectedFile", "createFileFromChunks")
RECORD_ACTIONS = ("startRetrievingBrushingSessions", "sendGetNextStoredBrushingCommand",
                  "sendGetNextChunkCommand", "sendGetNextPacketCommand", "sendPopStoredBrushingCommand")
CHARACTERISTICS = (
    "rawDataCharacteristic", "detectionCharacteristic", "streamControlCharacteristic",
    "calibrationDataCharacteristic", "versionsCharacteristic", "parametersCharacteristic",
    "connectionIntervalCharacteristic", "recordsStatusCharacteristic",
    "recordNotificationCharacteristic", "popRecordCharacteristic",
    "fileCommandCharacteristic", "fileDataCharacteristic",
)
NRF_DEVICE_METHODS = ("ping:", "getUptimeWithCompletion:failure:", "getStreakWithCompletion:failure:",
                      "subscribeToStreakEventsWithCompletion:failure:")
CONNECTION_SUPERCLASS = re.compile(
    r"^[\da-fA-F]+\s+0x[\da-fA-F]+ _OBJC_CLASS_\$_(\w+ToothbrushConnection)\n"
    r"\s+isa[^\n]*\n\s+superclass[^\n]*? _OBJC_CLASS_\$_(\w+)", re.M
)
# Common terminal segment of the Android vendor service and characteristic UUIDs.
NODE = "cfb64e5c34e0"


def xcode(*args):
    return subprocess.run(["xcrun", *args], capture_output=True, check=True).stdout.decode(
        "utf-8", errors="replace"
    )


def joined(items):
    return ",".join(items) or "-"


def bluetooth_node(data):
    """Recognize the Android UUID family suffix in common literal representations."""
    node = bytes.fromhex(NODE)
    folded = data.lower()
    return (node in data or node[::-1] in data
            or any(NODE.encode(codec) in folded
                   for codec in ("ascii", "utf-16-le", "utf-16-be")))


def inspect_image(package, member, scratch):
    image = scratch / "image"
    with package.open(str(member)) as source, image.open("wb") as dest:
        shutil.copyfileobj(source, dest)
    architectures = xcode("lipo", "-archs", image).split()
    arch = "arm64" if "arm64" in architectures else architectures[0]
    if len(architectures) > 1:
        single = scratch / "slice"
        xcode("lipo", image, "-thin", arch, "-output", single)
        image = single
    listing = xcode("dyld_info", "-function_starts", "-imports", image)
    methods = {}
    for name, selector in METHOD.findall(listing):
        methods.setdefault(name, set()).add(selector)

    # Earlier packaging can place the protocol classes in a different framework
    # or the main executable. Accept candidates only on actual method evidence.
    if not any("ToothbrushConnection" in name or name in (
        "KLFilesRetrieverService", "KLBLESensorsServiceController", "KLBLEStoredBrushingProtocolV1",
    ) for name in methods):
        return None

    load_commands = xcode("otool", "-l", image)
    encrypted = re.search(
        r"cmd LC_ENCRYPTION_INFO(?:_64)?\s+cmdsize \d+\s+cryptoff (\d+)\s+"
        r"cryptsize (\d+)\s+cryptid (\d+)", load_commands
    )
    data = image.read_bytes()
    if encrypted:
        offset, size, cryptid = map(int, encrypted.groups())
        if offset + size > len(data):
            raise ValueError("Invalid Mach-O encryption range")
        ranges = (data[:offset], data[offset + size:]) if cryptid else (data,)
    else:
        cryptid = None
        ranges = (data,)

    connections = sorted(name for name in methods if name.endswith("ToothbrushConnection"))

    def classes_with(selector):
        return joined(name for name in connections if selector in methods[name])

    record_ops = []
    for protocol in ("KLBLEStoredBrushingProtocolV1", "KLBLEStoredBrushingProtocolV2"):
        found = [action for action in RECORD_ACTIONS if action in methods.get(protocol, ())]
        if found:
            record_ops.append(protocol[-2:] + "=" + joined(found))
    char_roles = set()
    for name, selectors in methods.items():
        if name.endswith(("ToothbrushConnection", "ServiceController")):
            char_roles.update(selectors.intersection(CHARACTERISTICS))

    superclasses = sorted(CONNECTION_SUPERCLASS.findall(xcode("otool", "-oV", image)))
    retriever = methods.get("KLBLEStoredBrushingFileRetriever", set())
    return {
        "image": str(member),
        "arch": arch,
        "cryptid": "absent" if cryptid is None else str(cryptid),
        "transport_slice_sha256": sha256(data).hexdigest(),
        "characteristics": joined(role for role in CHARACTERISTICS if role in char_roles),
        "discovery": classes_with("peripheral:didDiscoverCharacteristicsForService:error:"),
        "record_operations": ";".join(record_ops) or "-",
        "file_operations": joined(op for op in FILE_ACTIONS if op in methods.get("KLFilesRetrieverService", ())),
        "record_connections": classes_with("recordNotificationCharacteristic"),
        "file_connections": classes_with("fileDataCharacteristic"),
        "connection_superclasses": joined(child + "=" + parent for child, parent in superclasses),
        "nrf_device_methods": joined(op for op in NRF_DEVICE_METHODS if op in methods.get("NRFToothbrushConnection", ())),
        "stored_file_initializer": joined(sorted(sel for sel in retriever if sel.startswith("initWithFilesServiceController:"))),
        "stored_file_corruption_check": int("isBrushingCorrupted:" in retriever),
        "stored_file_processing": int("processBrushingFromFile:" in methods.get("KLBLEStoredBrushingFileRetriever", ())),
        "imports_KLKMLStoredBrushingProcessor": int(
            "_OBJC_CLASS_$_KLKMLStoredBrushingProcessor " in listing),
        "literal_android_uuid_node": int(any(bluetooth_node(part) for part in ranges)),
    }


def localized_bluetooth_keys(package, app_dir, names):
    localized = set()
    for path in names:
        if path.name != "InfoPlist.strings" or path.parent.suffix != ".lproj" or path.parent.parent != app_dir:
            continue
        data = package.read(str(path))
        try:
            strings = plistlib.loads(data)
        except plistlib.InvalidFileException:
            xml = subprocess.run(["plutil", "-convert", "xml1", "-o", "-", "--", "-"],
                                 input=data, capture_output=True, check=True).stdout
            strings = plistlib.loads(xml)
        localized.update(key for key in strings if key.startswith("NSBluetooth"))
    return joined(sorted(localized))


def inspect_package(ipa, scratch):
    with ZipFile(ipa) as package:
        names = [PurePosixPath(name) for name in package.namelist()]
        main, app = main_app_manifest(package, names)
        # This is the single public Store metadata field copied into the report.
        external_id = str(plistlib.loads(package.read("iTunesMetadata.plist"))["softwareVersionExternalIdentifier"])
        if not re.fullmatch(r"[0-9]+", external_id):
            raise ValueError("Invalid Store external version ID")
        header = {
            "external_version_id": external_id,
            "version": app["CFBundleShortVersionString"],
            "build": app["CFBundleVersion"],
            "central_background": int("bluetooth-central" in app.get("UIBackgroundModes", ())),
            "manifest_bluetooth_usage": joined(sorted(key for key in app if key.startswith("NSBluetooth"))),
            "localized_bluetooth_usage": localized_bluetooth_keys(package, main.parent, names),
        }

        frameworks = [m for m in names if m.name == "Info.plist" and m.parent.parent == main.parent / "Frameworks"
                      and m.parent.suffix == ".framework"]
        # Check known SDK bundle names first. If no recognized methods are
        # exposed there, check the main app and the remaining direct frameworks.
        primary = [m for m in frameworks if m.parent.name in ("KLToothbrush.framework", "ToothbrushSDK.framework")]
        others = [main] + sorted(set(frameworks) - set(primary))
        for group in (primary, others):
            rows = []
            for manifest in group:
                info = plistlib.loads(package.read(str(manifest)))
                exe = info.get("CFBundleExecutable")
                if not exe:
                    continue
                if exe != PurePosixPath(exe).name or exe in (".", ".."):
                    raise ValueError("Invalid CFBundleExecutable")
                image = inspect_image(package, manifest.parent / exe, scratch)
                if image:
                    rows.append({**header, **image})
            if rows:
                return rows
        raise ValueError("No recognized Bluetooth transport methods in the main app or its direct frameworks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipas", nargs="+", type=Path, help="local iPhone IPA archives")
    args = parser.parse_args()
    rows = []
    identifiers = set()
    with tempfile.TemporaryDirectory(prefix="ios-bluetooth-") as directory:
        for ipa in args.ipas:
            try:
                matched = inspect_package(ipa, Path(directory))
                ident = matched[0]["external_version_id"]
                if ident in identifiers:
                    raise ValueError(f"Duplicate external version ID {ident}")
                identifiers.add(ident)
                rows.extend(matched)
            except (OSError, ValueError, KeyError, BadZipFile, subprocess.CalledProcessError) as error:
                parser.exit(1, f"{ipa.name}: {error}\n")
    rows.sort(key=lambda row: (tuple(map(int, row["version"].split("."))),
                               int(row["build"]), int(row["external_version_id"]), row["image"]))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
