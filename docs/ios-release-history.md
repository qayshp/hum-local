# Colgate Connect iPhone release history

All **71 external version IDs** listed for the licensed US iPhone app on December 2, 2026 were acquired and inspected. They contain **62 distinct marketing versions, 62 version/build pairs and 62 distinct app-content fingerprints**, from **1.0.2 (2)** through **2.20.0 (69065)**. The collection includes the three previously verified downloads and 68 additional IPAs, totaling **13,148,558,041 bytes**. Every version in the 24-entry public history snapshot is represented. [Full archive index](../evidence/ios-release-history.tsv) · [Public catalog snapshot](../evidence/ios-us-catalog.json)

The inventory records historical availability under one license. The [US account deadline](retirement.md) has passed, and the archives do not establish that you can still download an app, sign in or sync. For personal records, use [offline recovery from a computer backup](ios-local-history.md).

## US listing and release dates

The US App Store page for `1505852279` returned HTTP 404 in a December 13, 2026 link check. That result concerns the public page only. Licensed delivery was not retested. The [December 2 catalog snapshot](../evidence/ios-us-catalog.json) preserves the original URL, page fingerprint and 24 version dates. It omits the full release notes. The publisher descriptions below and in the [feature study](ios-features.md) reflect earlier readings. Compare them with [package evidence](../evidence/ios-games.tsv) for the actual presence of game components.

## Which archives preserve the games?

**2.13.2 (66135), external ID `867994139`, is the last acquired build with compiled GoPirate gameplay.** Its iPhone Unity executable exports callbacks for changing lanes, earning gold and finding treasure. The bundled game manifest identifies GoPirate 2.5, Rabbids 2.7 and Archaeology 2.3. The player includes a loader scene and exposes content-download operations. Playability using only the archived IPA remains unverified. In the next delivered release, **2.14.3 (66574)**, the Unity game frameworks are absent. Colgate dated the removal of GoPirates and Test Your Angles to October 16, 2024. [Game analysis and exact file locators](ios-games.md)

| Delivered versions | Distinct releases | Listed IDs | What the archive preserves |
| --- | ---: | ---: | --- |
| 1.0.2–1.10.1 | 18 | 21 | Game-controller integration and resources. The later Unity player layout is absent. |
| 1.11.1–1.16.4 | 12 | 14 | Unity game suite. The manifest lists Loader 3.0.1, GoPirate 2.5, Rabbids 2.7 and Archaeology 2.2. |
| 2.0.2–2.13.2 | 23 | 25 | Unity game suite with Loader 3.0.3 and Archaeology 2.3. GoPirate and Rabbids retain their earlier labels. |
| 2.14.3–2.20.0 | 9 | 11 | The Unity game suite is absent. Remaining game-related art, text or processing symbols can still be found. |

**2.12.2 (65481), ID `865922560`, is the last acquired release before Colgate announced removal of Mind Your Speed in 2.13.2.** It contains the same three-game manifest as 2.13.2. **2.14.3 (66574)** is the first subsequent build without the Unity player. Both of its external IDs delivered matching app content. [Per-ID game evidence](../evidence/ios-games.tsv)

## Bluetooth and brushing history

The earliest archive, 1.0.2 (2), already distinguishes sensor streaming, queued records and brushing files. Every one of the 62 Bluetooth SDK builds has separate methods to count, select, retrieve and erase files and an import for the phone-side stored-brushing processor. The NRF connection gains named uptime and streak operations in 2.4.2. The transport framework changes its name in 2.9.1 while retaining the retrieval interfaces. The scans did not recover the Android UUID suffix from the readable parts of these iPhone transport binaries. The actual iOS service UUIDs, command order and whether a sync consumes a record remain hardware questions. [Bluetooth milestones and evidence](ios-bluetooth-history.md)

## Brushing models and iOS compatibility

The iPhone KLKML resource directories have **eight distinct fingerprints** across the collection. Their last observed change is between **2.2.0 and 2.3.2**. From 2.3.2 through 2.20.0, all 23 distinct releases ship the same 22 weight, configuration and companion files, including the pirate-lane configuration. This makes the asset a poor indicator of a playable game after 2.14.3. Matching resource bytes also leave room for changes in executable code and runtime configuration. [Per-archive KML fingerprints](../evidence/ios-release-history.tsv) · [Guided and historical brushing evidence](ios.md)

| Delivered versions | Declared minimum iOS |
| --- | --- |
| 1.0.2–1.12.0 | 12.0 |
| 1.13.0–1.16.4 | 13.0 |
| 2.0.2–2.6.1 | 14.0 |
| 2.7.2–2.20.0 | 15.0 |

## Watch, Health and retirement

