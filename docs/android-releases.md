# Android release evidence

The initial detailed traces used the three releases below. The December 2, 2026 archive subsequently grew to 33 releases of Colgate Connect, package `com.colgate.hum`. Android SDK Build Tools 35.0.0 verified every APK, including the configuration splits. The whole 2.11.0 file also matches the SHA-256 published by a second archive. [Complete release inventory](android-archive-inventory.md) · [Feature matrix](android-feature-matrix.md) · [Independent 2.11.0 file and certificate fingerprints](https://www.apkmirror.com/apk/colgate-palmolive-company/hum-by-colgate/hum-by-colgate-2-11-0-release/colgate-connect-2-11-0-android-apk-download/)

| Release | Version code | Container and size in bytes | SHA-256 of download | Pinned source |
| --- | ---: | --- | --- | --- |
| 2.11.0 | 6654 | Universal APK, 113024877 | `e7c7feb9d8bb9930d3a674af7755fe91ac12cfbef4059631d52e9311512f6bd3` | [APK](https://d.apkpure.net/b/APK/com.colgate.hum?versionCode=6654) |
| 2.13.0 | 6715 | XAPK, 103402222 | `c0661b7ec1b0bc6934ebdcedd61540745f877e3b721d44f3d4264cab5cc0f41e` | [XAPK](https://d.apkpure.net/b/XAPK/com.colgate.hum?versionCode=6715) |
| 2.27.0 | 7002 | XAPK, 69005273 | `0c8c8524a814031d48f1f75770d77c30ed79854cb03372f90ad7d1ae07f9bd45` | [XAPK](https://d.apkpure.net/b/XAPK/com.colgate.hum?versionCode=7002) |

The 2.13.0 XAPK held 20 signed APKs and the 2.27.0 XAPK held four. Both include a base called `com.colgate.hum.apk`. Their base SHA-256 values are `cbff33463bc1e5f56a4acd087c291bbcc98efaf24e50dbc229f91a74230de297` and `f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a` respectively. All 25 APKs have signer certificate SHA-256 `2c94993d1e6d34efdc90fcfee6b45b7530d1023b15388385682fdd7d7cab0019` and verified source stamp certificate SHA-256 `3257d599a49d2c961a471ca9843f59d341a405884583fc087df4237b733bbd6d`. Schemes v2 and v3 verified for the older bases and v3 verified for 2.27.0.

## Reproduce the checks

Download a pinned archive into a local working directory. Use Python 3.11+ with a JDK and Android SDK Build Tools installed. The included script checks the container digest, invokes the Android signature verifier for each member, checks its package and build, and prints its SHA-256.

```text
python tools/verify_android.py 2.27.0.xapk --build-tools PATH/TO/SDK/build-tools/35.0.0
```

For XAPKs, unpack the base and the architecture split as ordinary ZIP entries. The following commands show how to inspect the signed base and its code locally. Disassembling one DEX gives much smaller output than decompiling the full app. The checked GATT classes in 2.27.0 are in `classes3.dex`, SHA-256 `64bf61d095198e41cb69482d33746d3d9ba7421ccc63d3e156e7979ff27c7f6a`. The 2.27.0 ARM64 native library is `lib/arm64-v8a/libkml_jni.so` inside `config.arm64_v8a.apk`, SHA-256 `869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2`.

```text
aapt2 dump badging com.colgate.hum.apk
aapt2 dump resources com.colgate.hum.apk > resources.txt
dexdump -d classes3.dex > classes3.txt
rg "appRetirement_" resources.txt
rg "SENSORS_STREAMING_CONTROL|KLTBFileGenericHeader|fileSessionProvider" classes3.txt
jadx --no-res -d local-java com.colgate.hum.apk
```

The 2.27.0 default English string `appRetirement_popUp_body_text` gives December 11, 2026 as the date the app becomes inaccessible. The final retirement screen uses `appRetirement_finalNote_body_text` and points to Colgate's FAQ. [Colgate retirement FAQ](https://shop.colgate.com/pages/colgate-connect-retirement)

Android 2.27.0 also implements retirement on the phone. `v00.c.b` checks whether the phone's local calendar date is December 12, 2026 or later. `v00.k.a` also considers a stored Android component state. The manifest's `DecommissionedAppComponentFactory` routes Colgate and Kolibree activities to a retirement screen when that state is active. `v00.e` checks the cutoff while the app is running. Colgate's December 11 export deadline has passed. The notice gave no service shutdown hour. **Closing the retirement screen with Back triggered local app-data clearing in an offline emulator.** Preserve any existing installation. [Test and cleanup conditions](android-retirement-test.md)

A scan of the four DEX files, manifest, and compiled resources of 2.11.0 and 2.13.0 found none of those retirement class names, preference keys, resource keys, or the December 12 literal. The same search found them in 2.27.0. This comparison establishes a change in the sampled builds. Whether older builds can still sign in, pair or sync after the deadline remains unverified.

## Version comparison

Disassembly locates the service definition, file parser and live sensor parser in all three signed releases. Obfuscated class names changed. The labels and functions below give stable search anchors. Detailed command and field tracing used 2.27.0.

| Function | 2.11.0 | 2.13.0 | 2.27.0 |
| --- | --- | --- | --- |
| Characteristic definitions including `FILES_COMMAND_CHAR` and `SENSORS_STREAMING_CONTROL` | `wk0.a` | `gl0.a` | `vt0.a` |
| File command transport | `xk0.x.A0` | `hl0.x.A0` | `wt0.x.v0` |
| Generic file header | `zk0.m1` | `jl0.m1` | `yt0.o0` |
| Raw motion parser with magnetometer rotation matrix | `bl0.b.a` | `ll0.b.a` | `au0.b.a` |

All three declare the same current Android Room `brushing` table in `com.kolibree.sdkws.db`, including the nullable `processed_data` field. [Export and local cache evidence](export-fields.md)

### Native library and coverage model

- The 32-bit ARM `libkml_jni.so` is byte-identical in 2.11.0 and 2.13.0, with SHA-256 `2ede2f52225521529d28882762a2fdb23fdb54978ea90eb98770a9f711cd6570`.
- The 64-bit ARM `libkml_jni.so` differs between 2.11.0 and 2.27.0. Its 11,229 defined dynamic symbol names match across those two builds. The executable code differs, including the Classic parser. Timing, decoding and coverage comparisons in this project used the 2.27.0 binary.
- Sixteen shared protected assets and accompanying metadata entries match by SHA-256 across all three bases. These include the CE2 and CB1 model resources, brushing angle and speed configuration, and zone-validator resources. The `StoredBrushingProcessor` factory takes the same four categories of inputs in all three app versions. The factory locators are `vk0.a.b`, `fl0.a.b` and `ut0.a.b`, respectively. The Android providers load the model resources through the app's KolibreeGuard. Across these versions the parser and the check-up arithmetic remain separable from the model that turns measured motion into zone assignments. [Stored-file decoder](stored-files.md) · [Native coverage comparison](native-coverage.md)

The full 38-form archive comparison records the model and configuration fingerprints across the remaining builds, including the validator change in 2.6.0. [Packaged model comparison](native-coverage.md#model-resources-in-the-android-archives)

Source artifacts are local research inputs. The implementation uses independently written code, synthetic fixtures and protocol descriptions.
