# GoPirate scenes in the earlier Android apps

**December 13, 2026 · Archive inspection and an [offline launch on Apple Silicon](#offline-test-of-colgate-connect-106).** Nineteen signed Android packages contain six built Unity scenes and supporting game data. Five distinct Unity data sets survive. The clearest example is **Colgate Connect 1.0.6 (1848)**, package `com.colgate.colgateconnect`. These are earlier builds of the game. The [later hum app](android-games.md) expects separate project and scene downloads. We have no evidence that it can load these files, that the game version is identical or that a hum handle can play the earlier game.

Fresh offline setup in 1.0.6 stopped at a network error. [Search history](game-asset-search.md) · [Private archive and restore](game-asset-search.md#preserving-the-binaries) · [Scene and package checksums](../evidence/game-asset-evidence.json)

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

The [hum catalog study](android-games.md#catalog-and-eligibility) established separate project and scene URL fields. An early attempt with an older client failed. A later [successful catalog and download](game-asset-search.md#catalog-evidence) recovered GoPirate 2.5 and two other games for Loader 3.0.3. Map and Runner have the same GameObject counts as the earlier sets. That similarity cannot establish byte identity or compatibility with the earlier player.

## Rabbids Smart Brush

Kolibree's [2016 announcement](https://lidt_ces.vporoom.com/Kolibree/index.php?item=122511&s=34335) and [launch release](https://eldiariony.com/latinowire/kolibree-and-ubisoft-team-up-to-help-kids-prevent-cavities/) distinguish a standalone iOS app from Go Pirate inside Kolibree. [The former store link](https://www.producthunt.com/products/rabbids-smart-brush) identifies Apple ID `1108446377`. All 71 [hum iPhone deliveries](ios-games.md) declare the `iOSKolibreeRabbidsSmile` query scheme. That permits checking for another app. It supplies no evidence of its installed contents.

On December 13, Apple's public ID lookup returned zero results in the US, France, UK, Canada, Germany, Japan and Australia. Internet Archive metadata searches for the title, ID and scheme returned no match. Licensed redownload was not tested. No standalone Rabbids package was inspected. Some six-scene builds contain Rabbids script names, including Colgate Connect 1.0.6, but none lists a Rabbids scene. The [recovered Rabbids 2.7 bundles](game-asset-search.md#catalog-evidence) are for Connect. The standalone app remains a separate lead.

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

## Offline test of Colgate Connect 1.0.6

**Fresh offline setup stopped before the game.** On December 13, 2026 the unmodified [build 1848](../evidence/legacy-android-games.tsv) launched offline on an Apple M2 Max. Package Manager reported `versionName=1.0.6` and `primaryCpuAbi=armeabi-v7a`. The installed base APK from the first guest matched the archive SHA-256. A fresh install and a process cold start before profile entry both reached **Start the experience** and **Already have an account? Log in**. The login screen offered email and Facebook. We entered no credentials.

In another fresh headless guest we chose **Start the experience**, entered a fictional adult profile with permission for the terms and privacy choices, and selected **Join Colgate Connect**. Completing the birth date produced **Network unavailable**. Dismissing the error returned to welcome. Repeating the flow produced the same error. We stopped the test before confirming any post-error cold start. No brush selection, game card, Map or Runner appeared. This identifies a first-run dependency in these conditions. It leaves the behavior of an already provisioned installation unknown.

The APK contains a no-brush option and a prompt to connect a toothbrush for GoPirate. We did not reach either. The separate [2.17.0 hum test](android-games.md#mac-emulator-launch) reached a brush prompt after sign-in.

**Test environment.** A separate AOSP Android 7.0 image (API 24, `armeabi-v7a`, revision 7, build NYC) ran without a SIM, paired brush, Play services or restored data. The standard Android Emulator 36.1.9 launcher rejected the ARM target. The same SDK's native `qemu/darwin-aarch64/qemu-system-armel-headless` ran it with the emulator's `lib64` and `lib64/qt/lib` on the dynamic library path, `ANDROID_EMULATOR_LAUNCHER_DIR` set to the emulator directory and `-accel off -gpu host -feature -Vulkan -no-sim -no-snapshot`. This is a version-specific workaround. The guest's clock started in 1970. Avoid drawing conclusions about date-sensitive behavior.

**Verification record.** We blocked outbound Internet access at the host before boot, allowing loopback for local control. With the disposable guest explicitly selected, airplane mode read `1`, Ethernet was down and Android reported `Active default network: none`. Recheck after each boot. The following commands summarize the checks and launch with a dedicated ADB server. Substitute the test server port, disposable emulator serial and [verified private APK path](#recheck-without-a-phone). Stop before installation if the target, network isolation or APK identity is uncertain.

```sh
adb -P "$PORT" -s "$SERIAL" emu avd name
adb -P "$PORT" -s "$SERIAL" shell getprop ro.product.cpu.abilist
adb -P "$PORT" -s "$SERIAL" shell settings get global airplane_mode_on
adb -P "$PORT" -s "$SERIAL" shell dumpsys connectivity | grep 'Active default network'
adb -P "$PORT" -s "$SERIAL" shell ip route
adb -P "$PORT" -s "$SERIAL" shell 'su 0 ip link show eth0 | head -1'
```

The privileged link check above used the disposable AOSP debug image. We used the manifest launcher after verifying isolation.

```sh
adb -P "$PORT" -s "$SERIAL" install --no-streaming "$APK"
adb -P "$PORT" -s "$SERIAL" shell am start -W -n com.colgate.colgateconnect/com.kolibree.android.app.ui.welcome.WelcomeActivity
```

## What would establish offline play

All 19 embedded versions ship Unity for 32-bit `armeabi-v7a` and `x86`. The installed Android 16 (API 36) ARM64 image on the Mac listed no 32-bit ABI. The Android SDK model enum in Kolibree 2.2.3 and Colgate Connect 1.0.6 and 1.1.4 lists Kolibree, Ara and Connect M1/E1/E2. No hum HE1 or HB1 entry was present. The [vendor FAQ](https://filecache.vporoom.com/mr5vpo_showstoppers_mwc/179335/download/Kolibree-FAQ-2-17.pdf#page=2) documents Ara support. A shared game interface alone cannot establish HE1 support.

Repeating the same fresh install is unlikely to answer the gameplay question. A useful new test would need a safely preserved, already configured copy on a disposable target. Check whether Map and Runner open after a cold offline launch. A hardware test would require permission and a spare with disposable data. Verify brush recognition, motor start, zone-driven lane changes and completion separately. Leave preserved phones and signed-in guests untouched. A preserved hum game cache could establish how the official app stored and selected the recovered [download pair](android-games.md#android-catalog-and-bundle-files).
