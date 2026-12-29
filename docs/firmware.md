# Can we preserve the firmware on a hum toothbrush?

**On December 13, 2026, we verified two [privately recovered update packages](#verified-update-packages) for an HE1 hardware 3.2 catalog result and an [older Connect M1 application](#older-comparison-package). We still have no demonstrated way to copy the running code over Bluetooth.** Colgate [documented in-app updates](https://shop.colgate.com/pages/colgate-connect) under “How to handle firmware update issues.” Its [US support and account deadline](https://shop.colgate.com/pages/colgate-connect-retirement) has passed. For a saved installation, see [which files to preserve](#bootloader-evidence) before opening Connect.

## How the investigation unfolded

Three questions shaped the search. **What is installed? What did the service distribute? Can we read the code?** Each required different evidence. The original fieldwork ran through December 13, 2026. We reviewed the later branch corrections and rechecked the packages on December 25. The [three-model case study](parallel-ai-firmware.md) records who found each result, when it entered Git and where the investigations influenced one another.

**Start with the handles.** On December 2 the Surface read firmware 2.0.18 and hardware 3.2 on [three physical HE1s](#what-the-brush-tells-us). One was reportedly never paired. A factory-installed copy was plausible. The exposed update interfaces offered no straightforward way to read the program back. A version number gave us a target for an archive search.

**Look where an update might have survived.** On December 12–13 the Mac review found no recognizable package among [141 app deliveries](#what-shipped-in-the-apps). The iPhone backup yielded [eight distinct historical checks](#what-the-client-authenticates) from 2024 and 2026, all with no update offered for 2.0.18. Android code explained why a clean installer or backup might contain nothing. Connect could download on an eligible connection, keep the file in a cache and install it later. Public reports and the [250RC test sample](#a-documented-earlier-rechargeable-sample) gave leads without verified HE1 bytes.

**Separate the lookup from the transfer.** The [GoPirate recovery](#what-the-game-recovery-tells-us-about-firmware) suggested looking for the offer first. An anonymous request lacked app identification. The [Linux investigation](#linux-catalog-evidence) reached a different check for an account session. The Surface virtual brush then let the Mac pair stock Connect with a simulated HE1 whose queue was empty. [Two online trials](#virtual-he1-in-the-stock-app) showed a connection without a visible offer. A [later isolated test](#isolated-android-connection-observation) counted attempts to reach the API but blocked them locally. None establishes what the firmware service would have answered.

**Recover the HE1 pair.** FreeBuff's separate Mac investigation reported a successful authenticated check. The same model and hardware received different outcomes depending on the supplied current version. A placeholder produced [two update packages](#verified-update-packages). Codex checked those exact downloads offline. Their contents explained the apparent hash discrepancy once the stored digest was read in reverse byte order. Both signatures verified under a single candidate key. The HE1 program images remain unreadable.

**Find a comparison outside HE1.** FreeMilk followed a legacy client to [Connect M1 firmware 0.11.1](#older-comparison-package). Codex downloaded the named file separately. The readable M1 application verified under the key already recorded for HE1. Older and newer clients used different model labels and shared updater code. Those observations support a signing relationship across products, while the [three-image comparison](firmware-inspection.md#connect-m1-and-he1) leaves compatibility and decryption unresolved.

**Check what survived review.** FreeBuff's [December 15 correction](https://github.com/qayshp/hum-local/blob/1fde4a98670373c4b26d2d92624ffa6ea3c8905b/docs/firmware-provenance-corrections.md) confirmed the digest order on both HE1 files, distinguished the two image size fields and narrowed the catalog claim below. The [offline comparison on main](firmware-inspection.md#verification-history) confirmed the archives again. No additional release surfaced in these records.

For preservation today, [keep a previously used phone and its cache intact](#where-to-look-next). No experiment here installed an update on a brush. Current service availability, the installed HE1 bootloader and a complete release history remain unknown.

## Verified update packages

**[Can we read the images?](firmware-inspection.md)** We verified both ZIPs and matched the descriptor digests to the payloads. The roles of fields 10 and 11 remain uncertain. Both signatures verify with the same candidate public key. Publisher attribution and plaintext remain open.

**Catalog evidence.** The [FreeBuff Mac report at `4ed4b3e`](https://github.com/qayshp/hum-local/blob/4ed4b3e2196b856eab39b1b5fffe7775cf99edb0/evidence/firmware-catalog-success.json) records seven authenticated outcomes. The source was a verified copy of the December 11 Android guest, Connect 2.17.0 (6825), Android 16 Play ARM64 revision 7, Emulator 36.1.9. The local inspection reportedly left all 40 saved files intact. An online session refresh rotated account state. Treat that saved session as potentially stale. Codex did not repeat the account transactions.

| Reported HE1 hardware 3.2 context | Count | Result |
| --- | ---: | --- |
| Model and hardware only | 1 | HTTP 204, no offer |
| Model, hardware and serial with current firmware 2.0.18 | 1 | HTTP 204, no offer |
| Same four inputs with caller-supplied version 0.0.0 | 1 | HTTP 200, application and bootloader below |
| Alternate field names | 4 | HTTP 400 validation failures |

**What the 204 establishes.** The two-input request passed name validation without an offer. The response cannot tell us whether the service used both values to decide eligibility. The four-input comparison changed the reported current version. It did not isolate the effect of the serial number or demonstrate a way to select a specific download. These are historical results from the newer catalog. The [legacy service](#freemilk-and-the-legacy-service) used a different client and model list.

No handle reported 0.0.0. The service marked the firmware active, non-beta and optional. The bootloader was non-beta. Neither GRU nor DSP had an offered file. The firmware CRC fields were null. The corrected report dropped an earlier three-input 204 without a saved result. The seven entries describe one investigation, with no evidence of exhaustiveness or of a physical brush receiving an offer.

**Independent file check.** Codex found the original ZIPs in the FreeBuff workspace on the Mac. The check used `c79ba48` as its base and was recorded in `e041c90`. Both passed ZIP integrity checks. Their lengths, SHA-256 values and all four binary member digests matched the report. Each manifest names an `encrypted.bin` and an `encrypted.dat`. We checked both manifest roles, calculated their SHA-256 values and verified separate private copies outside that workspace. See the [complete file and member inventory](../evidence/firmware-packages.json).

| Catalog version | ZIP file | Bytes | Manifest role |
| --- | --- | ---: | --- |
| Firmware 2.0.18 | `pmm-ce2-2.0.18.zip` | 156,056 | `application` |
| Bootloader 3.0.9 | `pmm-bootloader-ce2-3.0.9.zip` | 24,759 | `bootloader` |

Both filenames contain `ce2`. Retain the original names and the reported HE1 query together. [Historical model labels](#what-the-client-authenticates) can differ. The packages do not establish interchangeability, the installed bootloader, the full set of releases or the content of any particular handle. The hashes identify these bytes. They do not verify a publisher signature. No decryption, physical connection or installation was part of this check.

For the [offline package check](firmware-inspection.md#repeat-the-package-checks), ask the archive owner for access to the two ZIPs through a private channel. On a local copy, compare each ZIP’s size and SHA-256 with the inventory, run `python -m zipfile -t FILE.zip` and compare each uncompressed member with its recorded size and hash. Keep the files, account material and temporary links out of Git. The [two earlier stock-app trials](#virtual-he1-in-the-stock-app) remain separate observations with unknown HTTP outcomes.

### Older comparison package

**Connect M1 firmware 0.11.1 recovered on December 13, 2026 (Pacific).** The [FreeMilk search log](firmware-search-log.md) records an older catalog offer for `KLTB003`. The log uses December 14 UTC. Its [clock discrepancy](parallel-ai-firmware.md#when-evidence-crossed-between-sessions) prevents minute-level ordering. Working from `424ca18`, Codex independently followed the reported HTTPS file link. It returned HTTP 200 without account data or a signed query. We did not repeat the catalog requests. The ZIP matched the reported 283,588 bytes and SHA-256. The response's Last-Modified value was February 7, 2018. Release date and current availability remain unknown.

We preserved `pmm-kltb003-0.11.1-gru_data_pmm_20.0.2.zip` privately. The [M1 inventory](../evidence/firmware-kltb003.json) lists its three members. The manifest has **one application and no separate bootloader**. The GRU suffix and a bootloader version format string in the image do not establish additional firmware releases.

For stored brushings, the [M1 service map](firmware-inspection.md#which-history-service-is-in-the-readable-firmware) includes the older Brushing service 05. The HE1 uses Files service 06. We cannot infer how to select the next HE1 recording from the M1 protocol. [Pending queue experiments](android-ble.md#compare-read-orders-on-a-spare)

Three observations separate this sample from the HE1 packages.

- [Kolibree 2.11.2 (282)](../evidence/legacy-android-games.tsv), `classes.dex`, initializes `CONNECT_M1`, `Connect M1` and `KLTB003` together at `0x42b6f8`–`0x42b700` in `ToothbrushModel`. We checked the inventory hash and disassembly independently.
- The image itself contains the NUL-terminated string `Connect_M1` at file offset `0x21294`.
- Connect 2.17.0 and 2.27.0 call M1 `CM1` and Hum Electric `HE1`. Their [shared updater implementation](firmware-inspection.md#he1-updater-selection) explains the KLTB003 class name on the HE1 path.

The [comparison of all three signatures and images](firmware-inspection.md#connect-m1-and-he1) links the signed packages across products. We still have no earlier HE1 firmware or bootloader ZIP. A package for one model gives no assurance it can run on another. Keep the M1 file separate and offline.

### Search for additional versions

**December 13, 2026 · Mac, search begun from `424ca18`, consolidated in `87b720f`.** The three ZIPs above are the verified set. The catalog responses describe eligibility given an installed version. We have no documented way to select a historical build. The [250RC sample on 1.6.4](#a-documented-earlier-rechargeable-sample) remains a version lead. It used hardware 3.1. The [Android thresholds](#how-the-updater-gets-a-file) and [emulator bootloader version](#distinguish-a-saved-version-from-a-file) do not identify recoverable releases.

| Source | Result and limits |
| --- | --- |
| [141 app archives](#what-shipped-in-the-apps) | Rechecked inventory SHA-256 values and scanned 282,534 entries, including names and decompressed contents. Neither package format surfaced. We looked for the known signed packet prefixes, the SHA-256 submessage header `42 24 08 03 12 20`, HE1 field 10's nested 7- and 16-byte layout, payload and descriptor names, and the first 32 M1 image bytes. The known packages served as positive controls. Differently wrapped or encrypted data can evade this check. |
| Android name matches | In Kolibree builds 266 and 267, `Connect_M1` occurs in `ToothbrushModel` in `classes.dex`. In 254, the `KolibreeMainApp` match was a constructor constant alongside `KLTB002`. None was a packaged image. |
| iOS versioned files | CE2 3.0.3, 3.0.4 and 3.0.6 occurred in 3, 2 and 66 deliveries respectively. Their 328,560-byte files under `GRUWeightFiles` have companion IVs. They are [scoring resources](native-coverage.md#comparison-with-iphone-and-watch-packages). |
| Preserved December 11 Android 2.17.0 guest | On temporary copies of four userdata/cache files and three saved memory files, the HE1 search found no full signed packet marker, nested layout or package filenames. Two short prefix matches failed the nested layout check. We checked the copy hashes and rechecked the originals against the preservation manifest. No boot, mount or account access. Encryption, compression and fragmentation limit raw byte searches. |
| Published sources | Searches for the application and bootloader filenames and [Colgate support materials](https://shop.colgate.com/pages/colgate-connect) yielded no further file. The [Wayback CDX index](https://github.com/internetarchive/wayback/tree/master/wayback-cdx-server) returned zero distinct HTTP 200 captures for the reported M1 download host's `/fw/` prefix. [Common Crawl](https://index.commoncrawl.org/) returned no records in `CC-MAIN-2026-47`. Requests for `2018-51` and `2020-50` ended in HTTP 504. Archive coverage is incomplete. |

The [250RC report](#a-documented-earlier-rechargeable-sample) also gives Canadian certification `22847-250RC`. A [Canadian equipment register](https://ised-isde.canada.ca/site/certification-engineering-bureau/en/wireless-program/radio-equipment-list-rel) lookup yielded no usable firmware identification. This leaves the Canadian version unresolved.

The most useful next input is an already [preserved update cache](#where-to-look-next) with a different ZIP digest, model and version metadata. Keep it separate from the three known files. The [offline verifier](firmware-inspection.md#repeat-the-package-checks) rejects unfamiliar ZIPs by design. A mismatch requires a new inventory and independent checks before drawing conclusions about version or model.

### Descriptor digest byte order

**December 13, 2026 · Mac, based on `9464bc4`, recorded in `e708732`.** The [FreeBuff analysis at `a7d693a`](https://github.com/qayshp/hum-local/blob/a7d693a3957d54dbcb22685235fa5ceb835aefb0/docs/firmware-package-analysis.md#the-descriptor) correctly recorded the raw digests and a mismatch in direct order. Its inference that the descriptor hashes different content does not hold. **In both packages the 32 bytes are exactly the SHA-256 of the shipped `encrypted.bin`, stored in reverse byte order.** Reverse the digest bytes once. Leave the payload untouched.

We independently parsed the two private `encrypted.dat` files as protobuf wire data using the reported field numbers. Under fields 2 → 1 → 2, the packed versions were `0x02000012` and `0x03000009`. Field 7 (`app_size`) of the application and field 6 (`bl_size`) of the bootloader matched the respective payload lengths of 155,412 and 24,116 bytes. The [other slot](firmware-inspection.md#he1-package-measurements) was zero in each case. Field 8 contained a type value of 3 and a 32-byte value in subfield 2. Both 32-byte digests start at offset 36 within their descriptors, immediately after `42 24 08 03 12 20`. These offsets apply only to the two hash-identified files.

**Check all three records with no private files.** From the repository root use Python 3.11+ to compare each recorded image hash with its descriptor in both orders. The M1 message is shorter and names a different image. The last test flips one bit in memory. It must break the match. This checks the published measurements against each other. Only the [private archive checks](firmware-inspection.md#repeat-the-package-checks) read actual image bytes and verify signatures.

```python
import json
from pathlib import Path

root = Path("evidence")
he1 = json.loads((root / "firmware-packages.json").read_text())["files"]
m1 = json.loads((root / "firmware-kltb003.json").read_text())["package"]
for package in [*he1, m1]:
    image, = (e for e in package["entries"] if e["name"].endswith(".bin"))
    descriptor = package["descriptor"]
    digest = bytes.fromhex(descriptor["digest_hex"])
    expected = bytes.fromhex(image["sha256"])
    if descriptor["image_bytes"] != image["bytes"] or len(digest) != 32:
        raise ValueError("Inconsistent length")
    if digest == expected or digest[::-1] != expected:
        raise ValueError("Unexpected digest order")
    changed = bytes([digest[0] ^ 1]) + digest[1:]
    if changed[::-1] == expected:
        raise ValueError("One-bit change went undetected")
    print(package["file"], "reversed match, changed digest rejected")
```

For the two HE1 ZIPs, verify the archive hashes first, then compare `encrypted.dat` bytes `[36:68]` with `hashlib.sha256(payload).digest()[::-1]` where `payload` is the uncompressed `encrypted.bin` member. A second reviewer reproduced the comparison from the [other inventory](https://github.com/qayshp/hum-local/blob/a7d693a3957d54dbcb22685235fa5ceb835aefb0/evidence/firmware-package-analysis.json) and our payload hashes. This establishes internal consistency. The [later signature comparison](firmware-inspection.md#what-the-signatures-establish) found a common verification key for both descriptors. This check does not reveal plaintext or establish device compatibility.

## What the game recovery tells us about firmware

The [game recovery](game-asset-search.md#catalog-evidence) worked in two steps. One investigation obtained a list of files. Another downloaded the listed files and verified their contents. The Android firmware client also separates the lookup from the transfer. The [recovered packages](#verified-update-packages) now let us compare the catalog description with the files themselves.

- **Delivery evidence.** A [February 2024 report by haxrob](https://haxrob.net/iot/gamified-tooth-brushing/) shows a Colgate mandatory update prompt. The next screenshot, under the 4:47 PM entry, shows a firmware GET to Amazon S3 with a signature and expiry. This is consistent with a [time-limited download link](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html). The filename is obscured. The screenshot shows the request only. It establishes neither a completed download nor the model, firmware version or present availability. The 12 game addresses worked without a signature. We cannot assume firmware files share that behavior.
- **Public documentation.** [Baracoda's account of manufacturing hum](https://baracoda.com/resources/customer-stories/colgate) describes arranging for partners to embed firmware. It gives no build numbers. [Kolibree announced a firmware change for games in 2016](https://www.prnewswire.com/news-releases/kolibrees-new-toothbrush-games-and-features-help-smart-families-brush-better-300198415.html). That earlier product announcement cannot establish an HE1 release.
- **Published developer interface.** The [Kolibree Connect OpenAPI document](https://api.p.kolibree.com/oas/api/v1/openapi.json) retrieved on December 13 identifies itself as version 1.1.2 (54,855 bytes, SHA-256 `c408ae916c2a3f6e20ec3abc64b59b7ad6fdf354b8ae41296c6f155811021bb8`). Its 15 paths include no firmware download or release history. The `firmware_version` example `1.2.3` describes a field. It is not evidence of a release. The game lookup is also absent, so the document is incomplete as a description of the stock app.

The Linux investigation reported that one app configuration could obtain the game list on December 13. It cannot establish permission or eligibility for a firmware update. The independent file review used the existing downloads offline. Preserve actual files and metadata together when available. A saved signed URL can expire and should stay private.

### Did haxrob publish the files?

We found **no public follow-up containing a firmware image or bootloader** in the December 13 search. In [post 6 of the thread](https://threadreaderapp.com/thread/1756168235635110288), haxrob mentions an opportunity to save firmware. The later posts show brush communication and discuss app privacy. They leave open whether the author saved a copy.

The [lead photo](https://haxrob.net/_astro/brush.Dsn09U7D_Z1aLPy1.webp) shows Pulse packaging. Its design matches the [Pulse Adopt Series 1 manual](https://fccid.io/2AL5Y-A2000C/User-Manual/A2000C-US-Manual-2022-copy-6346866.pdf). The [author's model table](https://haxrob.net/_astro/GGCxXk0asAAjnaG.CMHCfzJJ_1Y0n6Y.webp) and Android 2.27.0 `if0.i` distinguish Pulse (LC2), [Pulse Series 2](https://fccid.io/2AL5Y-S2000C/User-Manual/S2000C-US-Manual-2022-copy-6346903.pdf) (CE3), hum Smart Rhythm (LC1) and Hum Electric (HE1). **Pulse LC2 is the leading identification for the pictured brush.** The masked request cannot identify the exact target. Even a surviving file from that report would need its own compatibility evidence.

The [December 2024](https://web.archive.org/web/20241214093122/https://haxrob.net/gamified-tooth-brushing/) and [August 2026](https://web.archive.org/web/20260811044314/https://haxrob.net/gamified-tooth-brushing/) copies have the same 22 post IDs as the current article. We checked the [site feed](https://haxrob.net/rss.xml), six later [archived threads](https://threadreaderapp.com/user/haxrob), 38 public posts by the author on [Bluesky](https://bsky.app/profile/haxrob.net), and the metadata for 15 [public GitHub repositories](https://github.com/haxrob?tab=repositories), their releases and six [public gists](https://gist.github.com/haxrob). A keyword check of 7,837 file paths across the 15 default branches turned up no identifiable brush files. This did not inspect all file contents or past revisions. Direct X history was unavailable. Unindexed replies, deleted material and private copies remain unknown.

### A documented earlier rechargeable sample

The US [Colgate hum insert P9941543](https://m.media-amazon.com/images/I/B1RW8lgk1%2BS.pdf) identifies the rechargeable handle as **250RC**. The [FCC filing](https://fccid.io/2AL5Y-250RC) uses the ProClinical name. TÜV Rheinland report 31965475.001, issued January 7, 2020, lists **hardware 3.1 and firmware 1.6.4** for the 250RC test sample. The 4.2 entry is RF software. See [page 48, table 11](https://device.report/m/5e80ff91c5180e365bd2b6fbe0e8f4b1086a680a3290832a8d193a4296f287e3.pdf#page=48) and the [second copy](https://raw.githubusercontent.com/fcc-ea-mirror/2AL5Y/79ee015d20b6e2b136118bce94a07b88e508da24/2AL5Y-250RC/18e5f551896923feea743ec5ca454f97/4606326.pdf#page=48).

These are copies of one report. The version fields agree. The second copy's SHA-256 differed from the [FCCID.io listing](https://fccid.io/2AL5Y-250RC/Test-Report/Test-Report-4606326), so we cannot attest to byte identity with the original filing. We have no direct mapping from that test unit to HE1 hardware 3.2 and no evidence of a public 1.6.4 update. To narrow the model question, compare the printed model on an already identified handle with the insert. Record only the model and regulatory ID. Leave serial numbers and photos of identifying marks private.

## What the brush tells us

All four [HE1 handles inspected on Windows](bluetooth.md#four-he1-handles-on-windows) reported hardware **3.2** and firmware **2.0.18**. One was reported never paired at the December 2 reading, making a factory-installed copy plausible. Its December 25 owner marker and profile tell us only about the later state. We cannot establish how any handle got that version, whether those handles received an offer, or whether it was the final release. These observations cover HE1 only.

The version read returns 17 bytes. In the [three December 2 service inventories](bluetooth.md#discovery) in normal mode, vendor service `02` exposed characteristic `02` with **write** only. Nordic service `FE59` exposed `8ec90003-f315-4f60-9fb8-838830daea50` with **write** and **indicate**. Neither characteristic exposed a GATT read. These are service discovery results only. We did not exercise either update interface or inspect bootloader mode.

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

A second pass at [7ac3d72](https://github.com/qayshp/hum-local/commit/7ac3d72) looked inside those same files for embedded ZIP records, contiguous Base64 or hex ZIP headers, gzip members and possible Cortex-M vectors at arbitrary offsets. It recognized a synthetic embedded ZIP whose central directory was missing, an encoded ZIP and an unaligned synthetic vector table. No matching update surfaced. The vector heuristic assumed a stack in SRAM, low flash addresses and conventional reserved slots. Nonstandard layouts can escape it.

The [2017 Kolibree game jam project](https://github.com/cl4nk/Kolibree_Game_Jam/tree/9b799f44b9f00c8bd222341375c5c2b63cde7915/Assets/KolibreePlugin/Plugins/Android) supplied three additional libraries. We matched the Git blob IDs of `6klopUnityPlugin.aar`, `KolibreeSDK-release.aar` and `android-SDK-API-release.aar` and checked 498 entries including nested JARs. The older `FirmwareUpdate` code recognizes `KolibreeMainApp`, `KLTB002` and `.bin`. The response class exposes a link and version. No image surfaced. These are leads for older Kolibree material only.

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

On December 12, 2026, one anonymous request to the production v3 catalog for model `he1` and hardware `3.2` returned **HTTP 401 (E01)** for missing client credentials. It returned no catalog or download link. The request contained no serial, account data or app credentials. The [later authenticated result](#verified-update-packages) came from a separate investigation.

**iPhone.** Across all 71 deliveries, the web services framework exposes `ToothbrushUpdateProvider.getToothbrushUpdates` with model, hardware, serial and installed-version inputs. Its cache holds `KLSDKToothbrushUpdateFile` objects with data, model, type, filename and version. The Bluetooth framework exposes `NRFToothbrushUpdater` taking firmware data and references Nordic DFU. In 2.20.0 (69065), the arm64 function labels are at `0x17BBDC` in `KLWebServices` and `0x49598` in `KLToothbrush`, respectively. We could not establish a persistent iPhone cache location.

## Bootloader evidence

**Preserve the whole update cache.** Android 2.17.0 ARM64 (6825) and 2.27.0 (7002) can save the bootloader and application firmware as separate files under `cache/kolibree_cached_files/`. In both builds, `com.kolibree.sdkws.api.gruware.i.d` handles the bootloader and `i.f` handles firmware. Both call the same file service, using the supplied filename. Searching only for the literal `bootloader.bin` could miss a download. Keep sibling files, checksums and component labels together.

In 2.17.0 `GruwareDataStore` (`sq0.e`) holds results in a memory map. The file cache has a separate lifetime. The later filter (`jz.d`) can drop a bootloader when the firmware entry is empty. The step validators `jz.g$a.e` in 2.17.0 and `b80.g$a.e` in 2.27.0 reject a list containing only a bootloader. A surviving bootloader file could be one part of a larger update. We have no evidence that an HE1 received such a pair.

On December 13 we rechecked the 71 iPhone deliveries with `dyld_info` and `swift-demangle` on the Mac. All had readable symbols for `otaBootloaderVersion`, `getBootloaderVersion`, `isBootloaderUpdateAvailable` and `bootloaderFile`. In 2.20.0 (69065), `KLToothbrush` has a manager method taking both a bootloader file and a firmware file (arm64 `0x3CB64`). This establishes an interface. Which brush models can use it remains unresolved.

### Distinguish a saved version from a file

The [normal 17-byte version record](bluetooth.md#non-destructive-device-information-reads) does not give us the installed bootloader version. Android also queries a separate version in normal operation. In 2.27.0 `classes3.dex`, `tt0.n2.A2` uses parameter `4D` and `qt0.b.n` reads major, minor and a little-endian two-byte build after the reply tag. The [HE1 driver](android-ble.md#file-transfer-for-he1-and-hb1) checks normal mode and firmware at least 1.4.1 (`tt0.h.v3`, `tt0.i.b`). The observed 2.0.18 meets that comparison. We have no physical reply. The [lab fixture's 1.0.0](../tools/bluetooth-lab/stock_virtual_brush.py#L146-L147) is invented.

For authorized recovery, preserve `databases/kolibree-room-toothbrush-sdk.db` with any matching journals on an already readable copy of Android app data. This is separate from brushing history. The `account_toothbrushes` table has `hardware_version`, `firmware_version`, `bootloader_version` and a distinct `dsp_bootloader_version`. The bootloader column defaults to zero, so a zero cannot establish a real release. The table contains private identifiers. Avoid exporting entire rows.

<details>
<summary>Read only the distinct HE1 version combinations from a consistent database copy</summary>

Check the schema first and query the copy in read-only mode. The 2.17.0 Room converter `mm0.a` uses `wm0.f` and `wm0.g`. The 2.27.0 counterparts are `qu0.a`, `av0.f` and `av0.g`. They store hardware as two 16-bit parts and software as 8, 8 and 16 bits. This query keeps a recorded zero distinct from a missing value.

```sql
SELECT DISTINCT
  CASE WHEN hardware_version IS NOT NULL THEN
    printf('%d.%d', hardware_version >> 16, hardware_version & 65535)
  END AS hardware,
  CASE WHEN firmware_version IS NOT NULL THEN
    printf('%d.%d.%d', (firmware_version >> 24) & 255,
           (firmware_version >> 16) & 255, firmware_version & 65535)
  END AS firmware,
  CASE WHEN bootloader_version = 0 THEN '0 (possible default)'
       WHEN bootloader_version IS NOT NULL THEN
    printf('%d.%d.%d', (bootloader_version >> 24) & 255,
           (bootloader_version >> 16) & 255, bootloader_version & 65535)
  END AS bootloader
FROM account_toothbrushes
WHERE model = 'HE1';
```

The query was tested on December 13 with synthetic SQLite 3.54.0 rows, including a duplicate, another model, a missing value, a default zero and a build above 255. No personal database or hardware was used. A row can be stale. It contains no update payload.

</details>

## What the client authenticates

The firmware service is a compatibility catalog. The app asks whether a particular brush should receive a package. It can then fetch an offered file separately. Calling this a public archive would imply that an arbitrary past version can be downloaded. We found no evidence of that capability.

| Question | Evidence | Limit |
| --- | --- | --- |
| Which brush is the check about? | The normal Android check includes model, hardware revision, serial and current firmware. The service declaration also has a model and hardware variant. Historical iPhone diagnostics confirm the four inputs on actual requests. | Two declared inputs in one variant do not establish an accessible manual lookup or a way to dispense with a brush. |
| How does the app identify itself? | In Android 2.17.0 and 2.27.0 the metadata request goes through the app's shared HTTP client. Its configuration handles app identification and a client signature. The anonymous server error specifically identified missing client identification or signature. | The 401 came from a request without client credentials. It provides no evidence that Colgate revoked or rejected a genuine installation's credentials. |
| Does a signed-in account matter? | The Android client also supports account tokens through its authentication layer. The [sign-in and game catalog study](android-games.md#android-2170-sign-in-catalog-and-bundle-loading) describes the separate account flow. | The [Linux results](#linux-catalog-evidence) show session validation on the tested route. The [Mac recovery](#verified-update-packages) reports an authenticated offer. The [older service](#freemilk-and-the-legacy-service) had different behavior. |
| How would the file be authorized? | The metadata response can supply a file link. The Android downloader uses a separate HTTP client and checks its local cache. | The [Mac follow-up](#verified-update-packages) reports temporary file links and downloaded ZIPs. Current link validity and future availability remain unknown. |

**Eight historical checks.** The December 12 review of an encrypted iPhone backup matched 36 occurrences across 31 Colgate diagnostic files to their own requests. This supersedes the four complete requests visible in earlier, truncated excerpts. Grouping by recorded date and request URL removed 28 repeats without conflicting statuses. The eight distinct checks covered November 2024 (five), December 2024 (two) and August 2026 (one). All were for HE1 hardware 3.2 already running 2.0.18. All recorded [204 No Content](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.3.5). Seven had empty response fields and one omitted the field. No offer or file reference was recovered. The first December 13 follow-up checked the private aggregate report.

**Model attribution.** A separate read-only check on December 13 (Mac, based on `42489e2`, recorded in `45082b8`) matched one serial in recovered history to HE1 catalog requests for hardware 3.2 and firmware 2.0.18 in three of those diagnostic files. The history used both CE2 and HE1 for that serial. Use the model recorded on the request when interpreting that check. Those diagnostics alone could not identify a physical handle. A [later Windows serial comparison](bluetooth.md#compare-a-handle-with-saved-iphone-history) found a live HE1 whose saved rows used CE2 throughout. Neither result establishes interchangeability. The three files overlap the evidence above and add no new checks. The backup manifest hashes were unchanged.

**A different HTTP outcome.** The later anonymous lookup received [401 Unauthorized](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.2). It did not establish update eligibility. The two observations differ in date, client context and inputs. Neither establishes what an authorized client would receive today or what an older firmware version would have been offered.

**How we checked.** For every archived Android hum base package we compared the manifest version and build to the [archive index](../evidence/android-archives.json) and checked the DEX string tables for the catalog path, cache directory and update errors. Eighteen forms reference v2 and twenty reference v3. All 38 have the cache name. We also reviewed the disassembly of the 2.17.0 ARM64 and 2.27.0 bases. Both catalog implementations reference the response models, handle 204 and call a separate file service that checks cached file length. These are static observations. Source names can disappear in optimized builds. A matching string cannot establish that a network transaction occurred.

### Linux catalog evidence

The December 13 Linux report on `research/firmware-recovery` records the service results (`06668b0`), Android client analysis (`a241f81`) and public archive search (`21e8b7c`). The branch descends from the earlier Unity work. The Mac review based on `02601e7` and recorded in `42489e2` compared its saved responses and verified that its Android 2.17.0 base APK digest matches both deliveries in our inventory. We did not repeat the network tests or import authentication material.

- The Linux report records three HTTP 404 **E531** responses describing a missing session token after application identification. An invalid test value produced HTTP 401 **E05**. The JSON error explains why treating the 404 as proof of a missing catalog would be misleading. The reported Android account client agrees with this interpretation.
- The attempted application-only grant failed. The results support a session requirement for the tested requests. They do not establish whether a valid session would still work, whether the catalog contains any HE1 updates or whether every client has the same requirements.
- Dashboard captures yielded errors or redirects. Storage access denials cannot establish whether particular files exist. Common Crawl index errors left that search inconclusive. No verified firmware or bootloader link emerged.

The [Linux follow-up at `0fe64be`](https://github.com/qayshp/hum-local/blob/0fe64be075be851af05d526242282fa0e1d01134/docs/firmware-recovery.md#limits) described proposed authenticated requests. It supplied no signed-in catalog result or image. For the separate Mac trials, see [virtual HE1 in the stock app](#virtual-he1-in-the-stock-app).

Two corrections matter for attribution. The eight historical iPhone checks span 2024 and 2026, despite a 2022 reference in the Linux notes. The [haxrob evidence](#did-haxrob-publish-the-files) points to Pulse and cannot establish an update for the tested HE1 handles. The Linux report cites the earlier package review. Count that review once.

The [later Linux record](https://github.com/qayshp/hum-local/blob/0fe64be075be851af05d526242282fa0e1d01134/docs/firmware-recovery.md#chronology) also reports a public dashboard frontend dated November 25, 2020. It named NAB, UBM, VAK and RAP. It supplied no HE1 release history and its three API hosts failed to resolve in that check. Public code searches found no verified image. One index rate-limited the search. A later method check narrowed an earlier suggestion to GET only. The Linux account tests used dummy values. The separate [Mac success](#verified-update-packages) changed what we know about the newer service.

### FreeMilk and the legacy service

The [FreeMilk log](firmware-search-log.md#reported-search-sequence) records a general HTTP 401 E02 failure, then retracts the conclusion that the application credentials were invalid across services. FreeMilk reported HTTP 200 for the iOS game catalog and HTTP 404 E531 for missing session information on the newer firmware service. The log’s bundle count differs from the [preserved six files per platform](game-asset-search.md#catalog-evidence). The proposed cause of the original E02 was never demonstrated. This differs from the earlier anonymous E01 and the Linux E05. None establishes a general shutdown or global revocation.

The legacy v1 firmware service behaved differently. FreeMilk reports receiving argument errors (E70) before checking an [archived Kolibree 2.11.2 client](../evidence/legacy-android-games.tsv). HE1-style requests did not produce an offer. KLTB002 returned HTTP 500, which leaves availability unknown. For KLTB003 the service reportedly gave a 204 at the higher tested versions and an offer for 0.11.1 with a placeholder current version of 0.0.0, using application identification without an account session. A wider search stopped early with no recorded result. This tells us about a single historical application, without establishing the rules for other models or services.

The APK size and SHA-256 in the log agree with the existing build 282 inventory. Its request builder treated M1 differently when including the hardware field, explaining why a generic request could fail. Its model list included Kolibree, Ara, Connect M1 and Connect E1. HE1 was absent. The [separate M1 download](#older-comparison-package) corroborates the link and file contents. Neither that download nor the HE1 file checks independently reproduced the catalog replies.

## When the app checks for an update

An installed app and saved account alone did not expose a way to request firmware in the Android test. The distinction between checking, downloading and installing matters for preservation.

- **Check.** In Android 2.17.0 ARM64, `OtaChecker.kt` in `classes2.dex` observes toothbrush connections. `sq0.n.I` can initiate a check when a connection becomes active. The checks in `sq0.n.l` and `sq0.n.m` use the SDK's `ACTIVE` and `OTA` states. In 2.27.0, `uy0.n.v` in `classes3.dex` likewise requires an eligible connection before requesting metadata. Neither trace identified a way to check using just a saved model.
- **Download.** In 2.17.0, `GruwareRepositoryImpl` in `classes4.dex` handles HTTP 204 as an empty result. With a populated response, `i.h` and `i.f` can pass the offered firmware to the file cache. In `classes3.dex`, `ud0.a.g` can reuse a nonempty file or download it while preparing the result. A package can therefore arrive before the user presses **Start update**, and a cache hit can leave no new file transfer to observe.
- **Install.** The 2.17.0 start screen has a separate action. `StartOtaViewModel.V7` checks for a live connection. All 38 Android hum base packages include error labels for inactive connection, charging, battery and missing update data. The labels alone cannot establish the exact rules in every version. The [publisher's instructions](https://shop.colgate.com/pages/colgate-connect) describe a nearby brush and an explicit update action.

On December 12, 2026, an offline test copy of the stock 2.17.0 emulator opened **Devices → No devices yet**. Adding a device with virtual Bluetooth enabled prompted the user to wake the brush. The troubleshooting screen reported no device found. There was no update control on those screens. This test did not exercise a connected handle, a live catalog request or a firmware transfer.

On December 13, 2026, we restored the December 11 sign-in and Journal checkpoints in a disposable, network-isolated copy on the Mac (Android 16 ARM64, stock Connect 2.17.0, repository at `42489e2`). Both checkpoints came from the same guest. Both showed **No devices yet**, even though the Journal checkpoint could display saved history. **Add new device** there led to a wake prompt and **No device found** with virtual Bluetooth. Neither screen offered a catalog check. We verified all 40 original files against their SHA-256 manifest before and after the test. Restoring the cached account UI says nothing about current server acceptance. No physical brush or live service was contacted.

The 38 archived Android hum base manifests target API levels 31–36. None declares a debuggable build or a custom Network Security Configuration. Under [Android's default trust settings](https://developer.android.com/privacy-and-security/security-config), installing a user certificate in this emulator alone would not establish app trust. This manifest check leaves custom in-app TLS behavior unverified.

### Virtual HE1 in the stock app

**December 13, 2026, Mac, Android 16 ARM64, Connect 2.17.0 (6825), local changes based on `42489e2`, recorded in `45082b8`.** After the no-device trials, we [paired the Surface fixture](bluetooth-lab.md#connect-2170-pairing-on-the-mac) with the unmodified app offline. For the first owner-authorized online trial we started over from a fresh copy of the same signed-in checkpoint. Its device list was initially empty. The simulated handle used an invented address and serial and kept an empty queue throughout. No physical brush participated.

| Observation | What it establishes |
| --- | --- |
| The app displayed **Connected** and **Device info → Hum Electric**, firmware 2.0.18, hardware 3.2 and bootloader 1.0.0. | These are values supplied by the virtual brush. The real HE1 bootloader version remains unknown. The version fields offered no update action. |
| Android reported a validated network. App traffic counters increased by 33,877 bytes received and 13,660 sent. A brief message included “try again later”. | The app communicated. The text occurs in multiple resources. Neither the counters nor the message identify an endpoint, response status or file. |
| WorkManager reported cancellations followed by success for `UpdateToothbrushWorker` and failure for `SyncBrushHeadDateWorker`. | In `classes4.dex`, the pairing worker calls `tv0.e.c` with `UpdateToothbrushData`, including brush identifiers and version metadata. Treat the synthetic brush as potentially synced to the account. The separate brush-head date job does not establish why the message appeared. |
| No update offer appeared in Devices, settings or Device info. The app log contained no identifiable catalog result. No matching file surfaced in the accessible external app files. | The private [download cache](#bootloader-evidence) remained inaccessible. No firmware or bootloader package was recovered. Whether the catalog was queried, accepted the session or returned a result remains unknown. Do not count this as another HTTP 204. |

The guest went offline after the observation. We removed both disposable guests and verified all 40 original files against the preservation manifest. No token extraction, request replay, traffic decryption, app patch, firmware transfer to a device or installation was performed. The [later package recovery](#verified-update-packages) does not identify what this guest received.

**Second online observation, December 13, 2026 · Mac, based on `d7f448c`, recorded in `c79ba48`.** We used the stock app’s own sign-in on another independently restored guest. This test had separate owner authorization. The gameplay copies stayed offline throughout.

- Android reported a validated network **before** the empty virtual HE1 began advertising. The stock 2.17.0 app showed no devices before pairing. It then displayed **Connected**, read the version record once and showed the same simulated versions in Device info. No install action was taken. The synthetic queue stayed empty.
- A transient message again included “try again”. A forced network statistics poll showed 32,460 bytes received and 12,303 sent above the app’s starting totals. These are application-wide counts. No matching catalog status, firmware download or update offer was visible. The one readable file in the external app folder had the same path and size before and after the check. The private download cache was inaccessible.
- The session ended offline. We removed the copy and verified all 40 original files. No package was recovered. Neither online trial establishes what the catalog returned or whether the server registered this virtual brush. Repeating this setup alone is unlikely to distinguish an empty catalog result from a failed or skipped check.

### Isolated Android connection observation

**December 13, 2026 · Mac, based on `e041c90`, recorded with the [local observer in `9464bc4`](https://github.com/qayshp/hum-local/blob/9464bc4ea9977492c5ed65a56f7332729ae98e8c/tools/bluetooth-lab/connect_observer.py).** Can we tell whether the stock app tries to contact the API when a virtual HE1 connects? We restored a disposable copy of the December 11 checkpoint in Android Emulator 36.1.9, Android 16 ARM64, Connect 2.17.0 (6825). The host blocked outbound connections except loopback. Simulated Wi-Fi gave Android a default route without validated internet. No live account request, certificate change, TLS decryption or APK modification was needed.

**Result.** The [empty virtual HE1](bluetooth-lab.md#connect-2170-pairing-on-the-mac) received one version read and one bootloader query. Connect showed the brush as connected, with the simulated versions 2.0.18, 3.2 and 1.0.0. The queue stayed empty. The observer counted five attempts to open a tunnel to `api.p.kolibree.com:443`. Independent counts from the guest network captures agreed.

| Capture window | API tunnel attempts |
| --- | ---: |
| Before pairing, viewing the empty Devices list | 0 |
| Advertising, finding and connecting the brush | 1 |
| Returning to Devices and opening the paired brush | 3 |
| Opening Device info | 1 |

These counts cover the guest and the windows differ in length. Retries and other API work, including pairing sync, could account for them. The app's own network counters increased by 1,374 bytes received and 1,896 sent between forced polls. The guest clock still reflected December 11, so we used host capture order and the virtual peripheral's event log to align the observations.

**Limits.** Each attempt ended with a **local 502** before TLS. The server never received these requests. The host name cannot distinguish a firmware lookup from other API calls. The captures and a check for firmware markers in the app's logs yielded no catalog path, server status or download evidence. A rejected tunnel may change normal app behavior. Keep these counts separate from the two online trials and the [reported catalog success](#verified-update-packages).

**Reproduction and cleanup.** Use the [isolated observer record and cleanup notes](https://github.com/qayshp/hum-local/blob/87b720f2df83c8e23c90bc071143c4ab7c724f7b/docs/bluetooth-lab.md#observe-connection-attempts-offline) on the research branch. On the Mac we restored the unpaired checkpoint again with radios disabled, saved `astra-firmware-offline` in the disposable copy and loaded it after terminating and restarting the emulator. We confirmed no default network, no proxy and an empty Devices list, then shut down. All 40 original files still matched their SHA-256 manifest. The guest, raw captures and logs remain private. On this Mac the targeted suite passed all 60 tests, including three observer checks for destination classification, malformed input, local rejection and output privacy.

## Can the firmware be modified?

**December 24, 2026 review of the existing evidence.** No byte of either ZIP was changed, and no transfer or installation to a handle was attempted.

Two independent obstacles separate a desired behavior change from a running HE1:

1. **Producing a readable image.** Both HE1 images have high byte entropy and failed decompression, repeated-XOR and embedded-key tests. No decryption call was identified in the traced Android paths; a decryptor could run on the brush instead. [Inspection](firmware-inspection.md#can-the-package-decrypt-itself) The 2018 Connect M1 application is readable Cortex-M code with a vector table at offset zero; that shows the kind of content a decrypted HE1 image could hold, not that the two share a layout.
2. **Getting the brush to accept it.** All three descriptors carry a P-256 ECDSA signature over their initialization message and verify under one common public point. The descriptor also stores the SHA-256 of the shipped `encrypted.bin`. Changing one byte of the payload breaks that digest, and the signature covers the initialization message and digest. Nordic Secure DFU expects the bootloader to verify the signed init packet before applying an image. A package changed and re-signed with another key would therefore be expected to fail; that rejection has not been tested on a physical handle. We hold only a public verification point, not a signing key.

Editing the distributed bytes directly is not useful: the digest and signature cover exactly those bytes. For the readable M1 image, an edit at a known offset is mechanically possible, but the result would still need a valid signature. A physical route over SWD or JTAG would mean opening a handle; no debug access has been tested. No signature bypass was attempted.

**Host features.** Hum Local reads calibration and runs timed prompts on the computer. [Hum Coach](iphone-coach.md) and the [Android preview](android-standalone-coach.md) run prompts on the phone. The [device catalogue](device-communication.md#device-parameters-catalogue) documents clock, mode, profile, owner and name settings that the stock app writes. Of those settings, Hum Local's CLI writes only the [clock](clock-calibration.md#set-the-clock-on-one-brush). It also reads versions, battery, name, serial, modes and [owner and profile markers](brush-setup.md#inspect-one-he1-without-changing-settings). The firmware catalog response has separate firmware, bootloader, GRU and DSP entries. Whether any GRU or DSP parameter is writable over the vendor service is untested.

## Where to look next

The HE1 pair and M1 comparison archive are preserved. An original app cache or an existing diagnostic that ties an offer to a specific build could independently confirm distribution, identify other versions or establish whether Connect saved the same bytes.

1. Preserve a phone that actually downloaded a brush update. Avoid launching or reinstalling Colgate Connect or clearing its cache. A [retirement screen test](android-retirement-test.md) triggered data loss even offline.
2. On an existing, readable copy of Android app data, look under the private `com.colgate.hum` cache for `kolibree_cached_files/`. An APK alone lacks the phone's downloaded cache. A computer backup of an iPhone can contain update diagnostics, but [Apple excludes standard cache and temporary directories from backups](https://developer.apple.com/library/archive/documentation/FileManagement/Conceptual/FileSystemProgrammingGuide/FileSystemOverview/FileSystemOverview.html).
3. If a file survives, keep the original, its SHA-256, the model and hardware revision, and any accompanying version and checksum metadata together privately. A vendor-supplied package for the exact hardware would also be valuable. An update may contain only part of the installed software. Preserve it without flashing it.
