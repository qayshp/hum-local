# Go! Pirate in the Android Connect app

Go! Pirate was a brushing game inside `com.colgate.hum`, the app for the family's BLE handles. The signed Android 2.11.0 and 2.13.0 packages contain its launcher, Unity runtime and brush-driven game logic. The game also needs separately downloaded scenes and assets. Android 2.27.0 retains the guided-brushing activities and several older game images, but the Pirate activities and Unity runtime are absent. Colgate's US iOS release history independently names removal of the game in **2.14.3 on October 16, 2024**. Android has its own version numbering. [Signed Android archives](android-releases.md) · [Publisher's iOS release history](https://apps.apple.com/us/app/colgate-connect/id1505852279)

The separately distributed hum kids app tracks a marker on the toothbrush using the phone's front camera. Go! Pirate inside Connect uses the connected brush's sensors. Guided Brushing is another distinct Connect activity with its own launcher and session flow. [Colgate's kids app FAQ](https://shop.colgate.com/pages/hum-kids-app) · [Connect live brushing](live-zones.md)

The parallel iPhone archive study found GoPirate gameplay methods through iOS **2.13.2 (66135)**, then the Unity frameworks disappear in **2.14.3 (66574)**. Its callbacks name lane changes, gold and treasure. Both platforms provide evidence for a locally running brush-controlled game with additional downloadable content. [iPhone game archaeology and build evidence](ios-games.md)

## What the packages contain

Across all recovered Android releases the last one with the Pirate activities and Unity player was **2.17.0** (6825). The next archived build, **2.18.0** (6829), drops them. Both architecture variants of 2.17.0 are in the archive. The 1.16.1 and 2.17.0 bases each include the same four loader/game version declarations and 33 Unity data entries totaling 10,767,285 uncompressed bytes. The catalog request code is present in both. [Per-release feature matrix](android-feature-matrix.md)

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

In 2.13.0, `xu.m` (`GetGamesCardItemsUseCase.kt`) builds the Activities tab's game cards. Its `j` method includes GoPirate in the supported list, and `q` supplies its card. Archaeology also requires the Archaeology feature toggle and an app configuration check (`xu.m.n`). The card stream consults each game's loader state and filters disabled cards. The `UnityGame` enum-like class assigns IDs 0, 1 and 2 to Pirate, Rabbids and Archaeology respectively. Rabbids appears in the loader catalog but is absent from this consumer Activities card list. `GamesCardViewModel` invokes `st.b0` (`StartGameUseCase.kt`), which distinguishes available and connected toothbrushes for the profile, offers a selection when appropriate, and dispatches to the navigator. These are static launch routes. Actual card visibility and play on a particular logged-in installation were not tested.

During a Pirate session, `rf0.o` (`BasePirateFragment.kt`) registers a raw-data listener on the connected toothbrush, forwards samples into the active world controller, and unregisters when it stops. `sf0.a.a` constructs the controller using handedness, `PirateHelper`, and a supervised brushing context. World 0 uses an 8-zone context, world 1 uses 12 zones, and worlds 2 and 3 use 16 zones. The `PirateCallback` interface carries prescribed-zone changes, lane changes, new gold or treasure, level completion and brushing completion. Its methods also read profile information and game progress. This gives a functional description for an independent game whose controls eventually use a validated zone detector. [Independent detector tests](independent-zones.md)

## Game downloads and previously installed copies

In 2.13.0, `hs.b.refreshAssets` reads the bundled minimum versions and asks the server for compatible bundles. `is.a.a` declares the relative Retrofit GET path `v1/assetbundle/?os_device=ANDROID` with query parameter `loader_version`. The production environment in `ed0.g$e.a` uses `https://api.p.kolibree.com`. For each game the response schema (`is.c`) carries a version, `projectassets_url` and `scenes_url`. The downloaded project assets and scene data are therefore separate from the bootstrap code in the APK.

One ordinary anonymous HTTPS request with `loader_version=3.0.3` returned **HTTP 401** on December 2, 2026 Pacific time. The server returned JSON error E01 reporting missing client credentials. This establishes that the route responded and withheld the bundle catalog. No credentials were supplied, no bundle URLs were returned, and no game files were retrieved. Whether a previously configured official app can still fetch them remains untested. [Production catalog route](https://api.p.kolibree.com/v1/assetbundle/?os_device=ANDROID&loader_version=3.0.3)

The app stores separate server and local bundle records in SharedPreferences (`hs.a`). When Unity reports a ready download, the game service records its URLs and version as local. `es.b.c` distinguishes `NotInstalled`, `MandatoryUpdateRequired`, `UpdateAvailable` and `Ready`. Its `start` method retrieves the local record. The bridge (`es.a`) sends `StartDownload` or `StartGame` with the game ID, project-asset URL and scene URL to Unity's `GameLoader`. A failed catalog refresh is caught in `hs.b.c`. A preserved installation with matching downloaded data therefore has a plausible route into an existing game, but the local preference record alone does not prove the scene bytes still exist. The Unity cache location, offline launch through the official app, and account behavior after closure remain unverified.
