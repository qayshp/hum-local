# Colgate Connect on iPhone

The [iPhone archive inventory](ios-release-history.md) covers every build listed for the tested license on December 2, 2026, including older games and changes in Bluetooth and other features. This report gives the detailed native inspection for the initial three releases. The [US account deadline](retirement.md) has passed. For existing brushing history, start with [offline backup recovery](ios-local-history.md). You can do that without downloading an IPA.

All three target releases were downloaded from the US App Store on December 2, 2026, with the existing license for **Colgate Connect**, App Store ID `1505852279`, bundle `com.colgate.hum`. Each IPA passed a full ZIP CRC check. The authenticated version lookup, the external ID in the delivered archive, and the version in the main app's `Info.plist` agreed for each release. No device installation or brushing session was performed. The separate **hum kids by Colgate** app (`com.colgate.humkids`) was outside this inventory. [US listing and release dates](ios-release-history.md#us-listing-and-release-dates) · [Public catalog snapshot](../evidence/ios-us-catalog.json)

## Release inventory

| iPhone release | US release date | External version ID | Build | Minimum iOS | IPA bytes | Outcome |
| --- | --- | --- | --- | --- | ---: | --- |
| 2.20.0 | 2026-11-30 | 895532701 | 69065 | 15.0 | 224,981,143 | Downloaded and inspected |
| 2.19.0 | 2026-04-28 | 885036863 | 68434 | 15.0 | 222,349,070 | Downloaded and inspected |
| 2.18.2 | 2025-09-08 | 877873787 | 67659 | 15.0 | 222,140,357 | Downloaded and inspected |

| Release | SHA-256 of the locally acquired IPA |
| --- | --- |
| 2.20.0 | `b07f12821e0f9cdbf05e55b508596a9e72c05f27ae553f25022a1610c5045a5f` |
| 2.19.0 | `b154fc8426af738635629b6b7579423f242898f610b7cff8d09c311d275a311c` |
| 2.18.2 | `7c13219569ac5f26a02f213d7c3b3af21c8013547ac19e33b746923142c13887` |

The App Store request platform was `iphone`. All three packages identify storefront `143441` (US) in the `s` field of their store metadata and declare `iPhoneOS` in the main manifest. The 2.20.0 public catalog size was 282,185,728 bytes. The table fingerprints the actual downloads. Colgate's release notes describe a decommissioning message in 2.19.0 and a reminder in 2.20.0. The earlier 2.18.2 provides a baseline. [Machine-readable package inventory](../evidence/ios-archives.json) · [US listing and release dates](ios-release-history.md#us-listing-and-release-dates)

