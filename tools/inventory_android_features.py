"""Inventory feature evidence in Colgate Connect APKs and split-APK archives."""

import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import struct
import zipfile


PACKAGE = "com.colgate.hum"
K = "com.kolibree.android."
KML = "com.kolibree.kml."
GROUPS = {
    "Brush communication and history": ("pairing", "ble", "files", "offline", "kml", "coverage"),
    "Games and engine": ("games", "pirate", "unity", "middleware"),
    "Loader catalogue": ("loader", "registered_pirate", "registered_rabbids", "registered_archaeology"),
    "Coaching": ("guided", "speed", "angle", "assessment", "mouth_assets"),
    "App and account": ("onboarding", "journal", "rewards", "whitening", "mindful", "fitness"),
    "Retirement": ("notice", "retired"),
}
# Exact evidence markers. A class marker is matched against class_defs, never a reference alone.
FEATURES = {
    "pairing": ("Pairing", [K + "app.ui.home.pairing.ToothbrushPairingActivity",
                           K + "app.ui.pairing.PairingViewModel"], []),
    "ble": ("BLE streaming", [], ["SENSORS_STREAMING_CONTROL", "SENSOR_RAW_DATA"]),
    "files": ("Files service", [], ["FILES_COMMAND_CHAR", "FILES_DATA_CHAR"]),
    "offline": ("Offline history", [K + "offlinebrushings.persistence.OfflineBrushingsRoomDatabase",
                                    KML + "StoredBrushingProcessor"], []),
    "kml": ("KML native library", [], []),
    "coverage": ("Surface data", [KML + "CheckupCalculator", KML + "ProcessedBrushing16"], []),
    "guided": ("Guided brushing", [K + "guidedbrushing.mvi.GuidedBrushingActivity",
                                   K + "coachplus.mvi.CoachPlusViewModel"], []),
    "games": ("Game framework", [K + "app.ui.game.startscreen.GameStartScreenActivity",
                                 K + "game.persistence.GamesRoomDatabase"], []),
    "pirate": ("Pirate game", [K + "pirate.PirateActivity", K + "pirate.startscreen.PirateStartScreenActivity"], []),
    "unity": ("Unity runtime", ["com.unity3d.player.UnityPlayer"], []),
    "middleware": ("Game middleware", [K + "unity.GameMiddlewareActivity"], []),
    "loader": ("Loader", [], []),
    "registered_pirate": ("GoPirate", [], []),
    "registered_rabbids": ("Rabbids", [], []),
    "registered_archaeology": ("Archaeology", [], []),
    "speed": ("Mind Your Speed", [K + "mindyourspeed.MindYourSpeedActivity",
                                  K + "angleandspeed.ui.mindyourspeed.MindYourSpeedActivity"], []),
    "angle": ("Test Your Angles", [K + "testyourangles.TestYourAnglesActivity"], []),
    "assessment": ("Test Brushing", [K + "testbrushing.TestBrushingActivity"], []),
    "mouth_assets": ("Jaw assets", [], []),
    "onboarding": ("Onboarding", [K + "app.ui.onboarding.OnboardingActivity"], []),
    "journal": ("Journal", [K + "journal.persistence.JournalRoomAppDatabase",
                           K + "journal.ui.questionnaire.QuestionnaireActivity"], []),
    "rewards": ("Rewards and challenges", [K + "rewards.smileshistory.SmilesHistoryActivity",
                                           K + "rewards.customchallenge.presentation.CreateCustomChallengeActivity"], []),
    "whitening": ("Whitening", [K + "whitening.db.WhiteningDevicesDatabase",
                                K + "whitening.ui.abandoned.WhiteningAbandonedTreatmentActivity"], []),
    "mindful": ("Mindful Moment", [K + "headspace.mindful.ui.HeadspaceMindfulMomentActivity"], []),
    "fitness": ("Fitness Friday", [K + "obe.fitnessfridays.ui.screen.FitnessFridayScreenActivity"], []),
    "notice": ("Retirement notice", [K + "app.ui.home.popup.appretirement.AppRetirementPriorityDisplayViewModel"],
               ["app_retirement_open_count_v3", "app_retirement_permanently_dismissed_v3"]),
    "retired": ("Retirement screen", [K + "app.decommission.DecommissionedAppComponentFactory",
                                     K + "app.decommission.ui.DecommissionedActivity"], []),
}
RESOURCE_MARKERS = {"appRetirement_popUp_body_text": "notice", "appRetirement_finalNote_body_text": "retired"}
NATIVE_MARKERS = {"libkml_jni.so": "kml", "libunity.so": "unity", "libil2cpp.so": "unity",
                  "libgame_middleware.so": "middleware", "libgame_middleware_jni.so": "middleware"}
