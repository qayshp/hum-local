# Go! Pirate in the Android Connect app

**Earlier Android apps include the game scenes.** We preserved [19 builds with embedded GoPirate content](legacy-android-games.md) from the original Kolibree and earlier Colgate Connect apps. The rest of this page describes `com.colgate.hum`, whose Unity implementation uses separate downloads.

**Offline GoPirate play remains unverified.** The December 11, 2026 US retirement deadline has passed. The sign-in described below worked on that date. The test stopped at the connected-brush requirement. On December 13, 2026 the production catalog returned the six Android bundles. They are recorded below and in [Unity asset recovery](unity-asset-recovery.md). A playable session is still unverified. Preserve any existing installation and cache before experimenting. [Retirement and preservation options](retirement.md) · [Recovered bundles](#verified-catalog-response) · [Mac emulator observations](#mac-emulator-launch)

Go! Pirate was a brushing game inside `com.colgate.hum`, the app for the family's BLE handles. The signed Android 2.11.0 and 2.13.0 packages contain its launcher, Unity runtime and brush-driven game logic. The game also needs separately downloaded scenes and assets. Android 2.27.0 retains the guided-brushing activities and several older game images, but the Pirate activities and Unity runtime are absent. Colgate's US iOS release history independently names removal of the game in **2.14.3 on October 16, 2024**. Android has its own version numbering. [Signed Android archives](android-releases.md) · [US listing and release dates](ios-release-history.md#us-listing-and-release-dates)

The separately distributed hum kids app tracks a marker on the toothbrush using the phone's front camera. Go! Pirate inside Connect uses the connected brush's sensors. Guided Brushing is another distinct Connect activity with its own launcher and session flow. [Colgate's kids app FAQ](https://shop.colgate.com/pages/hum-kids-app) · [Connect live brushing](live-zones.md)

The parallel iPhone archive study found GoPirate gameplay methods through iOS **2.13.2 (66135)**, then the Unity frameworks disappear in **2.14.3 (66574)**. Its callbacks name lane changes, gold and treasure. Both platforms contain code for brush-controlled gameplay with additional downloadable content. [iPhone game archaeology and build evidence](ios-games.md)

## What the packages contain

Among the inspected `com.colgate.hum` releases the last one with the Pirate activities and Unity player was **2.17.0** (6825). The next archived build, **2.18.0** (6829), drops them. Both architecture variants of 2.17.0 are in the archive. The 1.16.1 and 2.17.0 bases each include the same four loader/game version declarations and 33 Unity data entries totaling 10,767,285 uncompressed bytes. The catalog request code is present in both. [Per-release feature matrix](android-feature-matrix.md)

| Artifact | Android 2.11.0 | Android 2.13.0 | Android 2.27.0 |
| --- | --- | --- | --- |
| `com.kolibree.android.pirate.PirateActivity` and `pirate.startscreen.PirateStartScreenActivity` | Both declared | Both declared | Both absent |
| `com.kolibree.android.unity.GameMiddlewareActivity` | Declared | Declared | Absent |
| `libunity.so`, `libil2cpp.so`, `libgame_middleware.so`, `libgame_middleware_jni.so` | In universal APK | In ARMv7 split | Absent from archived split set |
| Unity bootstrap scene `assets/bin/Data/level0` and managed metadata | Present | Both identical to 2.11.0 by SHA-256 | Absent |
| `assets/versions.json` | Loader 3.0.3, GoPirate 2.5, Rabbids 2.7, Archaeology 2.3 | Identical file | Absent |
| `guidedbrushing.mvi.GuidedBrushingActivity` and guided start screen | Both declared | Both declared | Both declared |

The two early packages include a Pirate splash screen, game card art and a Unity loader. The old game images in 2.27.0 include `res/raw/animation_gopirate.gif` and density-specific card art. Their presence cannot launch the removed runtime. For a repeatable inventory, run `aapt dump xmltree BASE.apk AndroidManifest.xml` and inspect ZIP member names in the base **and each split**. Compare the actual DEX class definitions as well as resource filenames. [Package and tooling details](android-releases.md)

## Starting a game and controlling it

In 2.13.0, `xu.m` (`GetGamesCardItemsUseCase.kt`) builds the Activities tab's game cards. Its `j` method includes GoPirate in the supported list, and `q` supplies its card. Archaeology also requires the Archaeology feature toggle and an app configuration check (`xu.m.n`). The card stream consults each game's loader state and filters disabled cards. The `UnityGame` enum-like class assigns IDs 0, 1 and 2 to Pirate, Rabbids and Archaeology respectively. Rabbids appears in the loader catalog but is absent from this consumer Activities card list. `GamesCardViewModel` invokes `st.b0` (`StartGameUseCase.kt`), which distinguishes available and connected toothbrushes for the profile, offers a selection when appropriate, and dispatches to the navigator. These are static launch routes in 2.13.0. The [signed-in card observation](#mac-emulator-launch) was on 2.17.0.

During a Pirate session, `rf0.o` (`BasePirateFragment.kt`) registers a raw-data listener on the connected toothbrush, forwards samples into the active world controller, and unregisters when it stops. `sf0.a.a` constructs the controller using handedness, `PirateHelper`, and a supervised brushing context. World 0 uses an 8-zone context, world 1 uses 12 zones, and worlds 2 and 3 use 16 zones. The `PirateCallback` interface carries prescribed-zone changes, lane changes, new gold or treasure, level completion and brushing completion. Its methods also read profile information and game progress. This gives a functional description for an independent game whose controls eventually use a validated zone detector. [Independent detector tests](independent-zones.md)

## Game downloads and previously installed copies

In 2.13.0, `hs.b.refreshAssets` reads the bundled minimum versions and asks the server for compatible bundles. `is.a.a` declares the relative Retrofit GET path `v1/assetbundle/?os_device=ANDROID` with query parameter `loader_version`. The production environment in `ed0.g$e.a` uses `https://api.p.kolibree.com`. For each game the response schema (`is.c`) carries a version, `projectassets_url` and `scenes_url`. The downloaded project assets and scene data are therefore separate from the bootstrap code in the APK.

On December 2, 2026 an anonymous request returned HTTP 401 E01. On December 13, 2026 the same route returned **HTTP 200** with the production app-level client credential. The request used `x-client-id` and `x-client-sig`; the signature is `base64(HMAC-SHA256(secret, full absolute URL))`. The app also accepts `http-x-client-id` and `http-x-client-sig`. The exact credential, signing code and full response are in [Unity asset recovery](unity-asset-recovery.md#authentication) and [the evidence file](../evidence/unity-asset-bundles.json).

### Verified catalog response

```json
{
  "os_device": "ANDROID",
  "loader_version": "3.0.3",
  "asset_bundle": {
    "rabbids": {
      "version": "2.7",
      "scenes_url": "https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_rabbids_2-7",
      "projectassets_url": "https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_rabbids_2-7"
    },
    "gopirate": {
      "version": "2.5",
      "scenes_url": "https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_gopirate_2-5",
      "projectassets_url": "https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_gopirate_2-5"
    },
    "archaeology": {
      "version": "2.3",
      "scenes_url": "https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_archaeology_2-3",
      "projectassets_url": "https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_archaeology_2-3"
    }
  }
}
```

The six Android bundles are:

| Game | Bundle | Bytes | SHA-256 | URL |
| --- | --- | ---: | --- | --- |
| GoPirate | scenes | 128,038 | `ec7b7ad5bf4596942b472a2c72aeb120553f78f7b4b530cb7e35baedf6c20ff2` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_gopirate_2-5` |
| GoPirate | project assets | 19,910,927 | `1d478a9e901dc2327aa57def9455d030c595b3b5e13ffedef7bc2f5ceedfd550` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_gopirate_2-5` |
| Rabbids | scenes | 117,965 | `9acf1fdc8cbb8c551a8c33e21ef2a684229da438e9db9e623461d76520ad41ff` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_rabbids_2-7` |
| Rabbids | project assets | 18,179,281 | `728207b4d4bd28a787b645b97e2a08859625b62e08f9f72f7a77b2854e4bda9d` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_rabbids_2-7` |
| Archaeology | scenes | 71,548 | `31c9434a649c14da9cb84e665837d7b75635d7d73de9e4ae7f951156303d9fbe` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_archaeology_2-3` |
| Archaeology | project assets | 30,393,910 | `fa1d55ee5724a11685a59858ae2d6151992f9e3ab83f09fe7fb7cee9fa498602` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_archaeology_2-3` |

All six files start with `UnityFS\0`. UnityPy 1.25.4 read 23,052 objects from the GoPirate project bundle, 3,837 from its scenes bundle, 14,878/3,676 for Rabbids and 5,601/2,587 for Archaeology. The iOS catalog returned the same three versions and six iOS bundles. The full 12-file table is in [Unity asset recovery](unity-asset-recovery.md#all-12-bundles).

The app stores separate server and local bundle records in SharedPreferences (`hs.a`). When Unity reports a ready download, the game service records its URLs and version as local. `es.b.c` distinguishes `NotInstalled`, `MandatoryUpdateRequired`, `UpdateAvailable` and `Ready`. Its `start` method retrieves the local record. The bridge (`es.a`) sends `StartDownload` or `StartGame` with the game ID, project-asset URL and scene URL to Unity's `GameLoader`. A failed catalog refresh is caught in `hs.b.c`. A preserved installation with matching downloaded data therefore has a plausible route into an existing game, but the local preference record alone does not prove the scene bytes still exist. The [2.17.0 loader](#bundle-transfer-and-cache) suggests a cache path. We have yet to confirm its contents on an installation with the game downloaded, launch offline or verify account behavior after retirement.

## Surface archive and runtime check

On December 11, 2026, a fresh scan opened all 38 archived Android forms, including the 407 APKs and splits inside them. Each of the 29 game-bearing forms contains the same Loader 3.0.3 and GoPirate 2.5 declarations and the same 137,568-byte `assets/bin/Data/level0` bootstrap. Its SHA-256 is `8c85e211661a7e1c2ea3ed1a838732337482fd49e7970b610f9f6c75dad715d8`. The scan checked the leading bytes of `assets/` and `res/raw/` ZIP members for `UnityFS`, `UnityWeb`, or `UnityRaw` and found no standalone bundle with those headers. Both Android 2.17.0 layouts also exposed `Assets/BundleLoader/loader.unity` in `globalgamemanagers` as the only readable `.unity` scene path there. A separate check of 452 loose binary or extensionless candidates in the Surface research and build outputs found no bundle header. No GoPirate download cache or separate scene or project bundle was recovered in those locations. [Archive identities and split hashes](../evidence/android-archives.json) · [Mac catalog and runtime findings](ios-games.md#catalog-and-offline-test)

The last game-bearing Android release is **2.17.0 (6825)**. For an ARM64 guest, use the signed `2.17.0-55155d90.xapk` form with `config.arm64_v8a.apk`. The local archive measured 142,035,991 bytes and matched its recorded SHA-256 `5f1b4119850c924ccc9988f0164491aba08c6445f80d367a39dcd371bae2e375`. The shorter `2.17.0.xapk` form contains the ARMv7 Unity library. Use the base and splits from one verified archive together. The signed standalone `2.16.0.apk` contains Unity libraries for ARM64, ARMv7, x86 and x86-64. An earlier offline launch of that build reached email and Google onboarding. [Earlier launch observations](android-retirement-test.md#observed-launches)

The Surface had no compatible Android guest available for the official download run. The Mac's December 11 anonymous probe of the Android route returned HTTP 401 with no URLs. The Mac follow-up below reached the authenticated app and found a toothbrush requirement ahead of the download. Preserve any already configured installation before testing a fresh one. The authenticated catalog returned the six Android URLs on December 13, 2026; the public files downloaded and parsed. Record the app build and each recovered bundle's path, length and SHA-256. The catalog copies and hashes are in [Unity asset recovery](unity-asset-recovery.md). Check actual play in a cold offline launch. A separate test with a Hum is needed to verify brushing controls. [Google's Windows host requirements](https://developer.android.com/studio/install#windows) · [Mac catalog response](ios-games.md#catalog-and-offline-test)

## Mac emulator launch

On December 11, 2026, the Mac's Android SDK booted a fresh Android 16 ARM64 virtual device with an active default network. Build Tools 35.0.1 verified the four APK signatures and source stamps in `2.17.0-55155d90.xapk`. ADB installed the unmodified base and three configuration splits together and reported `versionName=2.17.0`, `versionCode=6825` and `primaryCpuAbi=arm64-v8a`.

A cold launch reached `com.kolibree.android.app.ui.onboarding.OnboardingActivity`. The welcome screen offered **Continue with email** and **Continue with Google**. The email path offered **Have an account? Log in**, which opened a screen requesting the account email. This run established installation, launch and the existing-account route on the Mac. [Archive fingerprints](../evidence/android-archives.json) · [Earlier Android 2.16.0 onboarding observation](android-retirement-test.md#observed-launches)

The app sent a normal account sign-in link. The owner reported HTTP 500 when opening it in a browser. The 2.17.0 manifest declares a verified Android App Link for `www.kolibree.com/validate_code/hum/` on `OnboardingActivity`, and Android reported the domain as verified. The owner entered a fresh link locally. A standard Android `VIEW` intent targeted to `com.colgate.hum` delivered the original link to that activity. The app authenticated and opened `HomeScreenActivity`. [Android App Links verification](https://developer.android.com/training/app-links/verify-applinks)

The signed-in **Activities** tab displayed **GoPirate**. Tapping it showed **Connect a smart toothbrush to enjoy these activities, insights, and more!** with **Shop smart toothbrushes** and **Not now**. Bluetooth was on and the guest had no connected brush. The app showed no download control at this point. The readable per-app external storage contained no Unity bundle header, and the stock package's private storage was inaccessible to ADB's `run-as`. Asset acquisition is verified through the catalog; offline gameplay remains unverified. [Recovered bundles](unity-asset-recovery.md).

## Android 2.17.0 sign-in, catalog and bundle loading

This trace uses the same signed ARM64 build 6825 that ran in the Mac emulator. The app-side methods come from the base APK's DEX annotation tables and disassembly. The Unity methods come from the base APK's IL2CPP metadata and the matching `config.arm64_v8a.apk`'s `lib/arm64-v8a/libil2cpp.so`. The [archive inventory](../evidence/android-archives.json) pins the outer archive and both APKs. To check the route annotations, extract `classes2.dex` and `classes4.dex` from the base APK and use Android Build Tools `dexdump -a`. Use `dexdump -d` for the call sites.

### Account sign-in

The email request follows `az.f.i` and `ip.m.h` to `ew0.c.h`. It calls `ew0.a.s`, annotated as `POST /v1/accounts/authorization_code/`. The emailed HTTPS URL is an Android App Link for `/validate_code/hum/`. `OnboardingActivity.onNewIntent` hands the URI to `OnboardingActivityViewModel.d8`. That view model parses it through `jx0.c` and hands the result to the magic-code login use case `az.f`. [Android App Links](https://developer.android.com/training/app-links/verify-applinks)

The account service has a code-validation operation, `ew0.c.q` and `ew0.a.h` at `POST /v1/accounts/validate_code/`, and a separate token request, `ew0.c.j` and `ew0.a.g` at `POST /v2/accounts/request_token/`. The use case can route a parsed code through validation before the common login operation. `ip.m` passes the resulting account into `eq.a.Q4` for local persistence. This app-side route matches the successful sign-in by Android intent in the Mac test. The cause of the browser's HTTP 500 remains open.

### Catalog and eligibility

| Step | Build 6825 evidence |
| --- | --- |
| Determine which game cards to show | `jv.g.k` checks `ShowPirateFeature`. `jv.g.m` subscribes to game state for the card, and `jv.g.n` filters disabled items. `ms.b.stateObservableForGame` can use an existing state or invoke `refreshAssets`. This makes refresh possible when Activities renders, before the separate brush check. |
| Request the game catalog | `ps.b` reads the minimum game and loader versions from `assets/versions.json`. `qs.a.a` declares `GET v1/assetbundle/?os_device=ANDROID` with `loader_version`. The bundled loader is 3.0.3 and GoPirate is 2.5. `od0.g$e.a` supplies `https://api.p.kolibree.com` for the production environment. |
| Apply normal API authorization | `ns.a` receives the shared Retrofit instance. The `sd0.s` provider delegates to `sd0.n.e`, and `sd0.n.c` configures the OkHttp client with the app's header interceptor and token authenticator. The anonymous 401 establishes a client-credential check. The APK uses its configured HTTP client for the catalog, and the successful sign-in establishes an account session. The authorized catalog returned usable URLs on December 13, 2026; the account session is separate. |
| Choose a game operation | `qs.c` maps `version`, `projectassets_url` and `scenes_url` in the catalog. `ms.b.download` needs a server record, while `ms.b.start` needs a saved local record. `fu.p.A/B` consult the profile's brushes and known connections during the launch path. In the signed-in Mac test the card was visible, then tapping it displayed the toothbrush requirement. |

### Bundle transfer and cache

The Java bridge `ms.a` passes a game ID and both URLs to Unity's `GameLoader`. In the verified ARM64 binary, `BundleLoaderAndDownloader.StartDownload` (ELF virtual address `0x8af85c`) and `StartGame` (`0x8afc34`) both enter `SetGame` (`0x8af8e0`). The download-only flag distinguishes those entry points. The loading coroutine at `0x8b07f8` creates or selects a Unity cache under `Application.persistentDataPath/gopirate`, then issues versioned Unity AssetBundle requests for the project bundle and scene bundle in that order. Its Unity cache version is 1. That is a separate version from the catalog's GoPirate 2.5. On Android, Unity usually resolves the persistent directory to the app's external files directory, which gives `/storage/emulated/0/Android/data/com.colgate.hum/files/gopirate` as the expected cache location. [Unity persistent data path](https://docs.unity3d.com/2019.4/Documentation/ScriptReference/Application-persistentDataPath.html) · [Unity versioned AssetBundle requests](https://docs.unity3d.com/2019.4/Documentation/ScriptReference/Networking.UnityWebRequestAssetBundle.GetAssetBundle.html)

Download-only mode reports success to `gameLoader_downloadFinish` after both requests complete. The Java callback `ms.c.gameLoader_downloadFinish` publishes a `Ready` state, and `ms.b.i` updates the local record through `AssetBundlePreferences.saveDownloaded`. Start mode retrieves the first scene path from the scene bundle and opens it with `SceneManager.LoadSceneAsync`. Both modes enter the same cache-aware loader. This supplies a route for using a valid existing cache offline, while a saved app-side record can exist without the cached payload. The game bridge supplies the URLs to Unity, and the examined request construction has no explicit account-header argument. The catalog authorization is verified: the production credential returned HTTP 200 on December 13, 2026, and the six Android CDN objects were public. The app's own loader and cache path remain untested. [Recovered bundles](unity-asset-recovery.md). The ARM64 code also includes a generic dependency loader. The delivered bundles parse, but their dependency graph and play behavior remain untested. The expected cache directory was absent from readable emulator storage.

### Separate account data export

**Email Me My Data** follows `SettingsViewModel$j.b` through `ip.a.i` and `ip.b.i` to `ew0.c.i`. The account API method `ew0.a.i` declares `GET /v2/accounts/get_my_data/`. Its handler `ew0.c$k.a` accepts HTTP 204 as success, and the settings view model displays `ShowGetMyDataDialog` with the recipient email. The app initiates the export by email. An earlier test of the official flow yielded a PDF of account and profile details, with no session-level brushing measurements in those tested files. [Observed export contents](export-fields.md)
