# Colgate Connect Android archive

This is a dated research inventory. Download links can change, and an archived package alone cannot restore an account or supply its brushing history. For [offline scoring in Hum Local](android-standalone-coach.md), import the verified 2.27.0 XAPK as a local file without installing or launching Connect. Protect existing installations from [possible local data clearing](android-retirement-test.md).

On December 2, 2026 we recovered all 38 files listed in the APKPure Android archive catalog for `com.colgate.hum`. They cover **33 releases**, from **1.16.0 (5738)** in December 2021 to **2.27.0 (7002)** in December 2026. The local archive contains 11 standalone APKs and 27 XAPK bundles totaling 3,655,143,347 bytes. Across those files we verified 407 APK entries, representing 404 unique component hashes. An XAPK is a container for the base APK and its device-configuration splits. [Archive manifest and per-APK hashes](../evidence/android-archives.json) · [APKPure release history](https://apkpure.net/colgate-connect/com.colgate.hum/versions)

The following release names are in the archive. The five with two packages are **2.3.0, 2.11.0, 2.13.0, 2.14.0 and 2.17.0**. For 2.17.0 we have both ARMv7 and ARM64 split bundles.

| Series | Acquired versions |
| --- | --- |
| 1.x | 1.16.0, 1.16.1, 1.16.2, 1.18.0, 1.18.1 |
| 2.0–2.9 | 2.0.0, 2.1.0, 2.2.0, 2.3.0, 2.3.1, 2.4.0, 2.5.0, 2.6.0, 2.7.0, 2.8.0, 2.9.0 |
| 2.10–2.19 | 2.10.0, 2.11.0, 2.12.0, 2.13.0, 2.14.0, 2.15.1, 2.16.0, 2.17.0, 2.18.0, 2.19.0 |
| 2.20–2.27 | 2.20.0, 2.21.0, 2.22.0, 2.23.0, 2.24.1, 2.25.0, 2.27.0 |

## Coverage of the public sources

We queried the distribution catalog used by EFF's apkeep and matched all 38 entries by source SHA-1, declared byte size, Android version code, and release name. Separate ARM64, ARMv7, x86 and x86-64 catalog requests produced no additional archive hashes. The manifest records our own SHA-256 for every outer file and inner APK. Android SDK Build Tools 35.0.0 verified all 407 APK entries with one consistent signer and the same verified source-stamp certificate. Their SHA-256 certificate fingerprints are `2c94993d1e6d34efdc90fcfee6b45b7530d1023b15388385682fdd7d7cab0019` and `3257d599a49d2c961a471ca9843f59d341a405884583fc087df4237b733bbd6d`, respectively. [Catalog client implementation](https://github.com/EFForg/apkeep/blob/master/src/download_sources/apkpure.rs) · [Independent release listings](https://apkfab.com/hum-by-colgate/com.colgate.hum/versions)

APKMirror listed 20 release codes, all represented in this archive. It also lists additional universal APK forms of some of the same releases. Requests for those files returned HTTP 403 or 429. Examples with published SHA-256 values include 1.18.0 (`198b8153c3b5ce398010c626f81e8127c4dbdeca5f94f8954f86c2dd5e2e3be5`) and 2.12.0 (`af60dffef75315f6270be595b45a56f937380f8cf58f1d4686a768e3899bef8a`). The split bundles for both release codes were acquired and analyzed. Searches for launch-era builds in other public indexes and Internet Archive did not yield an earlier downloadable package. The earliest build still available to us leaves the app's first year of Android releases open. [APKMirror 1.18.0](https://www.apkmirror.com/apk/colgate-palmolive-company/hum-by-colgate/hum-by-colgate-1-18-0-release/hum-by-colgate-1-18-0-android-apk-download/) · [APKMirror 2.12.0](https://www.apkmirror.com/apk/colgate-palmolive-company/hum-by-colgate/hum-by-colgate-2-12-0-release/colgate-connect-2-12-0-android-apk-download/)

## Reproduce the analysis

The project publishes the checksums, tooling and findings on GitHub. The APKs and downloaded game data, when available, belong in a local archive directory. The commands below use Python 3.11+, curl, and a JDK for Android's signature verifier. The first command lists which recorded variants the live catalog currently offers. The second downloads all recorded files and checks their SHA-256, or checks an existing local copy. Add `--version 2.17.0` to limit either operation to both variants of that release.

```sh
python tools/fetch_android_archives.py --list
python tools/fetch_android_archives.py --directory PATH_TO_ARCHIVES
python tools/verify_android.py PATH_TO_ARCHIVES/2.18.0.xapk --build-tools PATH_TO_SDK/build-tools/35.0.0
python tools/inventory_android_features.py PATH_TO_ARCHIVES --json evidence/android-features.json --markdown docs/android-feature-matrix.md
```

The [feature matrix](android-feature-matrix.md) examines base and split contents across the complete corpus. The [Bluetooth protocol](android-ble.md), [clock and motion calibration](clock-calibration.md) and [Go! Pirate](android-games.md) notes identify the versions studied in greater depth and the physical observations supporting those traces. The separately distributed camera-based hum kids app uses a different package.

## Why Journal and whitening still appear after removal

The Android 2.19.0 release notes, dated December 24, 2024 in the distribution catalog, report that Colgate removed Journal and whitening. The signed packages show how both features could disappear for users while their screens and databases remained in the app. [2.19.0 release listing](https://apkpure.net/colgate-connect/com.colgate.hum/download/2.19.0) · [Per-release package evidence](../evidence/android-features.json)

- **Journal.** The 2.18.0, 2.19.0 and 2.27.0 base APKs all declare `bottom_navigation_journal` in `res/menu/home_bottom_navigation.xml`. The home screen builds a list of visible tabs and checks the `Show Journal` feature toggle before including Journal. The toggle's built-in value changed from true in 2.18.0 (`classes3.dex`, `cc0.s`) to false in 2.19.0 (`dc0.s`) and stayed false in 2.27.0 (`rg0.s`). The corresponding tab-list builders are `HomeScreenViewModel.w8`, `.z8` and `.B8`. The old menu item and `QuestionnaireActivity` therefore survive even with the tab hidden by default.
- **Whitening.** Version 2.19.0 added `DisableWhiteningFeatureUseCaseImpl` (`uw0.c`). The home view model calls it from `HomeScreenViewModel$g.invokeSuspend` and can show a whitening-disabled dialog. The use case reads account profiles and treatment state and calls the forget-device use case on its applicable branch. In 2.27.0 the home coroutine still reports successful disablement, and `WhiteningSettingsComposeActivity` and `WhiteningDevicesDatabase` remain packaged. These are static findings. We did not run the upgrade with a paired whitening device or an existing Journal account.
