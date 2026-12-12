# Can we preserve the firmware on a hum toothbrush?

**As of December 12, 2026, we can read the installed version on tested Hum Electric handles. We have no verified firmware image or method to copy the running code over Bluetooth.** Colgate [documented in-app updates](https://shop.colgate.com/pages/colgate-connect) under “How to handle firmware update issues.” Its [US support and account deadline](https://shop.colgate.com/pages/colgate-connect-retirement) has passed. We found no public HE1 release list or verified download for firmware 2.0.18.

## What the brush tells us

All three [HE1 handles tested on Windows](bluetooth.md#discovery) reported hardware **3.2** and firmware **2.0.18**. One was reported never paired. That makes a factory-installed copy plausible. We cannot establish how any handle got that version, whether it was ever offered over the air, or whether it was the final release. These observations cover HE1 only.

The version read returns 17 bytes. The inventory also shows the vendor update service (02) and Nordic service FE59. The [Nordic device firmware update (DFU) library](https://github.com/nordicsemi/IOS-DFU-Library) describes sending an update to the device. We found no corresponding operation to export the installed program. The [brushing file commands](android-ble.md#file-transfer-for-he1-and-hb1) retrieve queued recordings. No firmware file type was identified there.

Use the [ordinary connection check](brush-setup.md#check-the-connection) to record a version. Avoid entering update mode or resetting a working brush for preservation. Direct hardware recovery remains untested. It depends on the exact board, controller and whether it permits a non-destructive read.

## What shipped in the apps

We matched each archive against its recorded SHA-256 digest and verified the individual Android APKs inside split bundles. The counts include repeated deliveries and shared files.

| Collection | Scope of the file check | Findings |
| --- | --- | --- |
| [Android inventory](../evidence/android-archives.json) | 38 archives, 33 releases from 1.16.0 to 2.27.0. Checked 128,032 files across 407 APK entries and 54 other files in the bundles. | Firmware-related filenames led to interface resources and `DebugProbesKt.bin`, a Kotlin class with a Java class-file header. No identifiable brush image. |
| [iPhone inventory](../evidence/ios-release-history.tsv) | 71 deliveries, 62 distinct builds from 1.0.2 to 2.20.0. Checked 66,095 files under `Payload/`, excluding `SC_Info/`. | The phone and Watch frameworks included 132 identical copies of `centre25.bin`. Its entire contents fit a numerical table. No identifiable brush image. |

The review checked names, Intel HEX and Motorola S-record text, ZIP containers, Nordic manifest fields, UF2 and DfuSe headers, and possible Cortex-M vector tables at the start of files. It cannot exclude an encrypted, custom-packed or dynamically assembled image. The iPhone executable analysis used readable metadata from the distributed apps.

`centre25.bin` has SHA-256 `ca2bea2298ac5dc3a6c77b0da661924e7de195c3370d911ad363c4d8f555911d`. The 9,160 bytes decode as 1,145 little-endian doubles. Fifteen `-1.0` separators divide 226 five-value rows into 16 groups. The fifth value in every row is an integer. Its precise role remains unknown.

## How the updater gets a file

**Android.** The DEX files contain `/v2/gruware/` through 2.10.0 and `/v3/gruware/` from 2.11.0 in this collection. We traced the latter in 2.17.0 (6825) and 2.27.0 (7002). In `classes4.dex`, `com.kolibree.sdkws.api.gruware.c` declares both a model and hardware lookup and a variant with the serial and installed firmware. The metadata client uses app credentials. The response model distinguishes firmware (`fw`), bootloader, GRU and DSP files. It can carry a link, filename and checksums for each.

In 2.27.0, `api.gruware.i.f` passes the firmware link and filename to the downloader in `classes3.dex` (`jm0.a.e/g`). The app uses a separate HTTP client for the file and saves it under `getCacheDir()/kolibree_cached_files/`. Both releases include a Nordic DFU ZIP transfer path. A link could expire. The presence of the downloader gives no assurance that the service still supplies a package.

On December 12, 2026, one anonymous request to the production v3 catalog for model `he1` and hardware `3.2` returned **HTTP 401 (E01)** for missing client credentials. It returned no catalog or download link. The request contained no serial, account data or app credentials. Availability to an authorized client remains unknown.

**iPhone.** Across all 71 deliveries, the web services framework exposes `ToothbrushUpdateProvider.getToothbrushUpdates` with model, hardware, serial and installed-version inputs. Its cache holds `KLSDKToothbrushUpdateFile` objects with data, model, type, filename and version. The Bluetooth framework exposes `NRFToothbrushUpdater` taking firmware data and references Nordic DFU. In 2.20.0 (69065), the arm64 function labels are at `0x17BBDC` in `KLWebServices` and `0x49598` in `KLToothbrush`, respectively. We could not establish a persistent iPhone cache location.

## When the app checks for an update

An installed app and saved account alone did not expose a way to request firmware in the Android test. The distinction between checking, downloading and installing matters for preservation.

- **Check.** In Android 2.17.0 ARM64, `OtaChecker.kt` in `classes2.dex` observes toothbrush connections. `sq0.n.I` can initiate a check when a connection becomes active. The checks in `sq0.n.l` and `sq0.n.m` use the SDK's `ACTIVE` and `OTA` states. In 2.27.0, `uy0.n.v` in `classes3.dex` likewise requires an eligible connection before requesting metadata. Neither trace identified a way to check using just a saved model.
- **Download.** In 2.17.0, `GruwareRepositoryImpl` in `classes4.dex` handles HTTP 204 as an empty result. With a populated response, `i.h` and `i.f` can pass the offered firmware to the file cache. In `classes3.dex`, `ud0.a.g` can reuse a nonempty file or download it while preparing the result. A package can therefore arrive before the user presses **Start update**, and a cache hit can leave no new file transfer to observe.
- **Install.** The 2.17.0 start screen has a separate action. `StartOtaViewModel.V7` checks for a live connection. All 38 Android base packages include error labels for inactive connection, charging, battery and missing update data. The labels alone cannot establish the exact rules in every version. The [publisher's instructions](https://shop.colgate.com/pages/colgate-connect) describe a nearby brush and an explicit update action.

On December 12, 2026, an offline test copy of the stock 2.17.0 emulator opened **Devices → No devices yet**. Adding a device with virtual Bluetooth enabled prompted the user to wake the brush. The troubleshooting screen reported no device found. There was no update control on those screens. This test did not exercise a connected handle, a live catalog request or a firmware transfer.

The 38 archived Android base manifests target API levels 31–36. None declares a debuggable build or a custom Network Security Configuration. Under [Android's default trust settings](https://developer.android.com/privacy-and-security/security-config), installing a user certificate in this emulator alone would not establish app trust. This manifest check leaves custom in-app TLS behavior unverified.

## Where to look next

1. Preserve a phone that actually downloaded a brush update. Avoid launching or reinstalling Colgate Connect or clearing its cache. A [retirement screen test](android-retirement-test.md) triggered data loss even offline.
2. On an existing, readable copy of Android app data, look under the private `com.colgate.hum` cache for `kolibree_cached_files/`. An APK alone lacks the phone's downloaded cache. A computer backup of an iPhone can contain update diagnostics, but [Apple excludes standard cache and temporary directories from backups](https://developer.apple.com/library/archive/documentation/FileManagement/Conceptual/FileSystemProgrammingGuide/FileSystemOverview/FileSystemOverview.html).
3. If a file survives, keep the original, its SHA-256, the model and hardware revision, and any accompanying version and checksum metadata together privately. A vendor-supplied package for the exact hardware would also be valuable. An update may contain only part of the installed software. Preserve it without flashing it.
