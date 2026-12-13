# Can we preserve the firmware on a hum toothbrush?

**As of December 13, 2026, we can read the installed version on tested Hum Electric handles. We have no verified firmware image or method to copy the running code over Bluetooth.** Colgate [documented in-app updates](https://shop.colgate.com/pages/colgate-connect) under “How to handle firmware update issues.” Its [US support and account deadline](https://shop.colgate.com/pages/colgate-connect-retirement) has passed. We found no public HE1 release list or verified download for firmware 2.0.18.

## What the game recovery tells us about firmware

The [game recovery](game-asset-search.md#catalog-evidence) worked in two steps. One investigation obtained a list of files. Another downloaded the listed files and verified their contents. The Android firmware client also separates the lookup from the transfer. The missing evidence for HE1 is an **actual update offer** with a matching file, or a surviving copy of the download.

- **Delivery evidence.** A [February 2024 report by haxrob](https://haxrob.net/iot/gamified-tooth-brushing/) shows a Colgate mandatory update prompt. The next screenshot, under the 4:47 PM entry, shows a firmware GET to Amazon S3 with a signature and expiry. This is consistent with a [time-limited download link](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html). The filename is obscured. The screenshot shows the request only. It establishes neither a completed download nor the model, firmware version or present availability. The 12 game addresses worked without a signature. We cannot assume firmware files share that behavior.
- **Public documentation.** [Baracoda's account of manufacturing hum](https://baracoda.com/resources/customer-stories/colgate) describes arranging for partners to embed firmware. It gives no build numbers. [Kolibree announced a firmware change for games in 2016](https://www.prnewswire.com/news-releases/kolibrees-new-toothbrush-games-and-features-help-smart-families-brush-better-300198415.html). That earlier product announcement cannot establish an HE1 release.
- **Published developer interface.** The [Kolibree Connect OpenAPI document](https://api.p.kolibree.com/oas/api/v1/openapi.json) retrieved on December 13 identifies itself as version 1.1.2 (54,855 bytes, SHA-256 `c408ae916c2a3f6e20ec3abc64b59b7ad6fdf354b8ae41296c6f155811021bb8`). Its 15 paths include no firmware download or release history. The `firmware_version` example `1.2.3` describes a field. It is not evidence of a release. The game lookup is also absent, so the document is incomplete as a description of the stock app.

The Linux investigation reported that one app configuration could obtain the game list on December 13. It cannot establish permission or eligibility for a firmware update. We did not reuse embedded client credentials, request a signed firmware link, contact the file store or change a brush. Preserve actual files and metadata together when available. A saved signed URL can expire and should stay private.

## What the brush tells us

All three [HE1 handles tested on Windows](bluetooth.md#discovery) reported hardware **3.2** and firmware **2.0.18**. One was reported never paired. That makes a factory-installed copy plausible. We cannot establish how any handle got that version, whether it was ever offered over the air, or whether it was the final release. These observations cover HE1 only.

The version read returns 17 bytes. On all three handles in normal mode, vendor service `02` exposed characteristic `02` with **write** only. Nordic service `FE59` exposed `8ec90003-f315-4f60-9fb8-838830daea50` with **write** and **indicate**. Neither characteristic exposed a GATT read. These are service discovery results only. We did not exercise either update interface or inspect bootloader mode.

The [Nordic device firmware update (DFU) library](https://github.com/nordicsemi/IOS-DFU-Library) describes sending an update to the device. We found no corresponding operation to export the installed program. The [brushing file commands](android-ble.md#file-transfer-for-he1-and-hb1) retrieve queued recordings. No firmware file type was identified there.

Use the [ordinary connection check](brush-setup.md#check-the-connection) to record a version. Avoid entering update mode or resetting a working brush for preservation. Direct hardware recovery remains untested. It depends on the exact board, controller and whether it permits a non-destructive read.

## What shipped in the apps

On December 13 we checked **141 archives** against the inventories at [e300927](https://github.com/qayshp/hum-local/commit/e300927) on the Mac with Python 3.14. We matched each archive against its recorded SHA-256 digest and verified the individual Android APKs inside split bundles. The 282,534 file entries below include repeated deliveries and shared files.

| Collection | Scope of the file check | Findings |
| --- | --- | --- |
| [Earlier Android inventory](../evidence/legacy-android-games.tsv) | 16 Kolibree and 16 earlier Colgate archives. Checked 88,349 files in 70 APK entries and four other files in the bundles. | Thirty copies of `centre.bin` matched the iPhone table below byte for byte. The other two `.bin` files were `DebugProbesKt.bin`. No identifiable brush image. |
| [Android inventory](../evidence/android-archives.json) | 38 archives, 33 releases from 1.16.0 to 2.27.0. Checked 128,032 files across 407 APK entries and 54 other files in the bundles. | Firmware-related filenames led to interface resources and `DebugProbesKt.bin`, a Kotlin class with a Java class-file header. No identifiable brush image. |
| [iPhone inventory](../evidence/ios-release-history.tsv) | 71 deliveries, 62 distinct builds from 1.0.2 to 2.20.0. Checked 66,095 files under `Payload/`, excluding `SC_Info/`. | The phone and Watch frameworks included 132 identical copies of `centre25.bin`. Its entire contents fit a numerical table. No identifiable brush image. |

The review checked names, Intel HEX and Motorola S-record text, ZIP containers, Nordic manifest fields, UF2 and DfuSe headers, and possible Cortex-M vector tables at the start of files and five additional offsets. ZIP signatures inside Android code, a compression library and iOS ZIPFoundation did not parse as archives. A search of readable strings for update filenames, HTTP file links and the historical storage host yielded no verified package address. It cannot exclude encrypted or custom-packed data, dynamically assembled links or files downloaded after installation. The iPhone executable analysis used readable metadata from the distributed apps.

`centre25.bin` has SHA-256 `ca2bea2298ac5dc3a6c77b0da661924e7de195c3370d911ad363c4d8f555911d`. The 9,160 bytes decode as 1,145 little-endian doubles. Fifteen `-1.0` separators divide 226 five-value rows into 16 groups. The fifth value in every row is an integer. Its precise role remains unknown.

### What the older Android apps add

Among the 32 older base packages, **28** contain a v1 firmware reference and **22** a v2 update reference. Eighteen have both. Counting only exact strings missed four Kolibree builds (225, 238, 246 and 254) where the v1 path begins a longer string. Reading the DEX string tables confirmed 24 standalone and four longer matches. The same 22 packages with v2 also have the cache directory name used by later hum releases. These are static references. They do not show whether the service was used or supported HE1.

In Colgate Connect **1.0.6 (1848)**, Android SDK Build Tools 36.0.0 `dexdump` shows `FirmwareUpdateResponse` reading `fw` and `link` in `classes2.dex`. The file wrappers include Ara and E1. The later hum app identifies Connect E1 and Hum Electric HE1 separately. Do not infer compatibility from similar names.

We found `bootloader.bin` and `bootloader.hex` inside compiled code in 28 of the older packages and all 38 hum forms. In 1.0.6 these strings are constants in Nordic's `ArchiveInputStream` in `classes3.dex`. They describe filenames that the library can read inside an update ZIP. Neither file was present in the installers.

<details>
<summary>Recheck the older package counts and matching table offline</summary>

Use Python 3.11+ at the repository root. Ask the archive holder privately for authorized access to all 32 original deliveries. The [19-game ZIP](game-asset-search.md#preserving-the-binaries) alone is insufficient. Use copies named `package-code.format` from the TSV, for example `com.colgate.colgateconnect-1848.apk`. Save this snippet outside the checkout and pass the directory as its only argument. It reads the installers without launching them. This narrower check verifies the table and selected markers across all APKs, without repeating the image format or disassembly review.

```python
import csv, hashlib, io, sys, zipfile
from collections import Counter
from pathlib import Path

totals = Counter()
table = "ca2bea2298ac5dc3a6c77b0da661924e7de195c3370d911ad363c4d8f555911d"
with open("evidence/legacy-android-games.tsv", encoding="utf-8") as index:
    for row in csv.DictReader(index, delimiter="\t"):
        path = Path(sys.argv[1]) / "{package}-{code}.{format}".format(**row)
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != row["sha256"]:
                sys.exit(f"Unexpected archive: {path.name}")
        flags = set()
        with zipfile.ZipFile(path) as outer:
            parts = [n for n in outer.namelist() if n.endswith(".apk")]
            if path.suffix == ".apk":
                parts = [None]
            if len(parts) != int(row["apks"]):
                sys.exit(f"Unexpected APK count: {path.name}")
            for part in parts:
                totals["apks"] += 1
                with zipfile.ZipFile(io.BytesIO(outer.read(part)) if part else path) as apk:
                    for entry in apk.infolist():
                        if entry.is_dir():
                            continue
                        totals["files"] += 1
                        if entry.filename.endswith("centre.bin"):
                            if hashlib.sha256(apk.read(entry)).hexdigest() != table:
                                sys.exit(f"Different table: {path.name}")
                            totals["tables"] += 1
                        if entry.filename.endswith(".dex"):
                            data = apk.read(entry)
                            if b"/v1/firmware/" in data:
                                flags.add("v1")
                            if b"/v2/gruware/" in data:
                                flags.add("v2")
        totals["archives"] += 1
        totals.update(flags)
        totals["both"] += len(flags) == 2
print(dict(totals))
```

The December 13 run yielded 32 archives, 70 APKs, 88,349 files, 30 matching tables, 28 v1, 22 v2 and 18 with both markers.

</details>

## How the updater gets a file

**Android hum.** The DEX files contain `/v2/gruware/` through 2.10.0 and `/v3/gruware/` from 2.11.0 in the 38 `com.colgate.hum` forms. We traced the latter in 2.17.0 (6825) and 2.27.0 (7002). In `classes4.dex`, `com.kolibree.sdkws.api.gruware.c` declares both a model and hardware lookup and a variant with the serial and installed firmware. The metadata client uses app credentials. The response model distinguishes firmware (`fw`), bootloader, GRU and DSP files. It can carry a link, filename and checksums for each.

**Version numbers that could mislead a search.** In 2.17.0 ARM64 `classes3.dex`, `DspStatePayloadParser.kt` (`gl0.c$a`) compares a firmware version with **2.0.12** to select parsing behavior. In 2.27.0 `classes3.dex`, `uy0.b.m` uses **2.2.5** in a check specific to **Connect E2** (`if0.i.A`, CE2). Hum Electric is `if0.i.Y` (HE1). Neither constant establishes a published HE1 update.

In 2.27.0, `api.gruware.i.f` passes the firmware link and filename to the downloader in `classes3.dex` (`jm0.a.e/g`). The app uses a separate HTTP client for the file and saves it under `getCacheDir()/kolibree_cached_files/`. Both releases include a Nordic DFU ZIP transfer path. A link could expire. The presence of the downloader gives no assurance that the service still supplies a package.

On December 12, 2026, one anonymous request to the production v3 catalog for model `he1` and hardware `3.2` returned **HTTP 401 (E01)** for missing client credentials. It returned no catalog or download link. The request contained no serial, account data or app credentials. Availability to an authorized client remains unknown.

**iPhone.** Across all 71 deliveries, the web services framework exposes `ToothbrushUpdateProvider.getToothbrushUpdates` with model, hardware, serial and installed-version inputs. Its cache holds `KLSDKToothbrushUpdateFile` objects with data, model, type, filename and version. The Bluetooth framework exposes `NRFToothbrushUpdater` taking firmware data and references Nordic DFU. In 2.20.0 (69065), the arm64 function labels are at `0x17BBDC` in `KLWebServices` and `0x49598` in `KLToothbrush`, respectively. We could not establish a persistent iPhone cache location.

## What the client authenticates

The firmware service is a compatibility catalog. The app asks whether a particular brush should receive a package. It can then fetch an offered file separately. Calling this a public archive would imply that an arbitrary past version can be downloaded. We found no evidence of that capability.

| Question | Evidence | Limit |
| --- | --- | --- |
| Which brush is the check about? | The normal Android check includes model, hardware revision, serial and current firmware. The service declaration also has a model and hardware variant. Historical iPhone diagnostics confirm the four inputs on actual requests. | Two declared inputs in one variant do not establish an accessible manual lookup or a way to dispense with a brush. |
| How does the app identify itself? | In Android 2.17.0 and 2.27.0 the metadata request goes through the app's shared HTTP client. Its configuration handles app identification and a client signature. The anonymous server error specifically identified missing client identification or signature. | The 401 came from a request without client credentials. It provides no evidence that Colgate revoked or rejected a genuine installation's credentials. |
| Does a signed-in account matter? | The Android client also supports account tokens through its authentication layer. The [sign-in and game catalog study](android-games.md#android-2170-sign-in-catalog-and-bundle-loading) describes the separate account flow. | A configured token handler cannot tell us whether a particular firmware request carried a token or whether this catalog requires one. No authenticated Android firmware request was captured. |
| How would the file be authorized? | The metadata response can supply a file link. The Android downloader uses a separate HTTP client and checks its local cache. | No firmware link was recovered. Its lifetime, access requirements and contents remain unknown. |

**Eight historical checks.** The December 12 review of an encrypted iPhone backup matched 36 occurrences across 31 Colgate diagnostic files to their own requests. This supersedes the four complete requests visible in earlier, truncated excerpts. Grouping by recorded date and request URL removed 28 repeats without conflicting statuses. The eight distinct checks covered November 2024 (five), December 2024 (two) and August 2026 (one). All were for HE1 hardware 3.2 already running 2.0.18. All recorded [204 No Content](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.3.5). Seven had empty response fields and one omitted the field. No offer or file reference was recovered. The December 13 follow-up checked the private aggregate report without reopening the backup.

**A different HTTP outcome.** The later anonymous lookup received [401 Unauthorized](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.2). It did not establish update eligibility. The two observations differ in date, client context and inputs. Neither establishes what an authorized client would receive today or what an older firmware version would have been offered.

**How we checked.** For every archived Android hum base package we compared the manifest version and build to the [archive index](../evidence/android-archives.json) and checked the DEX string tables for the catalog path, cache directory and update errors. Eighteen forms reference v2 and twenty reference v3. All 38 have the cache name. We also reviewed the disassembly of the 2.17.0 ARM64 and 2.27.0 bases. Both catalog implementations reference the response models, handle 204 and call a separate file service that checks cached file length. These are static observations. Source names can disappear in optimized builds. A matching string cannot establish that a network transaction occurred.

## When the app checks for an update

An installed app and saved account alone did not expose a way to request firmware in the Android test. The distinction between checking, downloading and installing matters for preservation.

- **Check.** In Android 2.17.0 ARM64, `OtaChecker.kt` in `classes2.dex` observes toothbrush connections. `sq0.n.I` can initiate a check when a connection becomes active. The checks in `sq0.n.l` and `sq0.n.m` use the SDK's `ACTIVE` and `OTA` states. In 2.27.0, `uy0.n.v` in `classes3.dex` likewise requires an eligible connection before requesting metadata. Neither trace identified a way to check using just a saved model.
- **Download.** In 2.17.0, `GruwareRepositoryImpl` in `classes4.dex` handles HTTP 204 as an empty result. With a populated response, `i.h` and `i.f` can pass the offered firmware to the file cache. In `classes3.dex`, `ud0.a.g` can reuse a nonempty file or download it while preparing the result. A package can therefore arrive before the user presses **Start update**, and a cache hit can leave no new file transfer to observe.
- **Install.** The 2.17.0 start screen has a separate action. `StartOtaViewModel.V7` checks for a live connection. All 38 Android hum base packages include error labels for inactive connection, charging, battery and missing update data. The labels alone cannot establish the exact rules in every version. The [publisher's instructions](https://shop.colgate.com/pages/colgate-connect) describe a nearby brush and an explicit update action.

On December 12, 2026, an offline test copy of the stock 2.17.0 emulator opened **Devices → No devices yet**. Adding a device with virtual Bluetooth enabled prompted the user to wake the brush. The troubleshooting screen reported no device found. There was no update control on those screens. This test did not exercise a connected handle, a live catalog request or a firmware transfer.

The 38 archived Android hum base manifests target API levels 31–36. None declares a debuggable build or a custom Network Security Configuration. Under [Android's default trust settings](https://developer.android.com/privacy-and-security/security-config), installing a user certificate in this emulator alone would not establish app trust. This manifest check leaves custom in-app TLS behavior unverified.

## Where to look next

1. Preserve a phone that actually downloaded a brush update. Avoid launching or reinstalling Colgate Connect or clearing its cache. A [retirement screen test](android-retirement-test.md) triggered data loss even offline.
2. On an existing, readable copy of Android app data, look under the private `com.colgate.hum` cache for `kolibree_cached_files/`. An APK alone lacks the phone's downloaded cache. A computer backup of an iPhone can contain update diagnostics, but [Apple excludes standard cache and temporary directories from backups](https://developer.apple.com/library/archive/documentation/FileManagement/Conceptual/FileSystemProgrammingGuide/FileSystemOverview/FileSystemOverview.html).
3. If a file survives, keep the original, its SHA-256, the model and hardware revision, and any accompanying version and checksum metadata together privately. A vendor-supplied package for the exact hardware would also be valuable. An update may contain only part of the installed software. Preserve it without flashing it.