The first iPhone WidgetKit extension appears in **1.4**, and the first packaged Apple Watch app is in **1.5.2**. The Watch extension links both WatchConnectivity and the HealthKit toothbrushing event. Its stored brushing model initially includes date, duration, a HealthKit identifier and a JSON field. Later schemas add brush identifiers and separate creation and end times. The archive identifies the schema, without exposing any person's brushing records. Colgate's notes announce removal of the Journal and whitening reminders in 2.15.0. Shared frameworks and localized strings can outlive a user-facing feature. [Feature and storage history](ios-features.md)

**2.20.0 is the only surveyed build whose main iPhone executable imports the named retirement latch and `AppDecommissionLocalDataWiper.wipe()`.** Its presence matters when choosing an archive for an on-device experiment involving an existing brushing history. The import establishes a link to a local wipe routine. The survey did not establish when it runs, its exact deletion scope, or any deletion on a device. [Per-build symbol evidence](../evidence/ios-features.tsv)

## How to read the evidence

- The [archive index](../evidence/ios-release-history.tsv) has one row per external version ID that Apple served for the adult iPhone app `com.colgate.hum`, App Store item `1505852279`. Each row identifies the marketing version, build, minimum iOS, storefront, byte count and local archive SHA-256. The date in the last column comes from the authenticated version lookup. It can precede the public release date.
- The [Bluetooth history](ios-bluetooth-history.md) tracks brush connection classes, file and record retrieval, live sensors and model-specific interfaces. The [games history](ios-games.md) tracks game code, shipped player data, downloadable content and coaching activities. The [other features](ios-features.md) include Watch, Health, whitening, rewards and retirement. Their tables can be joined to the archive index using Apple's external version ID.
- The [inspection of the initial three releases](ios.md) includes per-architecture Mach-O measurements and the proposed physical iPhone and brush experiments. All historical feature findings in this survey come from static package inspection or the publisher's release notes.

## Identity and fingerprints

Apple returned more than one external ID for 1.0.2, 1.10, 1.11.1, 1.15.2, 2.4.2, 2.14.3 and 2.16.1. Each ID within a group delivered an identical app-content fingerprint. The archive index retains them all. Each download used the existing license with its explicit external ID. The inspector checked the ID and bundle version in the delivered store metadata, the main app's bundle identifier, version, build and supported platform, and the independent authenticated marketing version. Every ZIP member was read to EOF for CRC verification. The archives and account responses are retained privately. App availability can change. [Apple's historical-version availability controls](https://developer.apple.com/help/app-store-connect/manage-your-apps-availability/make-a-version-unavailable-for-download/)

The app-content fingerprint covers every non-directory member under `Payload/` except files inside Apple's `SC_Info/` directories, which can be personalized. Within that scope, it hashes each UTF-8 member name, a NUL byte, and the member's binary SHA-256 digest in filename order. Matching fingerprints establish matching paths and file contents within that scope. The complete IPA fingerprint also includes `SC_Info/`, the store wrapper and ZIP serialization. The KML resource fingerprint uses the same construction with paths relative to the iPhone `KLKML.framework`, limited to the direct files in `GRUWeightFiles/` and `ConfigFiles/`.

## Reproduce

With a licensed session and ipatool 2.8.1, set `IPA_DIR` to a private directory outside the checkout. The commands below show how to capture the authenticated list and reproduce one download. Apply the same two version-specific commands to each remaining ID. Existing verified archives can be used directly. [Sign-in and acquisition handoff](ios-mac-handoff.md)

```sh
: "${IPA_DIR:?Set a private archive directory}"
umask 077
mkdir -p "$IPA_DIR/metadata" "$IPA_DIR/archives"
ipatool --non-interactive --format json list-versions -b com.colgate.hum --platform iphone > "$IPA_DIR/metadata/versions.jsonl"
id=867994139
ipatool --non-interactive --format json get-version-metadata --app-id 1505852279 --platform iphone --external-version-id "$id" > "$IPA_DIR/metadata/version-$id.jsonl"
ipatool --non-interactive --format json download --app-id 1505852279 --platform iphone --external-version-id "$id" -o "$IPA_DIR/archives/$id.ipa" > "$IPA_DIR/metadata/download-$id.jsonl"
```

After collection, run the indexer from the repository root. An input set that differs from the listed IDs, a failed CRC, an unexpected bundle, a duplicate ID, or a disagreement between the store and app metadata fails verification. To index a subset independently, omit `--listed-ids`.

```sh
python3 tools/index_ios_archives.py \
    --listed-ids "$IPA_DIR/metadata/versions.jsonl" \
    --metadata-dir "$IPA_DIR/metadata" \
    "$IPA_DIR"/archives/*.ipa
```
