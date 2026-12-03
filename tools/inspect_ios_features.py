"""Inventory selected iPhone app features using Payload manifests, resources and dyld metadata."""

import argparse
import csv
import json
from pathlib import Path, PurePosixPath
import plistlib
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from inspect_ios_ipa import main_app_manifest


# Each label is an observable English localization key, never a runtime feature flag.
TEXT_MARKERS = {
    "guided-angle": "activity.coach.brushing.angles.incisors",
    "guided-speed": "activity.coach.brushing.speed.fast",
    "offline-coverage": "profile.average.coverage.popup.offline",
    "offline-duration": "profile.average.duration.popup.offline",
    "weekly-review": "more-ways-to-earn-points.weekly-review.title",
    "smile-points": "collectMySmiles.button.title",
    "redeem-at-checkout": "shop.checkout.use-smile-points",
    "journal-reminders": "journal.reminders.dental-visit.schedule",
    "whitening-reminders": "whitening.reminders.notification.title",
    "whitening-bonus": "whitening_popUp_pointsEarned_body",
    "pressure-feedback": "pressure-feedback.card.description.some",
    "alexa": "dashboard.amazon-dash.popup.body",
    "data-request": "new-settings.general.admin.get-my-data-title",
    "pair-e1": "pairing.e1.title",
    "pair-e2": "pairing.e2.title",
    "pair-plaqless": "pairing.pql.title",
    "pair-cm1": "pairing.model.m1.subtitle",
    "pulse": "device_details_about_pulseAdopt_label",
    "pulse-series-2": "device_details_about_pulseStar_label",
}

FRAMEWORKS = {
    "KLSDKGuidedBrushing", "KLGuidedBrushing", "KLSDKStats", "KLStats",
    "KLSDKShop", "KLShop", "KLSDKJournal", "KLJournal", "KLSDKWhitening",
    "KLWhitening", "KLSDKNotificationsCenter", "KLNotificationsCenter",
}


def joined(items):
    return ",".join(sorted(set(items))) or "-"


def strings_table(data):
    # Xcode ships binary property lists as well as text .strings files.
    try:
        return plistlib.loads(data)
    except plistlib.InvalidFileException:
        result = subprocess.run(
            ["plutil", "-convert", "json", "-o", "-", "--", "-"],
            input=data, stdout=subprocess.PIPE, check=True,
        )
        return json.loads(result.stdout)


def localized_health(table):
    return joined(label for label, key in [
        ("share", "NSHealthShareUsageDescription"),
        ("update", "NSHealthUpdateUsageDescription"),
    ] if key in table)


def linker_metadata(package, executable, target, flag):
    with package.open(str(executable)) as source, target.open("wb") as output:
        shutil.copyfileobj(source, output)
    return subprocess.check_output(["xcrun", "dyld_info", flag, str(target)])


def watch_brushing_model(package, app, paths):
    versions = [n for n in paths if n.name == "VersionInfo.plist" and n.parts[0] == "Watch"
                and n.parent.name == "WebServicesSDKLite.momd"]
    if not versions:
        return "-", "-"
    version_file, = versions
    version = plistlib.loads(package.read(str(app / version_file)))["NSManagedObjectModel_CurrentVersionName"]
    model_file = app / version_file.parent / (version + ".mom")
    objects = plistlib.loads(package.read(str(model_file)))["$objects"]
    for entry in objects:
        if isinstance(entry, dict) and "NSEntityName" in entry:
            if objects[entry["NSEntityName"].data] == "KLCDBrushing":
                key_refs = objects[entry["NSProperties"].data]["NS.keys"]
                return version, joined(objects[key.data] for key in key_refs)
    return version, "-"


