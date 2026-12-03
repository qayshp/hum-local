"""Inventory game-related evidence in purchased adult iPhone IPAs (macOS/Xcode)."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile


def app_strings(package, paths):
    strings = {}
    for path in paths:
        if path.parts[-2:] != ("en.lproj", "Localizable.strings"):
            continue
        # Game titles have lived in the main app and in Kolibree localization bundles.
        if len(path.parts) != 4 and "localization" not in str(path).lower():
            continue
        raw = package.read(str(path))
        try:
            table = plistlib.loads(raw)
        except plistlib.InvalidFileException:
            xml = subprocess.check_output(["plutil", "-convert", "xml1", "-o", "-", "--", "-"],
                                          input=raw)
            table = plistlib.loads(xml)
        strings.update(table)
    return strings


def copy_member(package, name, destination):
    with package.open(str(name)) as source, destination.open("wb") as target:
        shutil.copyfileobj(source, target)


def catalog_names(package, paths, scratch):
    names = set()
    for path in paths:
        if path.name != "Assets.car":
            continue
        if len(path.parts) > 3 and not any("KLAssets" in part for part in path.parts):
            continue
        catalog = scratch / "Assets.car"
        copy_member(package, path, catalog)
        data = subprocess.check_output(["assetutil", "--info", str(catalog)])
        names.update(record.get("Name", "").lower() for record in json.loads(data))
    return names


def binary_symbols(package, manifest, option, scratch, demangle=True):
    info = plistlib.loads(package.read(str(manifest)))
    executable = manifest.parent / info["CFBundleExecutable"]
    local = scratch / "executable"
    copy_member(package, executable, local)
    symbols = subprocess.check_output(["xcrun", "dyld_info", option, str(local)])
    if demangle:
        symbols = subprocess.check_output(["xcrun", "swift-demangle"], input=symbols)
    return symbols.decode()


def joined(items):
    return ",".join(sorted(items)) or "-"


def unity_games(package, player, scratch):
    """Identify scene paths, component versions and title-specific method exports."""
    if player is None:
        return {"unity_versions": "-", "unity_game_exports": "-", "unity_scene_paths": "-",
                "unity_data_files": 0, "unity_data_sha256": "-", "unity_asset_bundles": "-"}
    data_dir = player.parent / "Data"
    version_info = json.loads(package.read(str(data_dir / "Raw" / "versions.json")))
    versions = joined(f"{name}={version_info[name]}" for name in ("Loader", "GoPirate", "Rabbids", "Archaeology")
                      if name in version_info)
    global_managers = package.read(str(data_dir / "globalgamemanagers"))
    scenes = {name.decode() for name in re.findall(rb"(Assets/[\w./ -]+?\.unity)\x00", global_managers)}
    # Hash names relative to Data/ so the app's display-name change is irrelevant.
    prefix = str(data_dir) + "/"
    data_files = sorted(n for n in package.namelist() if n.startswith(prefix) and not n.endswith("/"))
    digest = sha256()
    asset_bundles = []
    for name in data_files:
        content = package.read(name)
        relative = name[len(prefix):]
        digest.update(relative.encode() + b"\0" + sha256(content).digest())
        if content.startswith((b"UnityFS\0", b"UnityWeb\0", b"UnityRaw\0")):
            asset_bundles.append(relative)
    symbols = binary_symbols(package, player, "-exports", scratch, demangle=False)
    game_methods = {"GoPirate": "_goPirate_shouldChangeLane", "Rabbids": "_RabbidsGame_StartRace_m",
                    "Archaeology": "_ArchaeologyGameProgress_SetUnlockItem_m"}
    return {"unity_versions": versions,
            "unity_game_exports": joined(name for name, method in game_methods.items() if method in symbols),
            "unity_scene_paths": joined(scenes), "unity_data_files": len(data_files),
            "unity_data_sha256": digest.hexdigest(), "unity_asset_bundles": joined(asset_bundles)}


def inspect(archive, requested_id, scratch):
    with ZipFile(archive) as package:
        store_id = str(plistlib.loads(package.read("iTunesMetadata.plist"))["softwareVersionExternalIdentifier"])
        if not store_id.isdecimal():
            raise ValueError("Invalid App Store external ID")
        for expected in (requested_id, archive.stem if archive.stem.isdecimal() else None):
            if expected and expected != store_id:
                raise ValueError(f"Requested ID {expected} differs from delivered external ID {store_id}")
        manifests = [PurePosixPath(n) for n in package.namelist()
                     if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n)]
        if len(manifests) != 1:
            raise ValueError("Expected a single iPhone app")
        manifest = manifests[0]
        info = plistlib.loads(package.read(str(manifest)))
        if info["CFBundleIdentifier"] != "com.colgate.hum":
            raise ValueError("Expected the Colgate Connect adult iPhone app")
        paths = [PurePosixPath(n) for n in package.namelist()
                 if n.startswith(str(manifest.parent) + "/") and not n.endswith("/")]
        paths = [p for p in paths if p.parts[2] not in {"PlugIns", "Watch", "AppClips"}]
        members = {p.name.lower() for p in paths}
        texts = app_strings(package, paths)
        art = catalog_names(package, paths, scratch)
        fw = {p.parent.stem: p for p in paths
              if p.name == "Info.plist" and p.parent.suffix == ".framework"}
        games_fw = {name for name in fw if "game" in name.lower() or "unity" in name.lower()}
        imports = binary_symbols(package, manifest, "-imports", scratch)
        kml = binary_symbols(package, fw["KLKML"], "-exports", scratch) if "KLKML" in fw else ""
        # The C++ export from dyld_info is mangled. The function name and class
        # are visible together in the Itanium encoding before the argument types.
        lane_export = bool(re.search(r"PirateHelperImpl\d+getLaneE", kml))
        host_ops = {method for method in ("startDownload", "start", "status", "delete")
                    if re.search(r"Games?Controller\." + method + r"\(", imports)}
        if "GamesController.shared." in imports:
            host_ops.add("shared")
        titles = {
            "GoPirate": ("activity.pirate.name", "activity.pirate.title", "activities_goPirate_title"),
            "Archaeology": ("activity.archaeology.title", "activities_archaeology_title"),
            "Rabbids": ("activity.rabbids.title", "activities_rabbids_title"),
        }
        named_titles = [name for name, keys in titles.items() if any(texts.get(k) for k in keys)]
        art_tokens = {"GoPirate": "pirate", "Archaeology": "archaeolog", "Rabbids": "rabbid"}
        named_art = [name for name, token in art_tokens.items() if any(token in a for a in art)]
        unity_files = set()
        if "UnityGames" in fw or "UnityFramework" in fw:
            unity_files.add("player")
        if "global-metadata.dat" in members:
            unity_files.add("metadata")
        if any(n in members for n in ("globalgamemanagers", "maindata", "data.unity3d")):
            unity_files.add("player-data")
        if any(n.endswith((".assets", ".unity3d", ".assetbundle")) for n in members):
            unity_files.add("assets")
        training_titles = {
            "speed": ("activities_mindSpeed_title", "activities_mindYourSpeed_title",
                      "speed-control-activity.title", "brushbetter.mind.you.speed.title"),
            "angles": ("activities_testAngles_title", "activity.test-your-angles.title"),
            "quiz": ("questionOfTheDay_title", "points-history.question-of-the-day.title", "question-card.oral-care.title"),
        }
        return {
            "external_version_id": store_id,
            "bundle_version": info["CFBundleShortVersionString"],
            "bundle_build": info["CFBundleVersion"],
            "game_frameworks": joined(games_fw),
            "app_game_controller_imports": joined(host_ops),
            "unity_files": joined(unity_files),
            **unity_games(package, fw.get("UnityGames"), scratch),
            "pirate_lane_export": int(lane_export),
            "pirate_lane_config": int(any(n in members for n in ("pirate_lanes.json.enc", "pirate_lanes.json"))),
            "pirate_promo_mp4": int("go_pirate_ad.mp4" in members),
            "english_game_titles": joined(named_titles),
            "game_catalog_art": joined(named_art),
            "english_pirate_download_offer": int(any("download" in v.lower() and "pirat" in v.lower()
                                                     for v in texts.values() if isinstance(v, str))),
            "rabbids_app_query_scheme": int("iOSKolibreeRabbidsSmile" in info.get("LSApplicationQueriesSchemes", [])),
            "coaching_quiz_title_keys": joined(name for name, keys in training_titles.items()
                                               if any(texts.get(k) for k in keys)),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipas", nargs="+", metavar="[EXTERNAL_ID=]ARCHIVE",
                        help="Each supplied numeric prefix or numeric IPA basename must match the delivered external ID")
    args = parser.parse_args()
    rows = []
    seen_ids = set()
    with tempfile.TemporaryDirectory() as temp:
        for spec in args.ipas:
            prefix, separator, filename = spec.partition("=")
            has_id = separator and prefix.isdecimal()
            path = Path(filename if has_id else spec)
            row = inspect(path, prefix if has_id else None, Path(temp))
            if row["external_version_id"] in seen_ids:
                parser.error("Duplicate delivered App Store external ID")
            seen_ids.add(row["external_version_id"])
            rows.append(row)
    rows.sort(key=lambda row: int(row["external_version_id"]))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
