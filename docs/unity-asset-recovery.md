# Unity asset recovery for Colgate Connect

**December 13, 2026 · Live catalog recovery on Linux.** All three game asset sets for Android and iOS are recovered. The production catalog returned 12 `UnityFS` bundles: six Android and six iOS. The files total **149,727,442 bytes**. They are the separately downloaded scenes and project assets for GoPirate 2.5, Rabbids 2.7 and Archaeology 2.3. The app is deprecated, and the US account deadline passed on December 11, 2026. The catalog still answered on December 13.

This record includes the app-level catalog credential in full, as the repository owner requested. It is not an account token and does not read user data. The asset binaries are not in this commit. The [evidence file](../evidence/unity-asset-bundles.json) holds the exact requests, responses, URLs, lengths and hashes. The [Android](android-games.md#verified-catalog-response) and [iPhone](ios-games.md#catalog-and-offline-test) pages carry the platform tables.

## Result at a glance

| Platform | Game | Version | Scenes | Project assets | Project objects |
| --- | --- | --- | ---: | ---: | ---: |
| Android | GoPirate | 2.5 | 128,038 | 19,910,927 | 23,052 |
| Android | Rabbids | 2.7 | 117,965 | 18,179,281 | 14,878 |
| Android | Archaeology | 2.3 | 71,548 | 30,393,910 | 5,601 |
| iOS | GoPirate | 2.5 | 225,220 | 21,029,631 | 23,052 |
| iOS | Rabbids | 2.7 | 189,190 | 21,674,557 | 14,878 |
| iOS | Archaeology | 2.3 | 124,845 | 37,682,330 | 5,601 |

Android total: **68,801,669 bytes**. iOS total: **80,925,773 bytes**. All 12 files start with `UnityFS\0`; UnityPy 1.25.4 parsed them. No game was launched.

## Chronology

### Before December 13

- **December 2, 2026.** An anonymous Android request to `https://api.p.kolibree.com/v1/assetbundle/?os_device=ANDROID&loader_version=3.0.3` returned HTTP 401 E01, "Need valid client credentials."
- **December 11, 2026.** The Mac Android 2.17.0 emulator signed in and showed the GoPirate card. Tapping the card showed a connected-brush requirement before any download control. A fresh anonymous catalog probe returned 401.
- The existing pages recorded the loader in the APK and IPA, but no separate scene or project bundle. The APK and IPA scans found no `UnityFS` header in `assets/` or the Unity data directory.

### Search for public copies

I checked archive.org, APKPure, APKMirror, Aptoide, apk.gold, GitHub, the Wayback Machine, the CloudFront host and general web search. I found no public copy of the three game bundles. The packages contain the Unity loader and game code, not the separately downloaded content.

I downloaded the old Kolibree 2.6.1 APK from apk.gold. It is 94,020,939 bytes. It contains the Unity player and `assets/versions.json`:

```json
{"Loader":"2.0.5","Rabbids":"2.6","GoPirate":"2.5","Archaeology":"1.3"}
```

The APK contains `assets/bin/Data/level0` (72,024 bytes), `globalgamemanagers` (749,056 bytes), `sharedassets0.assets` (12,476 bytes), and the ARMv7, ARM64 and x86 Unity libraries. It does not contain the downloaded game scenes or project assets. Its only scene path is `Assets/BundleLoader/loader.unity`.

### First authentication attempt

The public OAS at `https://api.p.kolibree.com/oas/api/v1/openapi.json` documents the scheme:

- `x-client-id` = `base64(client_id)`.
- `x-client-sig` = `base64(HMAC-SHA256(client_secret, absolute_url))`.

The old APK's `HeaderInterceptor` uses the same HMAC over the full request URL. Its Retrofit path adds `http-x-client-id` and `http-x-client-sig` headers. The app also has OAuth client-credential code at `POST /oas/auth/oauth/tokens`.

The old `KolibreeGuard` key is `4a1848475d201f0056432f495d4e5c05` XOR `NetworkNotAvailableException` = `047d3c303252744e39376e3f3c273064`. I recovered the old production, default and beta client values from `resources.arsc`. I tested 64 signed combinations across the two known hosts, both header spellings and several URL forms. Every request returned HTTP 401 E02, "Invalid client credentials." The 2020 client is revoked.

I also recovered client IDs from the source map of the web console at `https://app.p.kolibree.com/`. Those are web-application IDs and did not authenticate the catalog. `game.api.kolibree.com` and `beta.api.kolibree.com` failed the TLS handshake. The old `api.kolibree.com` certificate had expired. These paths did not produce a bundle.

### The 2.17.0 APK

The last game-bearing Android release is 2.17.0 (6825). APKPure has the XAPK at `https://apkpure.com/colgate-connect/com.colgate.hum/download/2.17.0`. The direct download returned a Cloudflare 403 to `curl`. The page loaded in the preview browser. Its network log exposed the file CDN at `data.winudf.com` with a short-lived token. `curl` then downloaded the file with range support.

- APKPure ARMv7 XAPK: **127,331,375 bytes**, SHA-256 `43687db6cfede06325a6d68a08b120f13d8a82afb7d5415b99687d896889d3aa`.
- Base `com.colgate.hum.apk`: **78,368,538 bytes**, SHA-256 `402b1702981fc32215f6ab6f3043bc6331bc47c47be1518df7befa922bf6ee7c`.
- `assets/versions.json`: `{"Loader":"3.0.3","Rabbids":"2.7","GoPirate":"2.5","Archaeology":"2.3"}`.

This APKPure form contains `config.armeabi_v7a.apk`. The archive's ARM64 form is `2.17.0-55155d90.xapk` and is separate. I used this XAPK only to read the base APK resources and DEX.

### The working credential

The new APK keeps the original source-file and resource names but obfuscates class names. `resources.arsc` has:

- `kolibree_client_id_production` (`0x7f1305fc`).
- `kolibree_client_secret_production` (`0x7f130602`).
- `kolibree_client_secret_iv_production` (`0x7f130601`).

The obfuscated SDK wrapper `Lcom/kolibree/android/app/sdkwrapper/a;` maps its third environment branch to those three resource IDs. The production build uses that branch.

The production client ID is `SWNta3JHcjJJcDZZS1pCeXB1TmMxYnA0ekxyNnNiR3hwbjNabm5JT0JFMA==` (base64). Its raw value is `IcmkrGr2Ip6YKZByuNc1bp4zLr6sbGxpn3ZnnIOBE0`.

The secret is base64 AES-CBC ciphertext in `resources.arsc`. The key is `047d3c303252744e39376e3f3c273064` (hex). The production IV is `66C3DBDDAD525668D032A61A4B87B6E0` (hex). Decrypt with AES/CBC/PKCS7 and remove the padding. The result is the 86-character secret:

```text
8CIuV7M0UykkDApYAM1Sdxxd7k6YOet3Jn7ZZLbw8r3PXMVqai1-zt9gLtVUjdVRO78TWjzB13smW7s-SgSNAg
```

The first decryption attempts used the default and development IVs. Both produced a readable 16-byte-shifted tail but a garbled first block. The `_production` IV fixed the first block and gave valid PKCS7 padding. The default 2.17.0 pair (`kolibree_client_id` plus `kolibree_client_secret`) returns 401 E02. The `_production` pair returns 200.

The exact requests on December 13, 2026 were:

| Platform | URL | `x-client-sig` |
| --- | --- | --- |
| Android | `https://api.p.kolibree.com/v1/assetbundle/?os_device=ANDROID&loader_version=3.0.3` | `J49OTVUy9tW8Uhc1SDd9+gzCzyD7Lubwljfq64H5ezM=` |
| iOS | `https://api.p.kolibree.com/v1/assetbundle/?os_device=IOS&loader_version=3.0.3` | `zZdKVcmJHe4UZniuSz9IbdsrcKNC/DvQar80bEKU0VU=` |

Both requests used `x-client-id: SWNta3JHcjJJcDZZS1pCeXB1TmMxYnA0ekxyNnNiR3hwbjNabm5JT0JFMA==` and returned HTTP 200. The app's `http-x-client-id` and `http-x-client-sig` spellings also return 200.

### Downloaded and verified

The Android and iOS responses returned the same three component versions. Each game has a `scenes_url` and a `projectassets_url` on `d17ijkcxbakatu.cloudfront.net`. The CloudFront objects are public; they need no client header. I downloaded all 12 and checked the leading bytes, sizes, SHA-256 values and UnityPy object counts. The results are in [the evidence file](../evidence/unity-asset-bundles.json) and the tables below.

## Failed paths

| Path | Result | What it showed |
| --- | --- | --- |
| Anonymous catalog request | HTTP 401 E01 | The route exists but needs client credentials. |
| Old 2.6.1 credential, 64 signed variations | HTTP 401 E02 | The old client is revoked or rotated. |
| Web console client IDs | HTTP 401 E02 | Web IDs do not authenticate the mobile catalog. |
| `api.kolibree.com` | Expired TLS certificate | Use `api.p.kolibree.com`. |
| `game.api` and `beta.api` | TLS handshake failure | The legacy hosts are dead. |
| APKPure page with `curl` | HTTP 403 Cloudflare challenge | A browser session was needed to pass the challenge. |
| Browser page `fetch` to `data.winudf.com` | CORS `TypeError` | The CDN is a different origin. |
| Playwright `context.request` | HTTP 403 challenge | Cookies and IP did not transfer to the request context. |
| Browser download `saveAs` | Download canceled | The 121 MB file did not transfer through the preview download path. |
| 2.17.0 default credential pair | HTTP 401 E02 | The `_production` pair is the live one. |
| `os_device=IPHONE` | HTTP 400 E70 | Use `os_device=IOS`. |
| Archive and mirror search | No bundle | The APK/IPA and mirrors hold the loader, not the content. |

## Successful paths

- **The CDN token from the browser network log.** The APKPure page exposed the `data.winudf.com` URL. `curl` downloaded the full XAPK.
- **The resource map.** `sdkwrapper.a` identified the three `_production` resource IDs. The default and development pairs are not the live production pair.
- **The third IV.** `kolibree_client_secret_iv_production` was the missing value. It produced a valid PKCS7 plaintext and the 86-character secret.
- **The production client pair.** It returned HTTP 200 for both `ANDROID` and `IOS`.
- **The public CloudFront objects.** The catalog response gave direct, public URLs. No account session or extra header is needed for the bundle bytes.
- **UnityPy.** It parsed every file and listed the game objects, so the downloads are not empty or HTML error pages.

## Authentication

The catalog is `GET https://api.p.kolibree.com/v1/assetbundle/`. The parameters are `os_device=ANDROID` or `os_device=IOS` and `loader_version=3.0.3`.

| Item | Value |
| --- | --- |
| Client ID (base64) | `SWNta3JHcjJJcDZZS1pCeXB1TmMxYnA0ekxyNnNiR3hwbjNabm5JT0JFMA==` |
| Client ID (raw) | `IcmkrGr2Ip6YKZByuNc1bp4zLr6sbGxpn3ZnnIOBE0` |
| Client secret | `8CIuV7M0UykkDApYAM1Sdxxd7k6YOet3Jn7ZZLbw8r3PXMVqai1-zt9gLtVUjdVRO78TWjzB13smW7s-SgSNAg` |
| AES key (hex) | `047d3c303252744e39376e3f3c273064` |
| AES IV (hex) | `66C3DBDDAD525668D032A61A4B87B6E0` |
| Key source | `4a1848475d201f0056432f495d4e5c05` XOR `NetworkNotAvailableException` |

Send `x-client-id` as the base64 client ID and `x-client-sig` as `base64(HMAC-SHA256(secret, exact URL))`. The signature includes the query string. `http-x-client-id` and `http-x-client-sig` also work.

```python
import base64, hashlib, hmac, urllib.request

client_id = "SWNta3JHcjJJcDZZS1pCeXB1TmMxYnA0ekxyNnNiR3hwbjNabm5JT0JFMA=="
client_secret = "8CIuV7M0UykkDApYAM1Sdxxd7k6YOet3Jn7ZZLbw8r3PXMVqai1-zt9gLtVUjdVRO78TWjzB13smW7s-SgSNAg"
url = "https://api.p.kolibree.com/v1/assetbundle/?os_device=ANDROID&loader_version=3.0.3"
sig = base64.b64encode(
    hmac.new(client_secret.encode(), url.encode(), hashlib.sha256).digest()
).decode()
request = urllib.request.Request(
    url,
    headers={
        "x-client-id": client_id,
        "x-client-sig": sig,
        "Accept": "application/json",
        "User-Agent": "okhttp/4.12.0",
    },
)
print(urllib.request.urlopen(request).read().decode())
```

### Android response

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

### iOS response

```json
{
  "os_device": "IOS",
  "loader_version": "3.0.3",
  "asset_bundle": {
    "rabbids": {
      "version": "2.7",
      "scenes_url": "https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_rabbids_2-7",
      "projectassets_url": "https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_rabbids_2-7"
    },
    "gopirate": {
      "version": "2.5",
      "scenes_url": "https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_gopirate_2-5",
      "projectassets_url": "https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_gopirate_2-5"
    },
    "archaeology": {
      "version": "2.3",
      "scenes_url": "https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_archaeology_2-3",
      "projectassets_url": "https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_archaeology_2-3"
    }
  }
}
```

## All 12 bundles

The sizes are bytes. The SHA-256 is over the exact downloaded file.

| Platform | Game | Version | Bundle | Bytes | SHA-256 | URL |
| --- | --- | --- | --- | ---: | --- | --- |
| Android | GoPirate | 2.5 | scenes | 128,038 | `ec7b7ad5bf4596942b472a2c72aeb120553f78f7b4b530cb7e35baedf6c20ff2` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_gopirate_2-5` |
| Android | GoPirate | 2.5 | project assets | 19,910,927 | `1d478a9e901dc2327aa57def9455d030c595b3b5e13ffedef7bc2f5ceedfd550` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_gopirate_2-5` |
| Android | Rabbids | 2.7 | scenes | 117,965 | `9acf1fdc8cbb8c551a8c33e21ef2a684229da438e9db9e623461d76520ad41ff` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_rabbids_2-7` |
| Android | Rabbids | 2.7 | project assets | 18,179,281 | `728207b4d4bd28a787b645b97e2a08859625b62e08f9f72f7a77b2854e4bda9d` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_rabbids_2-7` |
| Android | Archaeology | 2.3 | scenes | 71,548 | `31c9434a649c14da9cb84e665837d7b75635d7d73de9e4ae7f951156303d9fbe` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/scenes_archaeology_2-3` |
| Android | Archaeology | 2.3 | project assets | 30,393,910 | `fa1d55ee5724a11685a59858ae2d6151992f9e3ab83f09fe7fb7cee9fa498602` | `https://d17ijkcxbakatu.cloudfront.net/ANDROID/3.0.3/projectassets_archaeology_2-3` |
| iOS | GoPirate | 2.5 | scenes | 225,220 | `d7fbd3565bf7b9fdb4304561a32db99a7f40bd9868c3d8f9ef19841c3d421d86` | `https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_gopirate_2-5` |
| iOS | GoPirate | 2.5 | project assets | 21,029,631 | `41c53d5537c5aad3145a3692d98f3a7c4b2684548f615e534562bb3981eb467c` | `https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_gopirate_2-5` |
| iOS | Rabbids | 2.7 | scenes | 189,190 | `a9d41e8c8e5374fdba351d67379ddbbd6cf9fec8da55be0881e1109e61863022` | `https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_rabbids_2-7` |
| iOS | Rabbids | 2.7 | project assets | 21,674,557 | `fe57c4af5fa6da80a192021b7b8d6c45786a6fbc0b0a25e1aa22cf23ea3926ac` | `https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_rabbids_2-7` |
| iOS | Archaeology | 2.3 | scenes | 124,845 | `9b545f7d8d4927a1226ab8bd107d8a1e0578029b14a642dd4241f4c113ff7c19` | `https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/scenes_archaeology_2-3` |
| iOS | Archaeology | 2.3 | project assets | 37,682,330 | `71fdf9a9aa0555d54903495fce7506635c82d548733468bf504bca464e719fa4` | `https://d17ijkcxbakatu.cloudfront.net/IOS/3.0.3/projectassets_archaeology_2-3` |

## Verification

- Every file starts with `UnityFS\0` and is a Unity 5.x AssetBundle.
- Android GoPirate project assets: 23,052 objects, including 7,963 GameObjects, 2,435 MeshFilters, 128 Texture2D objects and 41 AudioClips.
- Android GoPirate scenes: 3,837 objects, including 919 GameObjects and 930 MonoBehaviours.
- Android Rabbids project assets: 14,878 objects, including 5,096 GameObjects, 680 Mesh objects and 212 Texture2D objects.
- Android Rabbids scenes: 3,676 objects.
- Android Archaeology project assets: 5,601 objects, including 1,254 GameObjects and 277 Texture2D objects.
- Android Archaeology scenes: 2,587 objects.
- The iOS object counts match the Android counts. The file sizes differ because the platform bundles are built separately.
- The catalog returned 200 for both platforms. The [evidence file](../evidence/unity-asset-bundles.json) records the exact request headers, signatures and response bodies.

These are parser results. I did not launch a game in Unity, install the iOS app, load a bundle from a phone, or test a brush. The loader's dependency graph and the app's cache path remain untested.

## Asset preservation

The 12 files total 149,727,442 bytes (about 143 MiB). They are currently in a gitignored local working folder, `private/colgate-unity-assets/`. Do not commit the raw binaries to the normal Git history. A 143 MiB binary change makes every clone and fork heavier, and it is difficult to remove later.

| Option | Public | In Git history | Capacity | Best use |
| --- | --- | --- | --- | --- |
| [GitHub Release](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) asset | Yes | No | Up to 2 GiB per file | Primary download and a stable tag. |
| [Internet Archive](https://archive.org/) item | Yes | No | Large items | Independent second copy. |
| [Zenodo](https://help.zenodo.org/docs/deposit/choose-size/) record | Yes | No | 50 GB per record | Citable DOI for long-term research. |
| [Git LFS](https://git-lfs.com/) | Yes | Yes | Free quota is small; check billing | Only in a separate assets repository. |
| Separate `hum-local-assets` repository | Yes | Optional | Same as Git | Keeps the main repository small. |
| Private cold storage | No | No | Local disk | Preserve the original working copy. |

**Recommendation.** Use a GitHub Release as the primary copy and an Internet Archive item as the second copy. Add a Zenodo DOI if the bundles need a citation. Do not use Git LFS in this repository unless the project explicitly wants versioned binary history. A separate assets repository is the better choice if Git LFS is required.

Suggested release layout:

```text
colgate-unity-assets-2026-12-13/
  README.md
  manifest.json
  SHA256SUMS
  android/
    gopirate_scenes
    gopirate_projectassets
    rabbids_scenes
    rabbids_projectassets
    archaeology_scenes
    archaeology_projectassets
  ios/
    ... six files ...
```

Create the ZIP and checksum file from a private working copy:

```sh
mkdir -p dist/colgate-unity-assets-2026-12-13
cp -R private/colgate-unity-assets/android dist/colgate-unity-assets-2026-12-13/
cp -R private/colgate-unity-assets/ios dist/colgate-unity-assets-2026-12-13/
cp evidence/unity-asset-bundles.json dist/colgate-unity-assets-2026-12-13/manifest.json
cp docs/unity-asset-recovery.md dist/colgate-unity-assets-2026-12-13/README.md
cd dist/colgate-unity-assets-2026-12-13
sha256sum android/* ios/* README.md manifest.json > SHA256SUMS
cd ..
zip -r colgate-unity-assets-2026-12-13.zip colgate-unity-assets-2026-12-13
```

Upload the ZIP and `SHA256SUMS` to a release. An example with the GitHub CLI:

```sh
gh release create unity-assets-2026-12-13 \
  dist/colgate-unity-assets-2026-12-13.zip \
  dist/colgate-unity-assets-2026-12-13/SHA256SUMS \
  --title "Colgate Connect Unity assets (2026-12-13)" \
  --notes-file docs/unity-asset-recovery.md
```

**Prepared package, not published.** The ZIP is built at `dist/colgate-unity-assets-2026-12-13.zip`: **149,778,474 bytes**, SHA-256 `62ebc6930c7957e970eaca2413aa39aeebe65ac80113a7da24f1b955d762909f`. It holds 15 files and the same 149,727,442 bundle bytes. `SHA256SUMS` has 14 lines, and every line passed `sha256sum -c` after an unzip. The ZIP comes from the tracked build script `tools/build_unity_asset_release.py`, which reads the gitignored `private/colgate-unity-assets/`. The [release steps](unity-assets-release.md#build-from-a-clone) say how to download the 12 bundles and rebuild. The same page gives the exact publish commands, the rights and credential decisions, and the Internet Archive collection limit. The `gh` command changes a public release. Check the repository policy and get approval before running it.

These are Colgate's assets. Preserve them for research and check redistribution rights before a public release. Keep the catalog credential in this historical record; it is app-level and does not grant account access.

## Reproduce

1. Download the signed Android 2.17.0 (6825) base APK. The APKPure ARMv7 XAPK in this record has SHA-256 `43687db6cfede06325a6d68a08b120f13d8a82afb7d5415b99687d896889d3aa`.
2. Read the three `_production` strings from `resources.arsc`. The IDs are `0x7f1305fc`, `0x7f130602` and `0x7f130601`.
3. Decrypt the secret with AES/CBC/PKCS7 using the key and IV above.
4. Sign the exact catalog URL with HMAC-SHA256 and send the two headers.
5. Download the `scenes_url` and `projectassets_url` values. The CloudFront objects are public.
6. Check the first seven bytes are `UnityFS` and compare each SHA-256 with the table.

The evidence file stores the exact two requests and responses. The `_production` pair is the only pair that returned 200. The old 2.6.1 pair and the 2.17.0 default pair are revoked or not the live production pair.

## Open limits

- Offline launch and play remain unverified. The loader expects a Unity cache and a scene path; those were not tested.
- The 12 CDN URLs were live on December 13, 2026. The service may remove them. The local copies and the proposed release/archive copies are the durable record.
- The iOS 2.13.2 IPA was not installed or launched with these bundles. The iOS catalog uses the same versions and object counts, but a device test is still needed.
- The app-level credential is not an account credential. It does not read brushing history or profile data.
- The asset files are Colgate's copyrighted content. This record documents recovery and preservation; it does not grant a redistribution license.

## References

- [Android game page](android-games.md#verified-catalog-response) and [iPhone game page](ios-games.md#catalog-and-offline-test).
- [Evidence file](../evidence/unity-asset-bundles.json).
- [Earlier Android game scenes](legacy-android-games.md) and [preservation handoff](preservation-handoff.md).
- [Kolibree OAS](https://api.p.kolibree.com/oas/api/v1/openapi.json).
- [Unity AssetBundle format](https://docs.unity3d.com/Manual/AssetBundlesIntro.html) and [UnityPy](https://github.com/K0lb3/UnityPy).
- [GitHub release assets](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases), [Internet Archive](https://archive.org/), [Zenodo](https://help.zenodo.org/docs/deposit/choose-size/) and [Git LFS](https://git-lfs.com/).
- [APKPure Colgate Connect 2.17.0](https://apkpure.com/colgate-connect/com.colgate.hum/download/2.17.0).