For repeat acquisition, Apple Configurator supports personal-account sign-in and adding an app to a selected device. Its guide provides no documented historical-build picker or standalone export. A device backup can preserve eligible app data while a restore obtains the app separately. iMazing also documents exporting an IPA from its app library. This inventory used ipatool 2.8.1 with an existing license and named external IDs. [Apple Configurator workflow](https://support.apple.com/guide/apple-configurator-mac/cad4cd08c03/mac) · [Device backups](https://support.apple.com/guide/apple-configurator-mac/device-backups-cadeb2baa11/mac) · [iMazing app library](https://imazing.com/guides/how-to-manage-apps-without-itunes) · [Exact acquisition commands](ios-mac-handoff.md)

## Bluetooth and brushing evidence

The observations below were verified in all three builds. The framework paths are relative to `Payload/Colgate.app/Frameworks/` and refer to the iPhone copies. Each main manifest declares the `bluetooth-central` background mode and the `NSBluetoothAlwaysUsageDescription`, `NSHealthShareUsageDescription` and `NSHealthUpdateUsageDescription` keys. The packages include a Watch app extension and an iOS widget. The inventory also identifies a separate `Realm.framework` in 2.20.0. Its presence alone does not identify how brushing records are stored. [Package inventory](../evidence/ios-archives.json)

| Question | File and readable evidence | What it establishes |
| --- | --- | --- |
| Which GATT operations does iOS recognize? | In `KLToothbrush.framework/KLToothbrush`, the initializer for `KLBLESensorsServiceController` names raw-data, detection, stream-control and calibration characteristics. The initializer for `KLBLEStoredBrushingServiceController` names record status, record notification and pop-record characteristics. `KLFilesServiceController` takes separate file-command and file-data characteristics. | The phone framework distinguishes sensor, record and file operations. These roles correspond to parts of Android services 01, 05 and 06. The concrete iOS UUIDs, characteristic values, model selection and packet layout remain unverified. |
| How can a phone retrieve queued sessions? | In the same executable, `KLFilesRetrieverService` has separate `countFiles`, `selectNextFile`, `retrieveSelectedFile` and `eraseSelectedFile` methods. Both `KLBLEStoredBrushingProtocolV1` and `KLBLEStoredBrushingProtocolV2` expose `sendPopStoredBrushingCommand`. | There are file and record retrieval interfaces, including explicit erase and pop operations. V1 and V2 are both record-protocol names. These selectors leave the actual execution order, opcodes and effect of reading on the brush queue open. |
| Can the phone evaluate guided motion? | `KLGuidedBrushing.framework/KLGuidedBrushing` imports `KLKMLSupervisedBrushingAppContext` and `KLKMLSupervisedRawData`. Its `BrushingRecorderProcessedMeasurement` initializer accepts mouth zones and an optional supervised result. `KLKML.framework/KLKML` exports `SupervisedBrushingAppContextImpl<brushing::MouthZone16>::addRawData` with raw data, pause state and a mouth zone as inputs. | The iPhone package contains a local 16-zone guided-processing interface with an explicit zone input, consistent with Android's prompted-zone design. Which handle uses it, where the iOS caller gets that zone, and the rule that awards credit on screen still require observation. |
| Where can historical coverage be processed? | `KLToothbrush` exposes `-[KLBLEStoredBrushingFileRetriever processBrushingFromFile:]` and imports `KLKMLStoredBrushingProcessor`. `KLKML` exports `kml::impl::StoredBrushingProcessorImpl::processBrushing`, `kml::parseStoredBrushingFromBuffer`, `kml::BrushingBuilder::buildFromStoredBrushing` and, separately, `kml::FreeBrushingProcessor::processFullBrushing`. | A phone-side parser and processor for stored brushing files are linked to the Bluetooth framework. The symbols leave open how much zone information a specific handle already encoded and how the displayed historical coverage was derived. |

A search of readable resources and executable ranges in the main iPhone app and its direct frameworks found no literal match for the Android UUID suffix `cfb64e5c34e0` as text or six binary bytes. A UUID could be constructed at runtime or stored in a protected region. Use the Android UUIDs and command sequence as hypotheses for an iOS capture. [Android GATT and file transfer](android-ble.md) · [Android guided scoring](live-zones.md) · [Stored brushing processing](stored-files.md)

The iPhone `KLKML.framework` contains five protected GRU weight files in `GRUWeightFiles/` and six protected configuration files in `ConfigFiles/`, each with a companion initialization-vector file. Per-path SHA-256 values for all 22 files match across the releases. Examples include `gru_data_ce1_cluster_3.0.3.bin.enc` and `zone_validator_1_8.json.enc`. The comparison covers the shipped bytes. Model selection, the contents of the protected files and operation after account retirement remain open.

## Mach-O inspection

The main executable and all direct iPhone frameworks were identified through their own `CFBundleExecutable` values. The table gives the byte length of the encrypted range for the four components used most directly above. Each has one arm64 slice with `LC_ENCRYPTION_INFO_64`, `cryptoff=16384` and `cryptid=1`. Readable imports, exports and method names supply the evidence above. Instruction bodies within the declared encrypted ranges were outside the inspection.

| Main executable or framework | 2.20.0 | 2.19.0 | 2.18.2 |
| --- | ---: | ---: | ---: |
| Colgate | 7,012,352 | 7,094,272 | 7,127,040 |
| KLToothbrush | 573,440 | 573,440 | 557,056 |
| KLGuidedBrushing | 573,440 | 589,824 | 589,824 |
| KLKML | 2,260,992 | 2,211,840 | 2,244,608 |

The full inventory covers 39 executables in 2.20.0 and 38 in each earlier build. All inspected slices have an encryption load command. Only FirebaseAnalytics, GoogleAppMeasurement and GoogleAppMeasurementIdentitySupport have `cryptid=0`. All direct iPhone executables inspected are arm64-only except 2.20.0's MarketingCloudSDK, which also has armv7 and armv7s slices. Watch and extension binaries are outside this table. [Per-executable, per-architecture measurements](../evidence/ios-macho.tsv)

## Reproduce the inspection

From the repository root on macOS, set `IPA_DIR` to a private archive directory outside the checkout. The [Mac handoff](ios-mac-handoff.md) gives the Apple Account and download procedure. The following commands inspect the already downloaded 2.20.0 archive. Repeat for 2.19.0 and 2.18.2. Each extraction uses a fresh private directory and selects only the app payload.

```sh
: "${IPA_DIR:?Set the local archive directory}"
version=2.20.0
ipa="$IPA_DIR/ColgateConnect-$version.ipa"
unzip -tq "$ipa"
python3 tools/inspect_ios_ipa.py "$ipa"

umask 077
scratch=$(mktemp -d)
unzip -qq "$ipa" 'Payload/*' -d "$scratch"
app="$scratch/Payload/Colgate.app"
executable() {
    name=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$1/Info.plist") &&
        printf '%s/%s\n' "$1" "$name"
}
for bundle in "$app" "$app"/Frameworks/*.framework; do
    bin=$(executable "$bundle") || exit 1
    xcrun lipo -archs "$bin"
    xcrun otool -arch all -l "$bin" | grep -E 'architecture |LC_ENCRYPTION_INFO|cryptoff|cryptsize|cryptid'
done

tb=$(executable "$app/Frameworks/KLToothbrush.framework")
guided=$(executable "$app/Frameworks/KLGuidedBrushing.framework")
kml=$(executable "$app/Frameworks/KLKML.framework")
xcrun dyld_info -function_starts "$tb" | grep -E 'ServiceController initWithPeripheral:|KLFilesRetrieverService |sendPopStoredBrushingCommand|processBrushingFromFile:'
xcrun dyld_info -imports "$tb" | grep KLKMLStoredBrushingProcessor
xcrun dyld_info -imports "$guided" | grep -E 'KLKMLSupervisedBrushingAppContext|KLKMLSupervisedRawData'
xcrun dyld_info -exports "$guided" | xcrun swift-demangle | grep 'BrushingRecorderProcessedMeasurement.init'
xcrun dyld_info -exports "$kml" | c++filt | grep -E 'MouthZone16>::addRawData|processFullBrushing|parseStoredBrushingFromBuffer|buildFromStoredBrushing|StoredBrushingProcessorImpl::processBrushing'
(cd "$app/Frameworks/KLKML.framework" && shasum -a 256 ConfigFiles/*.enc ConfigFiles/*.iv GRUWeightFiles/*.enc GRUWeightFiles/*.iv)
```

## Questions for a physical iPhone and brush

These are proposed experiments with Colgate Connect. Use only a spare phone and expendable records. The original app may no longer admit a user or sync, and 2.20.0 [links a local wipe routine](ios-features.md#retirement-and-retrieving-history). Turning off internet access is no guarantee of data retention.

- **Stored sessions and UUIDs.** On a known handle with a recorded firmware version and an empty queue, create one disposable phone-free brushing. Observe service discovery and characteristic operations during an official-app sync, then read the queue count again. Match UUIDs and operation order to the Android trace. A second sync can distinguish a repeatable read from a consumed test record.
- **Guided credit.** With a previously paired phone and Bluetooth enabled, disable internet access and try a session with a recorded sequence of on-prompt and off-prompt movements. Compare credited zones with the prompted zones and record whether the app could start and finish offline.
- **Historical coverage.** With the same phone offline, sync a fresh phone-free test brushing and record when coverage first appears. Compare the bytes retained from that brushing with the displayed summary to distinguish data already encoded by the brush from processing on the phone. An offline result would apply to the tested app, handle, firmware and account state.
