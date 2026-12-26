# How Android selects the HE1 updater

Colgate Connect 2.17.0 (6825) and 2.27.0 (7002) both route Hum Electric (`HE1`) to the KLTB003 component and pass a ZIP path to Nordic Device Firmware Update (DFU). The [independent Mac check](firmware-inspection.md#he1-updater-selection) corroborated this reading of the code. Neither investigation observed a service start, transfer or brush response at runtime. The [virtual HE1 trials](firmware.md#virtual-he1-in-the-stock-app) showed no visible update offer. Their HTTP outcomes remain unknown.

## Inputs

The [Android inventory](../evidence/android-archives.json) lists two 2.17.0 XAPKs with different splits and the same base APK (`com.colgate.hum.apk`). Each DEX fingerprint below is for an uncompressed file inside the base APK. FreeBuff traced the model dispatch in `classes3.dex` and read the Nordic library version strings in `classes4.dex` (2.1.0 and 2.4.1 respectively).

| Build | Input | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| 2.17.0 | `classes.dex` | 10,025,708 | `ee1243fa48da3e78523e2c28a31699c0be49384e036a3eb744559d45ca0a2b88` |
| 2.17.0 | `classes2.dex` | 8,953,216 | `c894f2ea5b707b474fa830021ca09dc9ab44884264c1bdd6a5cea638610dc342` |
| 2.17.0 | `classes3.dex` | 9,998,708 | `c7358b50d17a29614970e420674298641ee0be2a407348873ab2106ffafeb572` |
| 2.17.0 | `classes4.dex` | 9,683,020 | `a630ff56f4fd03985c8689602044dbb8e85de1a3e22f5bf33f36c46604ad3592` |
| 2.27.0 | Base APK in `2.27.0.xapk` | 65,672,807 | `f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a` |
| 2.27.0 | `classes3.dex` | 7,117,380 | `64bf61d095198e41cb69482d33746d3d9ba7421ccc63d3e156e7979ff27c7f6a` |
| 2.27.0 | `classes4.dex` | 6,799,048 | `3aeccd01328fc3f876aeeeda4b4b55c78b3c3df8482936e99fd1942e6421e9a7` |

The [package analysis](https://github.com/qayshp/hum-local/blob/1fde4a98670373c4b26d2d92624ffa6ea3c8905b/evidence/firmware-package-analysis.json) also identifies the first two 2.17.0 DEX files for comparison. For a read-only comparison, match an authorized private copy to the inventory and these digests before using the offsets. FreeBuff used `dexdump -d` and Androguard 4.1.4. Codex used Android Build Tools 36.0.0 and decoded both switch tables directly. Compare the enum map, switch target, provider conditions and callback chain in order. Obfuscated names and offsets can change with the build. A matching archive identifies a copy in the inventory. The trace did not establish its store origin.

## Model switch

| Build | Factory | Model enum and case map | Switch payload offset in DEX | Factory target |
| --- | --- | --- | --- | --- |
| 2.17.0 | `em0.k.b` | `r60.i`, `em0.k$a` | `0x326f7c` | `em0.k.d` |
| 2.27.0 | `iu0.k.b` | `if0.i`, `iu0.k$a` | `0x34e17c` | `iu0.k.d` |

Both packed switches start at key 1 with relative targets `[34,34,34,34,34,34,34,34,34,34,22,22,9]`. Case 7 (`HUM_ELECTRIC`) jumps **+34 decimal code units** from the switch instruction to **`0x4d` within the method**. FreeBuff also reported enum ordinal 7 in 2.27.0. Check the case map separately from the ordinal. Neither identifies a Bluetooth model number or [DFU hardware field](firmware-inspection.md#connect-m1-and-he1).

Cases 1–10 all reach the same factory, including Connect M1 (case 1). The initializers give M1 and HE1 distinct labels, `CM1` and `HE1`. A shared class name cannot establish package compatibility.

## Updater calls

| Step | 2.17.0 | 2.27.0 |
| --- | --- | --- |
| Component and returned implementation | `DaggerToothbrushKLTB003Component` → `em0.n` | `iu0.b` → `iu0.n` |
| Updater provider for HE1 | `bm0.r.a` returns `bm0.n` | `fu0.r.a` returns `fu0.n` |
| Wrapper for a different model | `om0.w` for PLAQLESS | `su0.w` for ARA (`su0.w.a` at `0x3e7110`) |
| Forwarding call | `em0.n.w` → `bm0.a.w` → `bm0.n.w` (`0x1abad0`) | `iu0.n.a` (`0x34e5a4`) → `fu0.a.a` → `fu0.n.a` |
| Callback chain | `bm0.n.F` → `bm0.k.a` → `bm0.n.e` → `bm0.n.G` (`0x1ab6dc`) | `fu0.n.F` → `fu0.j.a` → `fu0.n.f` → `fu0.n.G` (`0x318e74`) |
| Helper calling `DfuServiceInitiator.setZip` | `bm0.n.o` (`0x1ab3ac`) | `fu0.n.p` (`0x318ae4`) |

Each `G` method passes the absolute update file path to its helper and references `KLTB003ToothbrushUpdaterService`. The Nordic `ArchiveInputStream` reads `manifest.json` and resolves the `bin_file` and `dat_file` names for the application or bootloader. Its fallback filenames explain why [bootloader strings in app code](firmware.md#bootloader-evidence) can appear without a bundled image. No decryption call was identified in the methods examined. That leaves the handling of the protected payload unresolved.

**Separate writer, 2.17.0 only.** The custom writer (`zl0.q1`, `zl0.z1`) handles 16-byte chunks without opening the ZIP. Its model check in `am0.f.b` accepts ARA and CONNECT_E1 and excludes HE1. FreeBuff did not repeat this writer check in 2.27.0. Both builds have positive evidence for the Nordic path from the model switch above.

## Download and file checks

In 2.17.0, `ud0.a.c` locates `kolibree_cached_files` in the app cache. `ud0.a.g` can reuse a nonempty file or write a response body. Cache reuse alone gives no integrity guarantee. The update record (`r60.c`) distinguishes version, path, type, CRC32 and mandatory status. A separate check (`am0.f.e` and `am0.b.b`) reads the whole file and compares its CRC32 with a server value. The [recorded HE1 offer](firmware.md#verified-update-packages) had null firmware CRCs. Whether this check ran for those ZIPs is unknown. Whole-file CRC32, ZIP member CRCs and [descriptor digests](firmware.md#descriptor-digest-byte-order) cover different bytes. See also [the 2.27.0 download path](firmware.md#how-the-updater-gets-a-file).

## Provenance

The [three-model chronology](parallel-ai-firmware.md) gives the wider context. These are historical checks on private copies, reconciled here from committed records.

- **December 13, 2026, Pacific time.** DeepSeek via FreeBuff marked the engine choice as an inference in [`03c883e`](https://github.com/qayshp/hum-local/commit/03c883ec545fb73f879180ae4b92e78f3ee918dd), traced both dispatches in [`2bedba4`](https://github.com/qayshp/hum-local/commit/2bedba461dae82ae1cd7539daa530aa7189b383d) and scoped the writer exclusion in [`18bf7b7`](https://github.com/qayshp/hum-local/commit/18bf7b70d250c4265e81eb1f39c38ff4aff948ca). Codex recorded its independent dispatch check in [`424ca18`](https://github.com/qayshp/hum-local/commit/424ca1885c94f832d2f1d4d0f5b9801603cdea06).
- **Later that evening.** FreeBuff preserved the detailed trace in [`58080f4`](https://github.com/qayshp/hum-local/commit/58080f45b5a0818a17b5ad8ba940f885555746aa) and added the omitted 2.17.0 `classes4.dex` input in [`5290916`](https://github.com/qayshp/hum-local/commit/5290916151ddd3b3c7389fb5a8507abc75d3f69c).
- **December 14 Pacific / December 15 UTC.** The [corrected FreeBuff record at `1fde4a9`](https://github.com/qayshp/hum-local/blob/1fde4a98670373c4b26d2d92624ffa6ea3c8905b/docs/firmware-engine-trace-notes.md) clarified which input was missing and when the early claim of a direct `bm0.n.w` → `bm0.n.G` call was corrected. The intervening callbacks already appear in the first committed trace.