GAME_CATALOGUE = {"Loader": "loader", "GoPirate": "registered_pirate", "Rabbids": "registered_rabbids",
                  "Archaeology": "registered_archaeology"}
CLASS_FEATURES = {name: key for key, (_, names, _) in FEATURES.items() for name in names}
STRING_FEATURES = {name.encode(): key for key, (_, _, names) in FEATURES.items() for name in names}
DESCRIPTORS = {("L" + name.replace(".", "/") + ";").encode(): name for name in CLASS_FEATURES}
BLE_PERMISSIONS = {"android.permission.BLUETOOTH", "android.permission.BLUETOOTH_ADMIN",
                   "android.permission.BLUETOOTH_SCAN", "android.permission.BLUETOOTH_CONNECT",
                   "android.permission.BLUETOOTH_ADVERTISE"}


def string_pool(data, offset, size):
    """Decode an Android resource string pool (UTF-8 or UTF-16)."""
    header, = struct.unpack_from("<H", data, offset + 2)
    count, _, flags, start = struct.unpack_from("<4I", data, offset + 8)
    if header + count * 4 > size or start > size:
        raise ValueError("Malformed Android string pool")
    values = []
    for i in range(count):
        relative, = struct.unpack_from("<I", data, offset + header + 4 * i)
        pos = offset + start + relative
        if flags & 0x100:
            pos += 2 if data[pos] & 0x80 else 1
            length = data[pos]
            pos += 1
            if length & 0x80:
                length = ((length & 127) << 8) | data[pos]
                pos += 1
            encoding = "utf-8"
        else:
            length, = struct.unpack_from("<H", data, pos)
            pos += 2
            if length & 0x8000:
                second, = struct.unpack_from("<H", data, pos)
                length = ((length & 32767) << 16) | second
                pos += 2
            length *= 2
            encoding = "utf-16le"
        if pos + length > offset + size:
            raise ValueError("Manifest string exceeds its pool")
        values.append(data[pos:pos + length].decode(encoding))
    return values


def manifest_info(data):
    """Read actual start-element attributes in compiled Android XML."""
    kind, header, total = struct.unpack_from("<HHI", data)
    if kind != 3 or total != len(data) or header < 8:
        raise ValueError("Expected binary AndroidManifest.xml")
    pos, strings = header, []
    manifest, components, permissions, features, sdk = {}, set(), set(), set(), {}
    while pos < total:
        kind, header, size = struct.unpack_from("<HHI", data, pos)
        if size < header or header < 8 or pos + size > total:
            raise ValueError("Invalid manifest chunk")
        if kind == 1:
            strings = string_pool(data, pos, size)
        elif kind == 0x102:
            attrs = pos + header
            _, index, start, stride, count = struct.unpack_from("<IIHHH", data, attrs)
            if stride < 20 or attrs + start + stride * count > pos + size:
                raise ValueError("Invalid manifest attribute table")
            tag = strings[index]
            fields = {}
            for i in range(count):
                _, name, raw, _, _, value_type, value = struct.unpack_from("<IIIHBBI", data, attrs + start + stride*i)
                if raw != 0xFFFFFFFF:
                    value = strings[raw]
                elif value_type == 3:
                    value = strings[value]
                fields[strings[name]] = value
            name = fields.get("name")
            if tag == "manifest":
                manifest = fields
            elif tag == "uses-sdk":
                sdk = {k: fields[k] for k in ("minSdkVersion", "targetSdkVersion") if k in fields}
            elif tag in ("activity", "activity-alias", "service", "provider", "receiver", "application"):
                components.update(v for v in (name, fields.get("appComponentFactory")) if isinstance(v, str))
            elif tag.startswith("uses-permission") and name in BLE_PERMISSIONS:
                permissions.add(name)
            elif tag == "uses-feature" and name in ("android.hardware.bluetooth", "android.hardware.bluetooth_le"):
                features.add(name)
        pos += size
    package = manifest.get("package")
    if package != PACKAGE:
        raise ValueError(f"Unexpected application ID {package!r}")
    components = {package + c if c.startswith(".") else c if "." in c else package + "." + c
                  for c in components}
    return manifest, components, permissions, features, sdk


