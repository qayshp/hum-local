# Finding and preserving the Connect games

**Recovered on December 13, 2026.** GoPirate 2.5, Rabbids 2.7 and Archaeology 2.3 each have a project file and a scene file for each platform. We downloaded all **12 files (149,727,442 bytes)** on the Mac and verified their hashes and Unity contents. See [Android URLs and hashes](android-games.md#android-catalog-and-bundle-files), [iOS URLs and hashes](ios-games.md#ios-catalog-and-bundle-files) and the [catalog responses and evidence](../evidence/game-asset-evidence.json).

**An earlier generation also survives.** Nineteen [older Android packages](../evidence/legacy-android-games.tsv) include six built GoPirate scenes each, in five distinct Unity data sets. We [restored and verified private archives](#preserving-the-binaries) of both generations. The recovered Rabbids files belong to Connect. The standalone Rabbids Smart Brush app remains a separate lead. The [later GoPirate test](android-games.md#offline-gopirate-with-a-virtual-he1) demonstrated offline play in Android 2.17.0 with simulated input. Physical controls remain unverified.

## Search history

Dates are Pacific time. The sequence uses commits, preserved responses and local archive checks. Separate reports are labeled where there was no file to verify. The Surface and Mac sometimes examined different apps with similar names. See [how the two AI investigations worked together](parallel-ai-investigations.md) for what each contributed and how to repeat the approach.

### December 2, 2026 · Establishing which builds to keep

1. **Surface, Android.** The [first comparison](https://github.com/qayshp/hum-local/commit/8bbb50b) included hum 2.11.0, 2.13.0 and 2.27.0. The [later game comparison](https://github.com/qayshp/hum-local/commit/2391670) found the Unity player and Pirate activities in the two older builds. The newer one still had artwork. Looking for the artwork alone would have overstated what survived.
2. **Mac, iPhone.** The [initial handoff](https://github.com/qayshp/hum-local/commit/94b571f) led to [three licensed downloads](https://github.com/qayshp/hum-local/commit/0bb082a), 2.20.0, 2.19.0 and 2.18.2. All three postdated removal. The [expanded inventory](https://github.com/qayshp/hum-local/commit/4c6d561) covered 71 deliveries across 62 version labels. Of those, 39 contained compiled methods for all three games. The last with Unity was **2.13.2 (66135)**. Apple's US release history places removal at **2.14.3 on October 16, 2024**. The promo video and lane configuration persisted. [iPhone evidence](ios-games.md#what-changed-between-releases)
3. **Surface, Android.** The [expanded comparison](https://github.com/qayshp/hum-local/commit/2391670) covered 38 archive forms across 33 releases of `com.colgate.hum`. Twenty-nine forms from 24 releases carried game declarations. **2.17.0 (6825)** was the last with GoPirate, followed by 2.18.0 without it. In 2.13.0 the app asks a catalog for two URLs. An anonymous Android request returned HTTP 401 E01. Rabbids appeared in the manifest of game versions, while the examined consumer Activities list omitted its card. [Android launch logic](android-games.md#starting-a-game-and-controlling-it)

### December 3 · Why a clean guest matters

A [fresh Android 2.16.0 guest](https://github.com/qayshp/hum-local/commit/40180fe) reached email or Google onboarding offline. Separate testing of [2.27.0 with simulated dates](android-retirement-test.md#observed-launches) showed that pressing Back from the retirement screen could clear app data offline. The US account deadline has since passed. A preserved installation could hold the only cached copy. Leave it intact. Those tests do not establish the behavior of older packages or iOS.

### December 11 · Separating the player, catalog and downloaded files

1. **Mac, iPhone.** The [2.13.2 inspection](https://github.com/qayshp/hum-local/commit/9e60634) recovered the 19 Unity data files and promo and traced two URL fields through the native bridge. The only readable Unity scene path in those files was the loader. The connected iPhone had 2.20.0. No spare was tested for a licensed installation. A Finder backup can omit app caches. The later recovery of brushing history from a backup did not test game delivery.
2. **Mac, catalog.** Plain HTTPS requests for Loader 3.0.3 used the Android route and, separately, the candidate iPhone value `IOS`. Both returned [the same error body](#catalog-evidence). The APK confirms the Android parameter. The later Linux result established that the service accepted `IOS`. We still have no request capture from the iPhone client.
3. **Surface, archive scan.** A [second inventory](https://github.com/qayshp/hum-local/commit/7be04b5) checked 407 APK entries and splits across the 38 forms and 452 loose candidates. No tested file began with a standalone UnityFS, UnityWeb or UnityRaw header. Both Android 2.17.0 layouts exposed the loader scene. There was no compatible guest available on the Surface for that run. A header scan cannot exclude game data embedded in ordinary Unity player files.
4. **Mac, stock Android.** [An ARM64 guest](https://github.com/qayshp/hum-local/commit/cf6e16b) ran the signed 2.17.0 ARM64 base and three splits. The other archive with the shorter filename was ARMv7. The owner reported an email link opening to HTTP 500 in a browser. [Opening the fresh link in the installed app](https://github.com/qayshp/hum-local/commit/fa85a64) completed sign-in. Activities displayed GoPirate. Selecting it required a connected smart toothbrush. No download control appeared. No physical brush was paired.
5. **Mac, code and cache.** [Tracing the Android client](https://github.com/qayshp/hum-local/commit/388fd41) showed that card rendering can refresh catalog state before the brush check. A visible card alone cannot tell us what the server returned. Unity requests the project first, then scenes. The expected `gopirate` cache was absent from readable storage and the signed app's private files were inaccessible. Encrypted traffic, a saved URL or a Ready flag would each be insufficient proof of intact files. [Cache locations and completion callbacks](android-games.md#bundle-transfer-and-cache)

### December 11–12 · What the saved emulator established

The [signed-in guest](https://github.com/qayshp/hum-local/commit/046ca3d) was preserved and a [named checkpoint restored offline](export-fields.md#offline-restore-on-the-mac). It displayed Journal history. The test established that part of the app state survived restoration. It did not demonstrate a cached game. The separate firmware checks and their HTTP 204 results concern another service operation.

### December 13 · Looking beyond the hum app

- **Where the searches crossed.** Before either recovery report appeared, the parallel investigation shared a lead on an old Kolibree APK and the owner suggested investigating the standalone Rabbids app. The Mac search expanded to earlier builds of both Android families. The follow-up identified hum 2.17.0 build 6825, already in the Mac archive. Neither early report included game files or successful catalog results. The [embedded scene inventory](../evidence/legacy-android-games.tsv) predates the separate Linux catalog result.
- **Public search, reported by the Linux investigation.** Internet Archive, the Wayback Machine, GitHub, APKPure, APKMirror, Aptoide, apk.gold and general web searches yielded installer leads without a verified loose bundle. For hum 2.17.0 the report describes an HTTP 403 challenge, a browser cross-origin error and a canceled download before obtaining the ARMv7 XAPK. An expired certificate on a historical API host and TLS handshake failures on two other hosts left those paths unresolved.
- **Older client, checked separately.** The Linux investigation found Kolibree 2.6.1 on apk.gold. The Mac's [build 3570](../evidence/legacy-android-games.tsv) matched the reported 94,020,939-byte length and the sizes of its loader files. Only `Assets/BundleLoader/loader.unity` appeared in the scene scan. Its manifest lists Loader 2.0.5, GoPirate 2.5, Rabbids 2.6 and Archaeology 1.3. The matching GoPirate label alone would have missed the different loader and companion versions. See `packaged_files.kolibree_loader_comparison` in the [evidence](../evidence/game-asset-evidence.json).
- **Failed catalog routes, reported.** The Linux run returned HTTP 401 E02 for 64 variations with the older client and for the hum 2.17.0 default configuration. Web application identifiers also failed to establish catalog access. Those observations do not establish revocation, service shutdown or deletion of any files.
- **Standalone Rabbids.** Contemporary announcements distinguish the separate iOS product from GoPirate inside Kolibree. The iPhone query scheme, script names and game versions were leads. Searches by Apple ID in seven storefronts and Internet Archive metadata yielded no matching standalone delivery. A licensed redownload remains untested. None of the early six-scene builds lists a Rabbids scene. [Sources and scope](legacy-android-games.md#rabbids-smart-brush)
- **Successful recovery of the embedded games.** We checked the built scene list and numbered level files in the older `com.kolibree` and `com.colgate.colgateconnect` families. [Inspection of 32 packages](https://github.com/qayshp/hum-local/commit/eac011a) verified 70 APK signatures including splits. Fourteen Kolibree and five earlier Colgate builds contained Splash, Fake, Intro, Home, Map and Runner. The other 13 had just the loader. The older games lack a version manifest that would tie them to GoPirate 2.5.
- **Content check.** Each of five representatives yielded 456 Map and 149 Runner GameObjects, plus 41 nonempty FSB5 audio ranges. The default UnityPy reader failed on some 2019.1.0a9 objects. A 2019.1.0b1 mesh schema consumed all 144 mesh records exactly. That recovered mesh structure without validating the remaining player settings, rendering or playback. [Object counts and parser limits](legacy-android-games.md#what-survived)
- **Offline test.** All 19 require a 32-bit ABI. The installed ARM64 Android 16 guest lacked one. On the Mac the standard launcher rejected ARMv7, an older Intel engine was slow under translation and two native graphics options failed to initialize. The SDK's native ARM emulator with host graphics successfully ran Android 7.0. A windowed restart stalled in Android System UI. A fresh headless guest completed the [stock Colgate Connect 1.0.6 test](legacy-android-games.md#offline-test-of-colgate-connect-106). A synthetic profile reached the birth-date step twice. Both attempts gave **Network unavailable** before brush selection. There was no test of Map, Runner or brush input. We stopped the disposable guests and concentrated on the files.

### December 13 · The catalog result that changed the conclusion

1. **Linux, parallel investigation.** While the offline test was underway, pull request 9 (`be68d18`) supplied two successful HTTP 200 response objects for Loader 3.0.3 plus the 12 file URLs, lengths, hashes and object counts from Python 3.12.3 with UnityPy 1.25.4. The investigation distinguished the app's production client configuration from its default configuration and reported success without a personal account session. It records HTTP 400 E70 for `IPHONE` and success for `IOS` and `ANDROID`. These are results for the catalog only. The scope of access to any other service is unknown. The Linux investigation used the ARMv7 form of hum 2.17.0. The [archive index](../evidence/android-archives.json) confirms the two architecture deliveries. The base APK SHA-256 matches the Mac ARM64 delivery, while the enclosing XAPKs differ.
2. **Mac, independent retrieval.** We compared the response objects with the reported file list. Every URL was a plain HTTPS CloudFront address with no query string. Fresh GETs to those exact addresses returned HTTP 200 for all twelve, without cookies, an account or client credentials. All sizes and SHA-256 values matched. We did not replay the catalog authentication or capture an iPhone catalog transaction. The response objects in the evidence file are parsed JSON from the Linux report. The file checks come from the Mac.
3. **Mac, independent content check.** UnityPy 1.25.2 parsed every file. All twelve object counts matched the earlier Linux report. The two platforms have the same scene names and counts for a game, yet corresponding file hashes differ. The six GoPirate scenes include Map and Runner, with the same 456 and 149 GameObjects seen in the much older players. Those counts establish continuity in structure. They do not establish identical assets or interchangeable files.
4. **Preservation.** We kept the responses, platform directories and original bytes together and tested the restore. The question has shifted from locating the assets to preserving independent copies and understanding which runtime conditions are necessary for play. More attempts at a fresh offline installation would repeat the known onboarding failure.

## Catalog evidence

Both saved **anonymous** December 11 responses were 214 bytes. Their SHA-256 was `eb350defd915db605c3422ec6769d9555dbdf4c861786b6aef31309903d5ca11`. Here is the complete JSON body, without a trailing newline in the original.

```json
{"internal_error_code":1,"message":"E01: Need valid client credentials.","detail":"Missing client-id or client signature.","http_code":401,"display_message":"Wrong request (missing client-id or client signature)."}
```

The [evidence file](../evidence/game-asset-evidence.json) retains these probes under `anonymous_probes`, the successful December 13 response objects under `catalog.reported_results` and independent measurements under `downloads.platforms`. Catalog access and file access are separate. The service required a client identity for the catalog while its file host served the listed objects directly on December 13. Future availability remains unknown.

| Component | Android | iOS |
| --- | ---: | ---: |
| Catalog loader | 3.0.3 | 3.0.3 |
| Bundle count | 6 | 6 |
| Downloaded bytes | 68,801,669 | 80,925,773 |
| Unity build target | Android (13) | iOS (9) |

We rechecked all twelve original files inside the preserved ZIP. Each starts with `UnityFS`, followed by a big-endian format version of **7**, the generic string `5.x.x` and engine revision **2019.4.29f1**. Use the revision for player compatibility research. For each game the project bundle has the streamed-scene flag off, the scene bundle has it on, and both metadata dependency lists are empty. The host still passes both URLs to Unity. The counts below are serialized objects in each platform's files. Scene names are from the container, with spelling preserved and no claim about play order.

| Catalog game | Project objects | Scene objects | Scene names on both platforms |
| --- | ---: | ---: | --- |
| GoPirate 2.5 | 23,052 | 3,837 | `0_Splash`, `Fake`, `Home`, `Intro`, `Map`, `Runner` |
| Rabbids 2.7 | 14,878 | 3,676 | `00_entry`, `01_main` |
| Archaeology 2.3 | 5,601 | 2,587 | `0_init_archaeology`, `game_archeology`, `intro_archeology`, `scenette_archeology` |

The Mac check reproduced the object counts by type reported in the Linux investigation for both platforms. Each GoPirate project contains 2,435 MeshFilters, 128 Texture2D objects and 41 AudioClips. Its scene file contains 930 MonoBehaviours. Each Rabbids project has 680 meshes and 212 Texture2D objects, and each Archaeology project has 277 Texture2D objects. See `downloads.selected_type_counts` in the evidence. These are subsets of the totals above.

For a future capture, retain the raw response privately with time, platform, loader, game version and source. Record stable public URLs and hash the original responses separately from any cached representation. Keep credentials and links that grant access private. A game in the catalog may still lack a card in a particular app. File verification ended here. The [later offline experiment](android-games.md#offline-gopirate-with-a-virtual-he1) tested the recovered GoPirate pair in the stock Android app.

## Preserving the binaries

Keep the platform directories intact. Android and iOS use the same filenames for different bytes. Two archives on the Mac were restored to empty temporary directories and verified on December 13. ZIP digests identify these exact containers, including metadata. For repacks compare individual files as well.

| Private archive | ZIP bytes | SHA-256 |
| --- | ---: | --- |
| `Unity-3.0.3-bundles.zip` | 149,741,366 | `64502c3c86147f50b3653d3bee5ed6aa274b42e46fdec2763bc2644a70515c9e` |
| `GoPirate-embedded-originals.zip` | 1,229,892,592 | `414efb6d6c1b1d93598ee7e9dc676a224f30950b9411ba5b2024afaa1cd6d090` |

**Later downloads.** The first ZIP holds the 12 original bundle responses under `ANDROID/` and `IOS/`, two formatted catalog response objects, a verification manifest and `SHA256SUMS`. All 15 listed files passed after extraction. The extra ZIP bytes cover the metadata and packaging. No installer, login, emulator or client key is required to verify the files.

**Embedded games.** We matched all 19 original APKs to the [archive inventory](../evidence/legacy-android-games.tsv) and rehashed every Unity member. Counts below include engine resources and original split pieces. Bytes are uncompressed totals under `assets/bin/Data/`. Short fingerprints identify the [full directory hashes](../evidence/game-asset-evidence.json). They are distinct from a whole APK or remote file hash.

| Representative | APKs sharing data | Members | Bytes | Data SHA-256 prefix |
| --- | ---: | ---: | ---: | --- |
| Kolibree 2.0.2 (225) | 2 | 560 | 186,533,525 | `0f49f2fd7706` |
| Kolibree 2.0.6 (246) | 4 | 560 | 186,534,033 | `2123916b8b36` |
| Kolibree 2.11.2 (282) | 6 | 603 | 190,022,248 | `90849f90871a` |
| Colgate Connect 1.0.6 (1848) | 1 | 699 | 270,587,702 | `881780bd7a4b` |
| Kolibree 2.2.3 (2049) | 6 | 593 | 192,271,577 | `18534c8f92ed` |

The second ZIP contains the 19 complete signed APKs, inventory, file checksums, per-member manifests for the five sets and a readme. It excludes accounts, IPAs, emulator data and logs. All 22 listed files passed after extraction. We checked the lengths and SHA-256 values of 11,235 Unity entries across the restored packages.

### The separate Linux package and release proposal

The Linux and Mac investigations packaged the same set of 12 downloads differently. Use the ZIP hash to identify the container and the [bundle check](#check-a-restored-or-repacked-bundle-set) to compare payloads. Neither bundle ZIP includes the 19 older installers.

| December 13, 2026, Git commit times (Pacific) | Record |
| --- | --- |
| 02:44–03:13 | The Linux catalog report (`be68d18`, [PR #9](https://github.com/qayshp/hum-local/pull/9)) supplied the URLs. [PR #10](https://github.com/qayshp/hum-local/pull/10) recorded the independent Mac downloads and restore checks and merged as [`e300927`](https://github.com/qayshp/hum-local/commit/e3009270f44d7b0181a8f0397c0804191e0f1a96). |
| 03:26–03:29 | On `docs/unity-asset-recovery`, [`5512d0a`](https://github.com/qayshp/hum-local/commit/5512d0a32cd7b6de30b3f673357f01036afc4ffe) recorded the Linux ZIP and proposed release steps. [`fe94c51`](https://github.com/qayshp/hum-local/commit/fe94c51fdbf47d297b2c47d3fdb01a10be78629e) added the builder and release notes and reported the same ZIP hash on rebuild. These commits came after the PR #10 merge. |
| 12:03 | [`42489e2`](https://github.com/qayshp/hum-local/commit/42489e2bc6bc22072a17b4305bcec10694202770) distinguished the Linux package from the restored Mac ZIP. The [Android gameplay test](android-games.md#one-profile-and-one-virtual-he1) came later. The original release notes describe parser checks only. |

**Historical Linux ZIP** — `colgate-unity-assets-2026-12-13.zip`, 149,778,474 bytes, SHA-256 `62ebc6930c7957e970eaca2413aa39aeebe65ac80113a7da24f1b955d762909f`. The builder used sorted entries, fixed timestamps and a top-level `colgate-unity-assets-2026-12-13/` directory. Its 15 files include the checksum list itself. The branch reports 14 passes after extraction, covering 12 bundles, `README.md` and `manifest.json`. The Mac bundle ZIP instead has 15 checksums plus the list itself.

On December 25, 2026 the Mac compared the committed bundle rows at `fe94c51` and [`17f7e3c`](https://github.com/qayshp/hum-local/commit/17f7e3c6c64482d7008824523ca6d33d29bf8148). All 12 agreed on platform, game, version, role, URL, length, SHA-256 and object count. That first comparison used metadata only. The [later offline check](#reproducing-the-linux-zip) tested the container itself.

**Keep the historical package private.** Its builder copied catalog credentials into the manifest. Do not carry that manifest into a new package. For a fresh private copy, stage only the verified bundles, a readme recording source and date, and [reviewed evidence](../evidence/game-asset-evidence.json). Generate a new checksum list for every other file. Record the ZIP size and SHA-256 separately, then restore and recheck. Changed metadata will give a new archive identity.

The proposed GitHub tag `unity-assets-2026-12-13` and Internet Archive identifier `colgate-connect-unity-assets-2026-12-13` were planning labels. The runbook proposed attaching the ZIP and checksums and checking a fresh download from each host. It reported no uploads. A temporary rehearsal would also expose the contents and would provide no durable backup. The [December 24 hosting review](licensing.md#public-hosting) keeps the files private. No public release was approved or made in this reconciliation.

### Reproducing the Linux ZIP

**December 25, 2026 · Mac, macOS 27.3, Python 3.14.8, zlib 1.2.12, based on [`100f316`](https://github.com/qayshp/hum-local/commit/100f3169986476918f3486f41f136bbf52adb6a3).** Two in-memory builds reproduced the historical Linux archive's **149,778,474 bytes and exact SHA-256** above. The original file was unavailable. The pre-existing Linux hash gives an independent check of the Mac downloads and packaging. Both builds used the same Mac payloads, so they provide no evidence that a second backup survives.

**Where the original went.** The preserved FreeBuff session records a successful build and restore under the Linux workspace's ignored `dist/` on December 13. A later directory check in that session returned `no dist`. The session attributed this to a workspace restore. The output establishes absence at that check, with the cause unverified. We located the historical path in that record but found no original ZIP in the accessible Mac files, Git objects, project releases or Actions artifacts. The old hosted filesystem was unavailable for direct inspection.

**How we checked.** We verified the Mac ZIP and all 15 checksums, then matched all 12 original bundle files against both inventories. We independently implemented the packaging rules recorded at `fe94c51` in memory, using the archived metadata, Linux filenames, sorted order, fixed timestamps, Unix permissions and DEFLATE. We did not run the historical builder, contact the catalog or save the credential-bearing ZIP. Both builds passed ZIP integrity checks and all 14 internal checksums. The decisive comparison was with the **previously recorded whole-ZIP digest**. Comparing the repacked files with their own inputs tests the repack alone.

### Clean Linux-layout copy

We kept **`colgate-unity-assets-2026-12-13-clean.zip`** privately on the Mac with a separate `SHA256SUMS`. It is **149,736,138 bytes**, SHA-256 `31b588ba0e14db543b99b6fd4bfa84fbb75b1b9e1c1107c2fd118e5b5487b15d`. See [the three archive identities](../evidence/game-asset-evidence.json) under `bundle_preservation_copy` and `linux_bundle_verification`.

- We copied only the twelve verified bundles from the matching reconstruction, unchanged. We generated a new readme, manifest and checksum list. The manifest contains the loader, dates, source ZIP hashes and each file's relative path, platform, game, version, role, size and SHA-256. We excluded the original catalog responses, URLs, credentials and request headers.
- We stored the files without compression under `colgate-unity-assets-2026-12-13-clean/`. We verified the outer checksum, ran `unzip -tq`, restored to an empty private directory with `unzip` and checked all 14 inner checksums with `shasum`. We checked the 15 filenames and manifest fields, ran the [bundle check](#check-a-restored-or-repacked-bundle-set) in `linux` mode and compared each restored payload byte for byte with the Mac archive. All twelve matched, totaling 149,727,442 bytes. The source ZIP retained its original hash.

### Keep and restore private copies

**Recommended next copy.** Retain the originals. Keep a second verified copy on an encrypted removable drive and an independently stored encrypted copy off site. Keep the decryption key separate and test recovery. The ZIPs have no encryption of their own and sit on the same Mac as the originals. The restore check establishes readability, with no independent backup yet verified. For an authorized handoff ask the archive holder for the relevant ZIP and checksum through a private channel. Prioritize the smaller Unity archive because the file host could disappear and the installers lack those bytes.

**Other options considered.** The Linux proposal compared a tagged GitHub release, an Internet Archive mirror, a citable Zenodo record and a separate Git LFS repository for versioned binaries. None is required for private recovery. The project keeps third-party binaries out of Git and public releases. Public distribution would require a separate decision and evidence of permission ([licensing and hosting](licensing.md)). Retirement alone supplies neither.

To verify a received copy before extracting, compare the ZIP length and digest to the values above. Then unpack in a new private directory and check the internal manifest. The Mac restore used Python's `zipfile` and `shasum`. Run the example once per **Mac archive**, substituting its filename. For the clean derivative, use [the separate check below](#verify-the-clean-copy). If the original Linux ZIP resurfaces, keep it isolated and compare its outer digest before examining any metadata. On Linux use `sha256sum`. On Windows use `Get-FileHash -Algorithm SHA256` for the outer file. For a package-only check see the [portable directory fingerprint procedure](legacy-android-games.md#recheck-without-a-phone).

```sh
archive=Unity-3.0.3-bundles.zip
wc -c < "$archive"
shasum -a 256 "$archive"
# Continue only after matching the published length and digest.
mkdir "$archive.restored" &&
  python3 -m zipfile -e "$archive" "$archive.restored" &&
  (cd "$archive.restored" && shasum -a 256 -c SHA256SUMS)
```

A complete original package preserves the scene order, adjacent resources, metadata, libraries and signature. For space-limited study use one verified representative per data set. Retain all 19 for preservation because the surrounding app and onboarding can change even when Unity data is identical. A previously populated cache and its app records would help distinguish a verified download from an installation ready for offline play. Preserve them before launching an old app.

### Verify the clean copy

Run in a private directory holding the clean ZIP. This macOS example checks the [recorded digest](#clean-linux-layout-copy) before extracting into a new directory. The inner checksum list covers the twelve bundles and both metadata files.

```sh
archive=colgate-unity-assets-2026-12-13-clean.zip
expected=31b588ba0e14db543b99b6fd4bfa84fbb75b1b9e1c1107c2fd118e5b5487b15d
printf '%s  %s\n' "$expected" "$archive" | shasum -a 256 -c - &&
  unzip -tq "$archive" &&
  mkdir "$archive.restored" &&
  unzip -q "$archive" -d "$archive.restored" &&
  (cd "$archive.restored/${archive%.zip}" && shasum -a 256 -c SHA256SUMS)
```

For the next check, supply the **inner** directory containing `android/` and `ios/` and use `linux` as the layout argument.

### Check a restored or repacked bundle set

Internal checksums travel with the ZIP. Also compare the 12 original files against a trusted checkout of the [independent measurements](../evidence/game-asset-evidence.json). Run from the repository root with Python 3.11+. The second argument selects the archive layout regardless of the computer doing the check. Supply the directory directly containing both platform folders. This reads local files only and checks the contents of those two folders. Review any accompanying metadata separately.

| Layout argument | Example bundle path relative to the supplied folder |
| --- | --- |
| `mac` | `ANDROID/scenes_gopirate_2-5` or `IOS/projectassets_gopirate_2-5` |
| `linux` | `android/gopirate_scenes` or `ios/gopirate_projectassets` |

```sh
python3 - "/private/path/to/restored-bundles" mac <<'PY'
import hashlib, json, sys
from pathlib import Path

if len(sys.argv) != 3 or sys.argv[2] not in ("mac", "linux"):
    sys.exit("Supply a restored folder and either mac or linux")
root, layout = Path(sys.argv[1]), sys.argv[2]
data = json.loads(Path("evidence/game-asset-evidence.json").read_text(encoding="utf-8"))
expected = {}
folders = []
for platform, group in data["downloads"]["platforms"].items():
    folder = root / (platform if layout == "mac" else platform.lower())
    folders.append(folder)
    for item in group["bundles"]:
        name = item["url"].split("/")[-1] if layout == "mac" else f"{item['game']}_{item['role']}"
        expected[folder / name] = item
if any(p.is_symlink() or not p.is_dir() for p in folders):
    sys.exit("Expected two local platform directories")
actual = {p for folder in folders for p in folder.iterdir()}
if len(expected) != 12 or actual != set(expected):
    sys.exit("Missing or unexpected bundle names")
for path, item in expected.items():
    if path.is_symlink() or not path.is_file() or path.stat().st_size != item["bytes"]:
        sys.exit(f"Unexpected file or size for {path.name}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != item["sha256"]:
        sys.exit(f"Digest mismatch for {path.name}")
print("Verified all 12 bundles")
PY
```

On December 13, 2026 the original Mac-only check accepted the restored ZIP contents on macOS with Python 3.9.6 and 3.14. It rejected four changes to a disposable copy made one at a time, including a missing file, an extra file, a truncated file and a one-byte change that kept the size intact. The original archive remained untouched.

On December 25, 2026 the revised example above passed with synthetic files and matching test measurements for both layouts on macOS 27.3 with Python 3.14.8. For each layout we verified rejection of seven cases — the other layout, an unknown argument, an extra file, a truncation, a same-size edit, a missing file and a symbolic link.

In a separate offline check that day, we verified the original Mac ZIP hash and all 15 internal checksums, restored just the two platform directories to a temporary folder and ran the revised example in `mac` mode. All 12 files matched the independent measurements. The ZIP still matched afterward. The [clean copy restore](#clean-linux-layout-copy) subsequently exercised `linux` mode on all twelve real files.
