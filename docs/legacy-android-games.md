# GoPirate scenes in the earlier Android apps

**December 13, 2026 · Static preservation on Apple Silicon.** Nineteen signed Android packages contain six built Unity scenes and supporting game data. Five distinct Unity data sets survive. The clearest example is **Colgate Connect 1.0.6 (1848)**, package `com.colgate.colgateconnect`. These are earlier builds of the game. The [later hum app](android-games.md) expects separate project and scene downloads. We have no evidence that it can load these files, that the game version is identical or that a hum handle can play the earlier game.

## Which files to look for

Use the [archive index](../evidence/legacy-android-games.tsv) to identify an authorized private copy by package, build code and SHA-256. Read the rows in build-code order within each package. Version labels can mislead here. Kolibree 2.11.2 (282) precedes 2.1.4 (1864). Two different apps even share build number 2049.

| Android package and public listing | Embedded GoPirate | Loader scene only |
| --- | --- | --- |
| [Kolibree](https://apkpure.net/kolibree/com.kolibree/versions) · `com.kolibree` | 14 inspected builds from 2.0.2 (225) through 2.2.3 (2049) | 2.6.0 (3534) and 2.6.1 (3570) |
| [Earlier Colgate Connect, later Colgate Smile](https://apkpure.net/colgate-smile/com.colgate.colgateconnect/versions) · `com.colgate.colgateconnect` | 1.0.6, 1.0.7, 1.1.1, 1.1.3 and 1.1.4 | 11 inspected builds from 1.2.0 (2144) through 3.1.0 (5922) |

These 32 downloads are separate from the [38 hum archive forms](android-archive-inventory.md). The catalog returned 16 entries per legacy package. The publisher may have distributed additional releases. The 1.1.4 label reads **Colgate Connect**, as does 3.0.0. The 3.1.0 label reads **Colgate Smile**.

## What survived

All 19 game packages pair six scene entries in `assets/bin/Data/globalgamemanagers` with `level0` through `level5`. The scene order is Splash (sometimes `0_Splash`), Fake, Intro, Home, Map and Runner. Seven builds use the explicit `Assets/gopirate/Scenes/` prefix. The other twelve use `Assets/Scenes/`. All 19 contain the GoPirate lane and prescribed-zone callbacks in both Android code and the managed Unity assembly. A search just for UnityFS bundle headers would miss this packaging.

For each distinct data fingerprint we opened one representative with UnityPy 1.25.2. Counts below cover the whole Unity data set, including engine resources. They are object counts, with no assumption that every object appears during play.

| Representative | Unity | Texture2D | Sprite | Mesh | AudioClip |
| --- | --- | ---: | ---: | ---: | ---: |
| Kolibree 2.0.2 (225) | 5.6.0f3 | 162 | 111 | 144 | 41 |
| Kolibree 2.0.6 (246) | 5.6.0f3 | 162 | 111 | 144 | 41 |
| Kolibree 2.11.2 (282) | 2017.2.0f3 | 162 | 111 | 144 | 41 |
| Colgate Connect 1.0.6 (1848) | 2018.2.11f1 | 262 | 510 | 144 | 41 |
| Kolibree 2.2.3 (2049) | 2019.1.0a9 | 168 | 115 | 144 | 41 |

- **Scene contents.** Each Map contained 456 GameObjects and each Runner contained 149. Object names identify pirate characters, a ship, gold and treasure controls. The supporting data includes textures, sprites, animation clips and audio. All 41 audio ranges per representative resolved to nonempty FSB5 data, including menu music and three island tracks. This was a byte check without playback.
- **Parser limits.** The texture counts include zero-sized font placeholders. UnityPy's default 2019.1.0a9 mesh and player-settings readers failed on the last representative. Using the 2019.1.0b1 mesh schema consumed each of the 144 object records exactly and yielded positive vertex counts and nonempty index buffers. This is a compatibility observation. Rendering and runtime behavior remain untested.
- **Cross-check.** The last row's entire Unity data fingerprint also matches Kolibree 2.1.4 and four earlier Colgate Connect releases (1.0.7, 1.1.1, 1.1.3 and 1.1.4). These are six deliveries of one data set. The surrounding Android apps differ.

## What changed with the loader

The other 13 packages contain only `Assets/BundleLoader/loader.unity` in the scene list and have the Android asset catalog route in DEX. Eleven specify Loader 2.0.5, GoPirate 2.5 and Rabbids 2.6. The two 3.x Colgate packages specify Loader 3.0.3, GoPirate 2.5 and Rabbids 2.7. Their complete Unity data fingerprint matches the [ARM64 hum 2.17.0 archive](android-games.md#surface-archive-and-runtime-check). The earlier six-scene packages lack that version manifest. Assigning them GoPirate 2.5 would be speculative.

The [hum catalog study](android-games.md#catalog-and-eligibility) established separate project and scene URL fields. An independent follow-up reported unsuccessful requests using an older client. No verifiable catalog response or bundle files accompanied the report. Failure alone cannot establish credential revocation, server shutdown or deletion of content. This archive study used no Kolibree credentials or service calls.

## Rabbids Smart Brush

Kolibree's [2016 announcement](https://lidt_ces.vporoom.com/Kolibree/index.php?item=122511&s=34335) and [launch release](https://eldiariony.com/latinowire/kolibree-and-ubisoft-team-up-to-help-kids-prevent-cavities/) distinguish a standalone iOS app from Go Pirate inside Kolibree. [The former store link](https://www.producthunt.com/products/rabbids-smart-brush) identifies Apple ID `1108446377`. All 71 [hum iPhone deliveries](ios-games.md) declare the `iOSKolibreeRabbidsSmile` query scheme. That permits checking for another app. It supplies no evidence of its installed contents.

On December 13, Apple's public ID lookup returned zero results in the US, France, UK, Canada, Germany, Japan and Australia. Internet Archive metadata searches for the title, ID and scheme returned no match. Licensed redownload was not tested. No standalone Rabbids package was inspected. Some six-scene builds contain Rabbids script names, including Colgate Connect 1.0.6, but none lists a Rabbids scene. No separate verified Rabbids download source was found.

## Recheck without a phone

1. Use a private copy outside the checkout. Compare its whole-file SHA-256 against the index. On the Mac we used Android SDK Build Tools 36.0.0 with JDK 21. For each APK check `apksigner verify --verbose --print-certs FILE.apk` and `aapt2 dump badging FILE.apk`. Compare package and version code, and version name on the base. For an XAPK check every enclosed APK. The 30 APKs and two 20-component XAPKs gave 70 successful signature checks. Signer consistency is evidence of continuity. It does not authenticate the mirror as the publisher.
2. The single signer SHA-256 was `904f245efc0956628fee3c4e0d706a54cad39aab1d486b717845d2f68776711a` for Kolibree and `8c9ea85be2cb6551051172f4cf0660798508eac8bcd65e16baadd10a730a404f` for the earlier Colgate family. The hum app has a [different signer](../evidence/android-archives.json).
3. Run the following with Python 3.11+ against a matching standalone or base APK, replacing the example path. It reads only ZIP entries. For XAPKs the index combines the Unity files across all components, counting identical paths once. Compare `level_sha256` for numbered scene files and `data_sha256` for everything under the Data prefix. The fingerprints use the original split pieces.

```sh
python - "/path/to/verified.apk" <<'PY'
import hashlib, re, sys, zipfile
prefix = "assets/bin/Data/"
with zipfile.ZipFile(sys.argv[1]) as z:
    names = sorted(n for n in z.namelist() if n.startswith(prefix) and not n.endswith("/"))
    levels, data = hashlib.sha256(), hashlib.sha256()
    for name in names:
        key = name[len(prefix):]
        entry = key.encode() + b"\0" + hashlib.sha256(z.read(name)).digest()
        data.update(entry)
        if re.fullmatch(r"level\d+", key):
            levels.update(entry)
    print(re.findall(rb"Assets/[ -~]+?\.unity", z.read(prefix + "globalgamemanagers")))
    print(levels.hexdigest(), data.hexdigest())
PY
```

For object inspection, join each `.split0`, `.split1`, … series in numeric order in memory before loading it under the unsplit filename. Keep the originals intact. Check the BuildSettings scene list, GameObject counts in each numbered file and AudioClip resource offsets and sizes against their companion files.

## What would establish offline play

All 19 embedded versions ship Unity for 32-bit `armeabi-v7a` and `x86`. The installed Android 16 (API 36) ARM64 image on the Mac listed no 32-bit ABI. The Android SDK model enum in Kolibree 2.2.3 and Colgate Connect 1.0.6 and 1.1.4 lists Kolibree, Ara and Connect M1/E1/E2. No hum HE1 or HB1 entry was present. The [vendor FAQ](https://filecache.vporoom.com/mr5vpo_showstoppers_mwc/179335/download/Kolibree-FAQ-2-17.pdf#page=2) documents Ara support. A shared game interface alone cannot establish HE1 support.

A future test needs a fresh, isolated Android environment with a matching 32-bit ABI. Start with the unmodified 1.0.6 package, which parsed cleanly. Keep the network disabled. Record the first screen reached and whether Map and Runner actually open after cold launch. If onboarding blocks play, preserve that result separately. A later hardware test would require permission and a spare with disposable data. Verify brush recognition, motor start, zone-driven lane changes and completion separately. Leave preserved phones and signed-in guests untouched. For the hum-specific download, the useful new evidence would be a preserved game cache with both matching bundles or an official delivery.