def dex_evidence(data):
    """Resolve class_defs -> type_ids -> string_ids, plus exact selected DEX strings."""
    if data[:4] != b"dex\n" or len(data) < 112:
        raise ValueError("Invalid DEX header")
    n_strings, strings, n_types, types = struct.unpack_from("<4I", data, 56)
    n_classes, classes = struct.unpack_from("<2I", data, 96)
    if (strings + n_strings*4 > len(data) or types + n_types*4 > len(data)
            or classes + n_classes*32 > len(data)):
        raise ValueError("DEX index table exceeds member size")
    descriptor_ids = set()
    for i in range(n_classes):
        type_id, = struct.unpack_from("<I", data, classes + 32*i)
        if type_id >= n_types:
            raise ValueError("Invalid DEX class type index")
        string_id, = struct.unpack_from("<I", data, types + 4*type_id)
        if string_id >= n_strings:
            raise ValueError("Invalid DEX descriptor index")
        descriptor_ids.add(string_id)
    found_classes, found_strings = set(), set()
    # Markers and descriptors are ASCII within the DEX modified-UTF-8 representation.
    for index, (offset,) in enumerate(struct.iter_unpack("<I", memoryview(data)[strings:strings + n_strings*4])):
        while data[offset] & 0x80:
            offset += 1
        offset += 1
        end = data.index(b"\0", offset)
        raw = data[offset:end]
        if index in descriptor_ids and raw in DESCRIPTORS:
            found_classes.add(DESCRIPTORS[raw])
        if raw in STRING_FEATURES:
            found_strings.add(raw)
    return n_classes, found_classes, found_strings


