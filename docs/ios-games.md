# Games in Colgate Connect for iPhone

**39 of the 71 inspected App Store deliveries contain compiled gameplay methods for GoPirate, Rabbids and Archaeology.** The 71 external IDs span 62 distinct marketing-version strings in the delivered adult iPhone bundles. The last inspected release containing the Unity player is **2.13.2, build 66135**, App Store external ID `867994139`. It preserves the games' methods, version manifest, Unity metadata and a loader scene. The loader also has a separate asset-bundle download path. A complete offline installation of any of the three games remains unverified. The [catalog and offline test notes](#catalog-and-offline-test) record the follow-up on GoPirate. [Per-archive game evidence](../evidence/ios-games.tsv) · [iPhone release inventory](ios-release-history.md)

**All six iOS downloads are preserved.** The [December 13 catalog](#ios-catalog-and-bundle-files) supplied separate project and scene URLs for all three games. The Mac verified the iOS files independently. [Cross-platform timeline and private archive](game-asset-search.md)

## What changed between releases

| Delivered app releases | External IDs inspected | Evidence in the adult iPhone payload |
| --- | ---: | --- |
| 1.0.2 through 1.10.1 | 21 | The app imports a game controller from `KLSDKGames_Simulator.framework`. Build 2 imports its status, download and launch interfaces. The app has English titles and activity artwork for all three games. The searched Unity player and Unity data files are absent. Starting and downloading are distinct operations in these interfaces. |
| 1.11.1 through 1.16.4 | 14 | The app carries `UnityGames.framework`, a native bridge named `KLSDKUnityGames` and `libgame_middleware`. The Unity executable exports gameplay methods for all three titles. Its version manifest identifies Loader 3.0.1 and Archaeology 2.2. |
| 2.0.2 through 2.13.2 | 25 | All three games and the loader remain. The manifest changes to Loader 3.0.3 and Archaeology 2.3. Starting with 2.9.1, the bridge is named `KLUnityGames`. |
| 2.14.3 through 2.20.0 | 11 | The Unity player, its bridge, version manifest and level data are absent. The GoPirate promotional movie, three English game titles, Rabbids and Archaeology artwork, and a native pirate-lane helper remain. Colgate's US release notes for 2.14.3, dated October 16, 2024, explicitly announce removal of GoPirates and the Test your angles activity. The notes say nothing about player access to Rabbids or Archaeology. |

The release ranges describe inspected deliveries. A main executable's import of the game controller establishes app integration. In 1.0.2 build 2, `KLSDKGames_Simulator` is an arm64 Mach-O built for the iOS device platform. Its name alone cannot establish what happened when the owner tapped a game. In 2.13.2, the app imports the shared `KLUnityGames.KLSDKGamesController` and its protocol. In 2.14.3 those imports disappear. [US listing and release dates](ios-release-history.md#us-listing-and-release-dates) · [Per-build imports and components](../evidence/ios-games.tsv)

## What the three games contain

The following names come from the exports of the iPhone `Frameworks/UnityGames.framework/UnityGames` executable in 2.13.2. Generated IL2CPP methods have a hash suffix, omitted below. The corresponding title-specific methods are checked in the per-build table.

| Game | Evidence from the shipped code | What it supports |
| --- | --- | --- |
| GoPirate | `_goPirate_prescribedZoneDidChange`, `_goPirate_shouldChangeLane`, `_goPirate_newGoldEarned`, `_goPirate_newTreasureFound` and `BrushController_goPirate_pirateDidCrossFinishLine` | The brush interface connects prescribed zones to lane changes. The game tracks gold, treasure and crossing the finish line. In `KLKML.framework/KLKML`, `PirateHelperImpl::getLane` accepts a supervised mouth-zone result. |
| Rabbids | `RabbidsGame_StartRace`, `RabbidsGame_Collectible_OnHarvest_Handler`, `RabbidsGame_SetupMouthModel` and `RabbidsGame_AraController_OnStartRunning_Handler` | A race with collectibles, a mouth model and a brush-running event handler. English activity text describes a fun run. |
| Archaeology | `ArchaeologyGameProgress_SetUnlockItem`, `ArchaeologyGameProgress_GetAllUnlockedObjectCount`, `ArchaeologySelectedCountry_DisplayUnlockObjects` and `ArchaeologyCharacterProperties_RefreshJaw` | The game tracks collectible objects and progress by country. English activity text describes searching for buried items with the brush. |

All 71 deliveries contain the lane helper and a protected configuration file named `KLKML.framework/ConfigFiles/pirate_lanes.json.enc`. The promotional `go_pirate_ad.mp4` and an English offer to download GoPirate first appear in 1.6.1 and persist through 2.20.0. All 71 have English titles for the three games. The GoPirate artwork marker disappears with the Unity player in 2.14.3. None of these static checks measured zone accuracy or confirmed which brush models could launch each title.

## What the archives preserve

In 2.13.2, `UnityGames.framework/Data/Raw/versions.json` pairs **Loader 3.0.3**, **GoPirate 2.5**, **Rabbids 2.7** and **Archaeology 2.3**. The earliest Unity-backed release inspected, 1.11.1 build 18632, names Loader 3.0.1 and Archaeology 2.2 with the same GoPirate and Rabbids versions. These are embedded component versions, separate from the App Store app's marketing version.

Each Unity-backed delivery carries 19 files under the player’s `Data/` directory. Comparing relative filenames and uncompressed bytes yielded two distinct directory fingerprints. All 14 deliveries in the first Unity group match each other, as do all 25 in the second group. The table records both full hashes. This comparison covers data files, including IL2CPP metadata, separately from the executable. [Per-archive fingerprints](../evidence/ios-games.tsv)

The only readable `Assets/….unity` scene path in the examined Unity player data is `Assets/BundleLoader/loader.unity` in `Data/globalgamemanagers`. Packaged files include `level0`, `sharedassets0.assets`, `resources.assets` and `Managed/Metadata/global-metadata.dat`. The loader scene and shared assets establish that part of the runtime is bundled. The scan found no standalone UnityFS, UnityWeb or UnityRaw asset-bundle header among the delivered files in that data directory.

The 2.13.2 native bridge exports `KLSDKGamesController.startDownload(forGame:progressHandler:completion:)` and an `assetBundleDownload(forGame:didProgress:)` callback. The Unity player exports `AssetBundleManager_LoadAssetBundle` and `BundleLoaderAndDownloader_gameLoader_downloadFinish`. English UI text offers to download GoPirate and handles a missing game. Together these explain why the IPA can preserve gameplay code without establishing that every world, character or level can be played from a clean offline install. The initial package comparison did not attempt a network request or a physical launch.

The [earlier Android packages](legacy-android-games.md) preserve built GoPirate scenes. Their compatibility with this iPhone runtime is unknown. The [standalone Rabbids investigation](legacy-android-games.md#rabbids-smart-brush) covers the separate iOS listing and the scheme found in all 71 deliveries.

## Catalog and offline test

In 2.13.2 build 66135, the iPhone game bridge imports `KLWebServices.UnityAssetsService`. That service accepts the loader version through `assets(loader:completion:)` and returns `KLAsset` records with `game`, `version`, `assetUrl` and `sceneUrl`. The bridge uses both URLs in its `UnityAssetUpdate` record. In `UnityGames.framework/UnityGames`, `UnityStartDownloadMessage` and `UnityStartGameMessage` take the project and scene URLs separately. The Unity player also has an `AssetBundleManager_LoadDependencies` export. These interfaces show how the app receives and passes the URLs. The readable iPhone metadata did not identify the exact catalog request or a fixed CDN path for GoPirate.

On December 11, 2026, anonymous GETs to the [candidate iPhone URL](https://api.p.kolibree.com/v1/assetbundle/?os_device=IOS&loader_version=3.0.3) and the [Android route](android-games.md#game-downloads-and-previously-installed-copies) returned **HTTP 401 E01**. We derived the `IOS` spelling from the Android request as a hypothesis. Its use by the iPhone client remains unconfirmed. On December 13 we verified both saved bodies byte for byte and checked all 19 packaged Unity files and the promo against the private 2.13.2 inventory. [Full response and search history](game-asset-search.md#catalog-evidence) · [Requests and file evidence](../evidence/game-asset-evidence.json)

| iPhone object | Where observed | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| December 11 error body | Candidate catalog request, missing client identification or signature | 214 | `eb350defd915db605c3422ec6769d9555dbdf4c861786b6aef31309903d5ca11` |
| Loader scene in 2.13.2 | `UnityGames.framework/Data/level0` | 6,344 | `558d871b00b577fb76d5a2137d6eebfbff30511957839cbdc3b3bed6bcb626a7` |

### iOS catalog and bundle files

On December 13, 2026 a separate Linux investigation reported **HTTP 200** for `os_device=IOS`, `loader_version=3.0.3`. That establishes an accepted catalog value. The precise request emitted by an iPhone was never captured. The table links the exact `projectassets_url` and `scenes_url` values from the response. They correspond to the bridge's project and scene roles. The Mac independently retrieved all six without credentials, totaling **80,925,773 bytes**. [Parsed response, scene paths and checksums](../evidence/game-asset-evidence.json)

| Game and bundle URL | Bytes | SHA-256 |
| --- | ---: | --- |
| [GoPirate 2.5 · project](https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_gopirate_2-5) | 21,029,631 | `41c53d5537c5aad3145a3692d98f3a7c4b2684548f615e534562bb3981eb467c` |
| [GoPirate 2.5 · scenes](https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_gopirate_2-5) | 225,220 | `d7fbd3565bf7b9fdb4304561a32db99a7f40bd9868c3d8f9ef19841c3d421d86` |
| [Rabbids 2.7 · project](https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_rabbids_2-7) | 21,674,557 | `fe57c4af5fa6da80a192021b7b8d6c45786a6fbc0b0a25e1aa22cf23ea3926ac` |
| [Rabbids 2.7 · scenes](https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_rabbids_2-7) | 189,190 | `a9d41e8c8e5374fdba351d67379ddbbd6cf9fec8da55be0881e1109e61863022` |
| [Archaeology 2.3 · project](https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_archaeology_2-3) | 37,682,330 | `71fdf9a9aa0555d54903495fce7506635c82d548733468bf504bca464e719fa4` |
| [Archaeology 2.3 · scenes](https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_archaeology_2-3) | 124,845 | `9b545f7d8d4927a1226ab8bd107d8a1e0578029b14a642dd4241f4c113ff7c19` |

The 71-byte game version manifest in 2.13.2 matched Android 2.17.0 exactly. The packaged loader scenes differ, as do the delivered bytes of every matched bundle pair. Unity identifies all six iOS files as iOS builds. Preserve the platform folders separately. A download for Loader 3.0.3 cannot establish compatibility with the earlier 3.0.1 player.

### What remains untested

The iPhone host passes a profile ID, toothbrush ID and toothbrush model into `KLSDKGamesController.start`. It has a model-rejection message, and `KLToothbrushInteractorProvider` exposes a raw-data handler. The bundled middleware has supervised session interfaces for 8, 12 and 16 mouth zones. These interfaces suggest a local route from brush motion to the game. Which hum models are admitted, whether an existing profile can start offline, and whether a clean installation can obtain the content are open. Colgate's December 11, 2026 US account deadline has passed. File availability on December 13 leaves account access and stock app provisioning open. [Colgate retirement notice](https://shop.colgate.com/pages/colgate-connect-retirement)

The only connected physical iPhone inspected on December 11 had 2.20.0 (69065), which lacks the GoPirate player. No installation, app launch or physical game session was performed. A previously configured iPhone with 2.13.2 and GoPirate still downloaded would test the cached path. A compatible spare on iOS or iPadOS 15 or later can test whether the archived IPA can still be installed with its existing Apple license and whether the official app can provision a game from scratch. [Apple Configurator app workflow](https://support.apple.com/guide/apple-configurator-mac/cad4cd08c03/mac) · [iMazing local IPA import and install](https://imazing.com/guides/how-to-manage-apps-without-itunes)

Keep the only copy of an installation or history intact. For a cached-game test on a spare with expendable data, disable Wi-Fi and cellular while leaving Bluetooth on, then cold-launch the app. Check whether the profile and GoPirate tile open, a playable world starts with a known hum handle, and changing brushing zones moves the pirate. If possible, finish one session and verify progress after a second offline launch. This tests the cached game for that handle and account state. A Finder backup can preserve eligible app data. Apple excludes the app cache and temporary directories, so a Finder backup alone cannot establish that separately downloaded bundles were saved. [Apple file-system and backup guidance](https://developer.apple.com/documentation/foundation/using-the-file-system-effectively)

## Coaching and points

**Mind your speed** and **Test your angles** are short brushing-technique exercises. Their English instructions ask the user to maintain the speed or angle on each segment. **Question of the day** offers an oral-care quiz and points. **Guided brushing** gives mouth-zone prompts and feedback. Colgate's notes attribute removal of Mind your speed to 2.13.2 on August 6, 2024, and removal of Test your angles to 2.14.3. All these features can leave text, history labels or artwork in later packages. The 2.20.0 main manifest also retains the `iOSKolibreeRabbidsSmile` app-query scheme, which documents a permitted external-app lookup. [US listing and release dates](ios-release-history.md#us-listing-and-release-dates) · [Guided processing in the adult iPhone app](ios.md)

## Reproduce the comparison

On macOS with Xcode tools available, pass the downloaded IPAs directly. To verify a requested external ID, name the archive with that numeric ID or supply `ID=/path/to/archive.ipa`. The checker reads the delivered external ID from the store metadata and rejects mismatches. It emits only the article's package evidence.

```sh
python3 tools/inspect_ios_games.py "$IPA_DIR"/*.ipa > "$PRIVATE_DIR/ios-games.tsv"
```

The inspector follows the main app and framework `CFBundleExecutable` values, reads imports and exports using `xcrun dyld_info`, and demangles Swift symbols using `xcrun swift-demangle`. It inventories iPhone assets by name with `assetutil --info` and reads the app's English `Localizable.strings` tables. The scan excludes Watch apps and extensions. It reports the SHA-256 of the Unity data tree by sorting relative filenames and hashing the concatenation of each UTF-8 filename, a NUL byte and the 32-byte SHA-256 digest of that member's content. A dash represents no match for the column's stated marker. A zero in a Boolean column means that the scan found no match. [Inspector](../tools/inspect_ios_games.py) · [Per-archive results](../evidence/ios-games.tsv)
