# Android release evidence

On December 2, 2026 we downloaded three releases of Colgate Connect, package `com.colgate.hum`, and examined them offline. APKPure served the archives. Android SDK Build Tools 35.0.0 verified the signed manifests and every APK, including all configuration splits. The whole 2.11.0 file also matches the SHA-256 published by a second archive. [Independent file and certificate fingerprints](https://www.apkmirror.com/apk/colgate-palmolive-company/hum-by-colgate/hum-by-colgate-2-11-0-release/colgate-connect-2-11-0-android-apk-download/)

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

## Version comparison

Disassembly locates the service definition, file parser and live sensor parser in all three signed releases. Obfuscated class names changed. The labels and functions below give stable search anchors. Detailed command and field tracing used 2.27.0.

| Function | 2.11.0 | 2.13.0 | 2.27.0 |
| --- | --- | --- | --- |
| Characteristic definitions including `FILES_COMMAND_CHAR` and `SENSORS_STREAMING_CONTROL` | `wk0.a` | `gl0.a` | `vt0.a` |
| File command transport | `xk0.x.A0` | `hl0.x.A0` | `wt0.x.v0` |
| Generic file header | `zk0.m1` | `jl0.m1` | `yt0.o0` |
| Raw motion parser with magnetometer rotation matrix | `bl0.b.a` | `ll0.b.a` | `au0.b.a` |

Source artifacts are local research inputs. The implementation uses independently written code, synthetic fixtures and protocol descriptions.
