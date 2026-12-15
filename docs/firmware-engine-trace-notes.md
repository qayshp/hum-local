# HE1 update-engine trace notes

**December 13, 2026 · Read-only static analysis of Android 2.17.0 (6825) and 2.27.0 (7002).** No brush was connected, no update was started and no firmware image was decoded. This page keeps the exact code anchors and checks behind [the package analysis](firmware-package-analysis.md#how-the-app-handles-the-two-files).

## Result

Both builds select the Nordic DFU engine for HE1 in code. The model switch sends HE1 to the KLTB003 updater. That updater passes the firmware ZIP to `DfuServiceInitiator.setZip`, then starts `KLTB003ToothbrushUpdaterService`.

This is code evidence only. I did not observe an HE1 update, the DFU service or the brush response at runtime.

## Inputs

| Build | Input | Bytes | SHA-256 |
| --- | --- | --- | --- |
| 2.17.0 (6825) | `classes3.dex` | 9,998,708 | `c7358b50d17a29614970e420674298641ee0be2a407348873ab2106ffafeb572` |
| 2.17.0 (6825) | `classes4.dex` | 9,683,020 | `a630ff56f4fd03985c8689602044dbb8e85de1a3e22f5bf33f36c46604ad3592` |
| 2.27.0 (7002) | Base APK from the archived `2.27.0.xapk` | 65,672,807 | `f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a` |
| 2.27.0 (7002) | `classes3.dex` | 7,117,380 | `64bf61d095198e41cb69482d33746d3d9ba7421ccc63d3e156e7979ff27c7f6a` |
| 2.27.0 (7002) | `classes4.dex` | 6,799,048 | `3aeccd01328fc3f876aeeeda4b4b55c78b3c3df8482936e99fd1942e6421e9a7` |

The 2.17.0 DEX came from the earlier base APK extraction. The 2.27.0 base came from the archived XAPK. The DEX files stayed in a temporary folder and are not in Git. The Nordic DFU library string reports 2.1.0 in 2.17.0 and 2.4.1 in 2.27.0.

## Model switch

`em0.k.b` is the 2.17.0 toothbrush factory. `iu0.k.b` is the 2.27.0 equivalent. Both switch on the model enum.

| Build | Model enum | Map | HE1 case | Switch target |
| --- | --- | --- | --- | --- |
| 2.17.0 | `r60.i` | `em0.k$a` | 7 | 34 |
| 2.27.0 | `if0.i` | `iu0.k$a` | 7 | 34 |

The packed-switch payload is the same in both builds: first key 1, targets `[34,34,34,34,34,34,34,34,34,34,22,22,9]`. The seventh target, case 7, is 34. In each build it points to the KLTB003 factory method: `em0.k.d` in 2.17.0 and `iu0.k.d` in 2.27.0.

The 2.27.0 model list gives HE1 the ordinal 7. The 2.17.0 map gives HE1 case 7.

## 2.17.0 chain

| Step | Anchor | What it does |
| --- | --- | --- |
| Factory | `em0.k.d` | Builds `DaggerToothbrushKLTB003Component` and returns `em0.n` (`ToothbrushKLTB003Impl`). |
| Updater choice | `bm0.r.a` | Returns `bm0.n` for HE1. Only PLAQLESS gets the `om0.w` wrapper. |
| Forward | `em0.n.w` | Calls `bm0.a.w`. For HE1 this is `bm0.n.w` at `0x1abad0`. |
| Flow | `bm0.n.w` → `bm0.n.F` → `bm0.k.a` → `bm0.n.e` | The update stream reaches `bm0.n.G` at `0x1ab6dc`. |
| ZIP | `bm0.n.G` → `bm0.n.o` at `0x1ab3ac` | `bm0.n.o` calls `DfuServiceInitiator.setZip`. |
| Start | `bm0.n.G` | Starts `KLTB003ToothbrushUpdaterService`. |

`bm0.n.w` does not call `bm0.n.G` directly. `bm0.n.F` creates `bm0.k`; `bm0.k.a` calls `bm0.n.e`; `bm0.n.e` calls `bm0.n.G`.

## 2.27.0 chain

| Step | Anchor | What it does |
| --- | --- | --- |
| Factory | `iu0.k.d` | Builds the KLTB003 component `iu0.b` and returns `iu0.n`. |
| Updater choice | `fu0.r.a` | Returns `fu0.n` for HE1. Only ARA gets the `su0.w` wrapper. |
| Forward | `iu0.n.a` at `0x34e5a4` | Calls `fu0.a.a`. For HE1 this is `fu0.n.a`. |
| Flow | `fu0.n.a` → `fu0.n.F` → `fu0.j.a` → `fu0.n.f` | The update stream reaches `fu0.n.G` at `0x318e74`. |
| ZIP | `fu0.n.G` → `fu0.n.p` at `0x318ae4` | `fu0.n.p` calls `DfuServiceInitiator.setZip`. |
| Start | `fu0.n.G` | Starts `KLTB003ToothbrushUpdaterService`. |

The wrapper path is not the HE1 path. `su0.w.a` at `0x3e7110` sends firmware types to `fu0.n.a` for ARA only. The 2.17.0 wrapper `om0.w` does the same for PLAQLESS only.

## How I checked it

- I read the DEX with `dexdump -d` and androguard 4.1.4. I read the model maps, packed-switch payloads, factory methods, provider predicates and method bodies.
- I followed the call from the model factory to `setZip`. I did not run the app.
- I checked the DFU version string in `classes4.dex` for both builds.
- I checked the [JSON evidence](../evidence/firmware-package-analysis.json) with `python3 -m json.tool`.
- I checked local links, `git diff --check` and the staged files. No binary, token, serial, presigned link or private firmware file from this trace entered Git.
- The first draft called `bm0.n.G` directly from `bm0.n.w`. I corrected it before the commit.
- A later audit found two problems in this page: the input table omitted the 2.17.0 `classes4.dex` file, and the wording about these checks was too broad. I added the input and narrowed the wording.

## Limits

- The engine choice is observed in code. I did not start an HE1 update. Runtime behavior is not observed.
- I did not identify the image cipher, key or compression scheme.
- I re-read the custom writer only in 2.17.0. I did not claim its 2.27.0 behavior.
- The app code is a decompiled view. Obfuscated names can change between builds. The anchors above are for these exact DEX files.
- The 2.27.0 APK came from an archived XAPK. I did not verify its store provenance in this pass.

## Preservation state

- Branch: `deepseek/freebuf_research-firmware-recovery`.
- Earlier commits: `2bedba4` records the engine choice; `18bf7b7` scopes the custom-writer claim.
- Updated pages: [package analysis](firmware-package-analysis.md), [firmware](firmware.md), [project handoff](project-handoff.md), [preservation handoff](preservation-handoff.md) and [recovery chronology](firmware-recovery.md).
- No PR is open for this branch.
- The files are private and ignored. Do not add them to Git.

## Next useful check

A future authorized test on a spare brush could observe the DFU service and the brush response. It needs explicit permission, a disposable target and a capture plan. Do not run it as routine verification. Do not flash a working brush to confirm this code trace.

The package image remains closed. A vendor key, a plaintext reference image or a readable app cache would open a different question. None was available in this pass.