def apk_evidence(package, outer_name, evidence):
    manifest, components, permissions, bluetooth, sdk = manifest_info(package.read("AndroidManifest.xml"))
    split = manifest.get("split") or "base"
    def add(key, kind, member, marker):
        evidence[key].append({"kind": kind, "split": split, "member": member, "marker": marker})
    for component in sorted(components.intersection(CLASS_FEATURES)):
        add(CLASS_FEATURES[component], "manifest", "AndroidManifest.xml", component)
    native, assets, dex = defaultdict(list), [], {}
    for name in sorted(package.namelist()):
        path = PurePosixPath(name)
        if re.fullmatch(r"classes(\d+)?\.dex", name):
            count, classes, strings = dex_evidence(package.read(name))
            dex[name] = count
            for cls in sorted(classes):
                add(CLASS_FEATURES[cls], "class", name, cls)
            for token in sorted(strings):
                add(STRING_FEATURES[token], "string", name, token.decode())
        elif len(path.parts) == 3 and path.parts[0] == "lib" and path.suffix == ".so":
            native[path.parts[1]].append(path.name)
            if path.name in NATIVE_MARKERS:
                add(NATIVE_MARKERS[path.name], "file", name, path.name)
        elif path.parts[:1] == ("assets",) and not name.endswith("/"):
            assets.append(name)
            if re.fullmatch(r"(?:hum_)?(?:upper|lower)_jaw\.kl3d[nv]", path.name):
                add("mouth_assets", "file", name, path.name)
            if name == "assets/bin/Data/Managed/Metadata/global-metadata.dat":
                add("unity", "file", name, path.name)
            if name == "assets/versions.json":
                catalogue = json.loads(package.read(name))
                if isinstance(catalogue, dict):
                    for title, key in GAME_CATALOGUE.items():
                        version = catalogue.get(title)
                        if isinstance(version, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
                            add(key, "catalogue", name, f"{title} {version}")
        elif name == "resources.arsc":
            resources = package.read(name)
            for marker, key in RESOURCE_MARKERS.items():
                if any(marker.encode(enc) in resources for enc in ("utf-8", "utf-16le")):
                    add(key, "resource", name, marker)
    return {"member": outer_name, "split": split, "version": manifest.get("versionName"),
            "version_code": manifest.get("versionCode"), "dex_defined_class_counts": dex,
            "declared_component_count": len(components), "bluetooth_permissions": sorted(permissions),
            "bluetooth_features": sorted(bluetooth), "sdk": sdk, "native_libraries": dict(native),
            "asset_count": len(assets)}


def scan_archive(path):
    evidence = defaultdict(list)
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    with zipfile.ZipFile(path) as outer:
        if path.suffix.lower() == ".apk":
            apks = [apk_evidence(outer, path.name, evidence)]
        else:
            apks = []
            for name in sorted(n for n in outer.namelist() if n.lower().endswith(".apk")):
                with zipfile.ZipFile(io.BytesIO(outer.read(name))) as inner:
                    apks.append(apk_evidence(inner, name, evidence))
    bases = [apk for apk in apks if apk["split"] == "base"]
    if len(bases) != 1 or len({a["split"] for a in apks}) != len(apks):
        raise ValueError(f"{path.name} lacks a unique base and split set")
    base = bases[0]
    if not base["version"] or base["version_code"] is None:
        raise ValueError(f"{path.name} lacks base version metadata")
    if any(a["version_code"] != base["version_code"] for a in apks):
        raise ValueError(f"{path.name} contains different application version codes")
    return {"archive": path.name, "sha256": digest, "package": PACKAGE, "version": base["version"],
            "version_code": base["version_code"], "apk_count": len(apks), "apks": apks,
            "evidence": dict(sorted(evidence.items()))}


def markdown(releases):
    lines = ["# Android feature evidence across archived releases", "",
             "Each row comes from an actual base APK and every included configuration split. "
             "Versions and build codes are read from the base manifest. A DEX class entry means the package "
             "defines the class. A screen or library can be bundled while a particular handle, storefront "
             "or account cannot use it. [Per-file evidence and archive hashes](../evidence/android-features.json)",
             "", "The cells list M for a manifest component, C for a defined DEX class, S for an exact DEX "
             "string, F for a native library or asset filename and R for a compiled resource-name match. "
             "The loader catalogue table shows the actual version declared in the bundled JSON. "
             "A dash means none of this scanner's markers matched in the archived splits. "
             "Obfuscation, different names and missing platform splits can affect detection.", ""]
    # List both sides of a sampled change without interpolating unarchived releases.
    variant_counts = Counter((r["version_code"], Path(r["archive"]).suffix, r["apk_count"]) for r in releases)
    for i in range(1, len(releases)):
        before, after = releases[i - 1], releases[i]
        for feature, name in (("pirate", "Pirate activity"), ("whitening", "whitening feature"),
                              ("mindful", "Mindful Moment"), ("fitness", "Fitness Friday"),
                              ("retired", "retirement screen"), ("notice", "retirement notice")):
            old = bool(before["evidence"].get(feature))
            new = bool(after["evidence"].get(feature))
            if old != new:
                verb = "appears" if new else "disappears"
                lines.append(f"- The {name} marker {verb} between the sampled releases "
                             f"{before['version']} and {after['version']}.")
    if lines[-1]:
        lines.append("")
    letters = {"manifest": "M", "class": "C", "string": "S", "file": "F", "resource": "R"}
    for group, keys in GROUPS.items():
        lines.extend(["## " + group, "", "| Release (build), archive | " + " | ".join(FEATURES[k][0] for k in keys) + " |",
                      "| --- |" + " --- |"*len(keys)])
        for release in releases:
            cells = []
            for key in keys:
                entries = release["evidence"].get(key, [])
                if key in GAME_CATALOGUE.values():
                    versions = sorted({e["marker"].split()[-1] for e in entries if e["kind"] == "catalogue"})
                    cells.append(", ".join(versions) or "—")
                else:
                    found = {entry["kind"] for entry in entries}
                    cells.append("".join(ch for k, ch in letters.items() if k in found) or "—")
            variant = "APK" if release["archive"].lower().endswith(".apk") else f"{release['apk_count']} APKs"
            if variant_counts[release["version_code"], Path(release["archive"]).suffix, release["apk_count"]] > 1:
                variant += " " + release["sha256"][:8]
            lines.append(f"| {release['version']} ({release['version_code']}), {variant} | " + " | ".join(cells) + " |")
        lines.append("")
    lines.extend(["## Interpretation and reproduction", "",
        "The game framework and the named brushing activities have distinct markers. The loader catalogue "
        "records package-declared content versions. It cannot establish that the corresponding levels were "
        "delivered to a device, accessible in the Hum UI or playable offline. Jaw mesh files show "
        "visual resources; they do not establish that a mouth-area classifier is present. The two KML "
        "Java markers identify local analysis entry points. Only the native library column checks for "
        "the packaged shared library. The JSON lists its actual ABI or ABIs. "
        "[Pirate and Unity investigation](android-games.md)", "",
        "The BLE and Files columns match named characteristic strings. The JSON also lists the manifest's "
        "Bluetooth permissions and hardware declarations. [The communication catalogue](device-communication.md) "
        "traces individual operations and model-specific behavior in the signed 2.27.0 build.", "",
        "Retirement-screen evidence records a packaged screen or factory. A working offline user interface, "
        "a specific retirement date, successful pairing or a completed historical transfer each requires "
        "separate control-flow or runtime evidence. This scanner does not install apps, contact Colgate, "
        "connect to a handle or verify publisher signatures. Match the archive digest to an independent "
        "verification record before attributing an APK to the publisher. "
        "[Signature and archive inventory](../evidence/android-archives.json) · "
        "[Signed release analysis](android-releases.md)", "",
        "Recreate both files from the repository root with Python 3.11 or later.", "",
        "```sh", "python tools/inventory_android_features.py PATH_TO_ARCHIVES "
        "--json evidence/android-features.json --markdown docs/android-feature-matrix.md", "```", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    args = parser.parse_args()
    if args.json.resolve() == args.markdown.resolve():
        parser.error("Use separate JSON and Markdown paths")
    paths = sorted(p for p in args.archives.iterdir() if p.is_file() and p.suffix.lower() in (".apk", ".xapk"))
    if not paths:
        parser.error("No .apk or .xapk files in the archive directory")
    results = []
    for path in paths:
        try:
            results.append(scan_archive(path))
        except (ValueError, KeyError, IndexError, struct.error, zipfile.BadZipFile) as exc:
            parser.exit(1, f"{path.name}: {exc}\n")
    results.sort(key=lambda r: (int(r["version_code"]), r["archive"]))
    inventory = {"schema_version": 1, "marker_kinds": ["manifest", "class", "string", "file", "resource", "catalogue"],
                 "releases": results}
    args.json.write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    args.markdown.write_text(markdown(results), encoding="utf-8")
    print(f"Inventoried {len(results)} archives and {sum(r['apk_count'] for r in results)} APKs.")


if __name__ == "__main__":
    main()