def inspect(path):
    with ZipFile(path) as package, TemporaryDirectory() as scratch:
        # Only the public store build identifier is retained from the store metadata.
        external_id = str(plistlib.loads(package.read("iTunesMetadata.plist"))["softwareVersionExternalIdentifier"])
        if not external_id.isascii() or not external_id.isdigit():
            raise ValueError("Invalid App Store external version identifier")
        names = {PurePosixPath(n) for n in package.namelist()}
        manifest, info = main_app_manifest(package, names)
        app = manifest.parent
        app_paths = {n.relative_to(app) for n in names if n.is_relative_to(app)}
        relative_tables = sorted(n for n in app_paths if n.parts[-2:] == ("en.lproj", "Localizable.strings")
                                 and (len(n.parts) == 2 or any("Localization" in p for p in n.parts[:-2]))
                                 and n.parts[0] not in {"Watch", "PlugIns"})
        if not relative_tables:
            raise ValueError("No English app localization table found")
        keys = {}
        for table in relative_tables:
            keys.update(strings_table(package.read(str(app / table))))
        info_strings = app / "en.lproj/InfoPlist.strings"
        english_info = strings_table(package.read(str(info_strings))) if info_strings in names else {}

        widget = False
        watch_minimum = None
        frameworks = []
        health_imports = []
        watch_imports = []
        decommission = []
        phone_records = []
        target = Path(scratch) / "executable"
        for rel in sorted(n for n in app_paths if n.name == "Info.plist"):
            bundle = rel.parent
            phone_framework = bundle.parent == PurePosixPath("Frameworks") and bundle.suffix == ".framework"
            extension = bundle.suffix == ".appex"
            watch_app = bundle.parent == PurePosixPath("Watch") and bundle.suffix == ".app"
            if not (rel == PurePosixPath("Info.plist") or phone_framework or extension or watch_app):
                continue
            data = plistlib.loads(package.read(str(app / rel)))
            if watch_app and data.get("WKCompanionAppBundleIdentifier") == info["CFBundleIdentifier"]:
                watch_minimum = data["MinimumOSVersion"]
            point = data.get("NSExtension", {}).get("NSExtensionPointIdentifier")
            if point == "com.apple.widgetkit-extension" and bundle.parent == PurePosixPath("PlugIns"):
                widget = True
            if phone_framework and bundle.stem in FRAMEWORKS:
                frameworks.append(bundle.stem)
            is_main = rel == PurePosixPath("Info.plist")
            watch_extension = point == "com.apple.watchkit" and rel.parts[0] == "Watch"
            if phone_framework and bundle.stem in {"WebServicesSDK", "KLWebServices"}:
                exe = app / bundle / data["CFBundleExecutable"]
                exports = linker_metadata(package, exe, target, "-exports")
                if any(b"lastBrushing" in line and b"RLMRealm" in line for line in exports.splitlines()):
                    phone_records.append("last-brushing-in-realm")
                methods = subprocess.check_output(["xcrun", "dyld_info", "-function_starts", str(target)])
                for name in ("healthKitUUID", "durationMs", "kmlJson", "allMouthZoneNames"):
                    if ("[KLBrushing " + name + "]").encode() in methods:
                        phone_records.append(name)
            if not (is_main or watch_extension or (phone_framework and bundle.stem in {
                    "KLSDKCore", "KLCore", "KLSDKFoundation", "KLFoundation"})):
                continue
            exe = app / bundle / data["CFBundleExecutable"]
            # The scanned symbols come exclusively from dyld imports or exports.
            imports = linker_metadata(package, exe, target, "-imports")
            if watch_extension:
                if b"_HKCategoryTypeIdentifierToothbrushingEvent" in imports:
                    watch_imports.append("toothbrushing-event")
                if b"surfaceMetadataKey" in imports:
                    watch_imports.append("surface-metadata-key")
                if b"_OBJC_CLASS_$_WCSession" in imports:
                    watch_imports.append("WCSession")
                continue
            if b"_HKCategoryTypeIdentifierToothbrushingEvent" in imports:
                health_imports.append("main" if is_main else bundle.stem)
            if is_main:
                for symbol, label in {
                    b"AppDecommissionLocalDataWiperC4wipe": "app-imports-wipe",
                    b"AppDecommissioningO4date": "app-imports-date",
                    b"AppDecommissioningO5latch": "app-imports-latch",
                }.items():
                    if symbol in imports:
                        decommission.append(label)
            if phone_framework and bundle.stem in {"KLFoundation", "KLSDKFoundation"}:
                exports = subprocess.check_output(["xcrun", "dyld_info", "-exports", str(target)])
                if b"AppDecommissionLocalDataWiperC4wipe" in exports:
                    decommission.append("framework-exports-wipe")

        intent_names = []
        intent_path = app / "Metadata.appintents/extract.actionsdata"
        if intent_path in names:
            intent_names = json.loads(package.read(str(intent_path))).get("actions", {})
        watch_model, watch_fields = watch_brushing_model(package, app, app_paths)
        return {
            "external_version_id": external_id,
            "version": info["CFBundleShortVersionString"],
            "build": info["CFBundleVersion"],
            "display_name": info["CFBundleDisplayName"],
            "watch_min_os": watch_minimum or "-",
            "widgetkit_extension": "yes" if widget else "-",
            "watch_imports": joined(watch_imports),
            "health_main_plist": localized_health(info),
            "health_en_plist_strings": localized_health(english_info),
            "phone_toothbrushing_event_importers": joined(health_imports),
            "phone_brushing_symbols": joined(phone_records),
            "watch_model": watch_model,
            "watch_brushing_fields": watch_fields,
            "feature_frameworks": joined(frameworks),
            "english_tables": joined(map(str, relative_tables)),
            "data_request_label": keys.get("new-settings.general.admin.get-my-data-title", "-"),
            "text_markers": joined(label for label, key in TEXT_MARKERS.items() if key in keys),
            "intents": joined(intent_names),
            "decommission_symbols": joined(decommission),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs="+", metavar="IPA")
    rows = [inspect(path) for path in parser.parse_args().archives]
    if len({row["external_version_id"] for row in rows}) != len(rows):
        parser.error("Repeated App Store external version identifier")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(sorted(rows, key=lambda row: int(row["external_version_id"])))


if __name__ == "__main__":
    main()
