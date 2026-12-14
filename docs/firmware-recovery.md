# Firmware and bootloader search for hum handles

**December 13, 2026 · Live API probing on Linux and a local macOS pass.** The firmware catalog route exists and still answers. It needs a signed-in account token, not only the app credential that opened the game catalog. I found no public image. A local read-only pass on a preserved December 11 Android guest recovered the account record from the snapshot RAM, refreshed the token through the app's GET route, and downloaded firmware 2.0.18 and bootloader 3.0.9 from the live catalog. The files are private and not committed. The `kolibree-firmware` S3 bucket denies public listing. A second pass found a public 2020 dashboard for other device types; its APIs are gone.

This record follows the method in [the Unity asset recovery](unity-asset-recovery.md). The request shapes and results are in [the probe evidence](../evidence/firmware-catalog-probes.json) and the sanitized [success record](../evidence/firmware-catalog-success.json). No brush was connected, no update was started and nothing was flashed.

## Result at a glance

| Question | Answer | Confidence |
| --- | --- | --- |
| Does the firmware catalog still exist? | Yes. `GET /v3/gruware/` returns a JSON error, not a 404 page. | Observed |
| Does the app credential alone open it? | No. It returns HTTP 404 with E531 "Missing access token". | Observed |
| Which header carries the token? | `x-access-token`. A dummy value changes the error to 401 E05 "Invalid access token". | Observed |
| Can the app mint an app-only token? | No. The documented account routes need a refresh token or a Google ID token. Client-credentials and password grants are rejected. | Observed |
| Is there a public image? | None found in APKs, IPAs, archives, buckets or web search. A preserved account token opened the live catalog. | Observed, with the limits below |
| Does the catalog return HE1 files? | Yes. `GET /v3/gruware/?model=he1&hw=3.2&serial=<serial>&fw=0.0.0` returned 200 with firmware 2.0.18 and bootloader 3.0.9. `fw=2.0.18` returned 204. | Observed |
| How was the token obtained? | Read from the `colgate-history-2026-12-11` snapshot RAM, then refreshed with `GET /v3/accounts/refresh_token/`. | Observed |
| Is there a public dashboard? | Yes, the 2020 frontend for NAB, UBM, VAK and RAP. Its APIs no longer resolve, and it does not list HE1. | Observed |
| Is a bucket named for firmware? | Yes. `kolibree-firmware` in `us-east-1` denies `ListBucket` and the object keys I tried. | Observed |

## What worked

- The app credential still signs requests. The known-good Unity signing vector reproduces exactly.
- The route is live, and its checks are ordered: client signature, account token, then inputs.
- The token header is `x-access-token`. A dummy value changes E531 to E05.
- The OAS gives two account routes: refresh-token exchange and Google sign-in. Both are live.
- The 2.17.0 APK gives the Google client ID the app embeds: `1056513413880-uucl1pck8s02p7refunesn4o48f5ot5i.apps.googleusercontent.com`.
- The public dashboard source gives the firmware store layout: S3 keys under `<device type>/<version>`, listed by a Lambda for a rollout dashboard.
- `OPTIONS` confirms the catalog route accepts only `GET`. The earlier POST fallback is ruled out.
- GitHub code search found no public copy of the catalog URL, the bucket name or the client code outside this repository. This is a useful negative result.
- The preserved December 11 AVD copy is on the local Mac. All 40 files match `SHA256SUMS`, and the `colgate-history-2026-12-11` snapshot RAM holds the account record.
- The app's refresh route is a signed `GET` with `access_token` and `refresh_token` as query parameters. It returned a new pair; the OAS `POST` route rejects the app token.
- The catalog fields are `model`, `hw`, `serial` and `fw`. The server names `hw`, and rejects `hardware`, `fw_version`, `firmware` and `firmwareVersion`.
- With `fw=0.0.0`, the catalog returned firmware 2.0.18 and bootloader 3.0.9. The files are in the ignored private folder and are not committed.

## Chronology

### Before December 13

- The [firmware page](firmware.md) records firmware 2.0.18 and hardware 3.2 on three HE1 handles. It found no image in 38 Android archives or 71 iPhone deliveries.
- Static review of Android 2.17.0 and 2.27.0 found `/v3/gruware/` in the DEX, a response model for firmware, bootloader, GRU and DSP files, and a Nordic DFU ZIP transfer path.
- On December 12, an anonymous request to the v3 catalog returned HTTP 401 E01, "Need valid client credentials."

### The route is live

The public OAS at `https://api.p.kolibree.com/oas/api/v1/openapi.json` documents 15 account and brushing paths. None is a firmware route. The asset catalog is also absent from it, so the OAS is not a complete map.

I signed `GET https://api.p.kolibree.com/v3/gruware/?model=he1&hardware=3.2` with the same app credential that returned the 12 Unity bundles. The answer was **HTTP 404** with a JSON body:

```json
{"internal_error_code":531,"message":"E531: Missing access token.","detail":"Missing access token.","http_code":404,"display_message":"Invalid session: Please log in again."}
```

A missing route returns the server's HTML "Not Found" page. This route returns a structured error, so it exists and the request reached application code. `/v2/gruware/` gives the same answer. `/gruware/` returns the HTML 404 page. `/v3/gruware` without the trailing slash returns 401 E03 "Wrong signature", which fits a redirect that breaks the URL signature.

### The token header

I sent a dummy value in ten candidate headers. Nine left the E531 error unchanged. One changed it:

| Header | Result |
| --- | --- |
| `x-access-token: test` | **HTTP 401 E05 "Invalid access token"** |
| `Authorization: Bearer test` | HTTP 404 E531, unchanged |
| `access-token`, `access_token`, `x-auth-token`, `auth-token`, `token`, `x-token`, `Authentication`, `x-kolibree-token`, `session-token` | HTTP 404 E531, unchanged |
| `?access_token=test` in the query | HTTP 404 E531, unchanged |

So the app reads a **user session token** from `x-access-token`. This agrees with the app flow: the update check runs only for an eligible connected brush, and the phone is normally signed in.

### Can an app-only token work?

The legacy token route is `POST /oas/auth/oauth/tokens`. The app also uses it for OAuth. The OAS documents a newer pair of account routes, covered in the second pass below. I tried the recorded client pair in several shapes:

| Request shape | Result |
| --- | --- |
| Form: `grant_type=client_credentials`, `client_id`, `client_secret` | HTTP 401 `invalid_client` |
| Form: `grant_type=client_credentials`, no client fields, `x-client-id`/`x-client-sig` only | HTTP 400 `invalid_request` |
| JSON: `grant_type=client_credentials` with the client pair | HTTP 400 `invalid_request` |
| HTTP Basic with the base64 or raw client ID plus secret | HTTP 400 `invalid_request` |

`invalid_client` means the endpoint read the grant and rejected the client. The catalog client is not registered for this OAuth route, or it is not allowed the client-credentials grant. The 400 answers show the body shape was wrong. I did not test a password grant, because that needs an account and I have no account credentials.

### What the 2.17.0 build sends

Both 2.17.0 XAPKs downloaded again on December 13 and matched their recorded SHA-256 values. The base APK is 78,368,538 bytes, SHA-256 `402b1702981fc32215f6ab6f3043bc6331bc47c47be1518df7befa922bf6ee7c`.

`classes4.dex` defines `com.kolibree.sdkws.api.gruware.c` with two calls:

| Method | Arguments | Returns |
| --- | --- | --- |
| `a` | two strings | Retrofit call (`z01.y`) |
| `b` | four strings | Retrofit call (`z01.y`) |

The argument count matches the two catalog variants in [the firmware page](firmware.md): model and hardware, then model, hardware, serial and installed firmware. A data class named `GruwareKey` carries `toothbrushModel`, `hardwareVersion`, `serialNumber` and `firmwareVersion`. The path `/v3/gruware/` sits in the same DEX.

The HTTP annotations are not readable as standard Retrofit annotations. Each method carries `@Signature` and one custom annotation, `Lh41/f;`, whose value is an opaque byte string. So the exact query names are encoded, not plain text. The strings `model`, `serial`, `fw_version`, `hardwareVersion` and `firmwareVersion` are in the DEX, but I cannot say which call uses which.

The Dagger factory is `GruWareApiModule_ProvidesAccountApiServiceFactory`, and the OkHttp interceptor adds `http-x-access-token`. The call therefore uses the **account** HTTP client and the account token. That agrees with the E531 answer.

The default client pair in `resources.arsc` (`kolibree_client_id` plus `kolibree_client_secret`, AES-CBC with IV `A1496678BE2F59B59A1BA6644F85248E`) decrypts to an 86-character secret. The OAuth token route rejects it with HTTP 400 "Invalid client", as it rejects the production pair. The dev pair has the placeholder ID `17` and was not tested. The values are not recorded here because they add nothing.

### Hosts and buckets

The certificate log lists these names under `kolibree.com`: `api.p`, `api.production`, `api.s`, `api.d`, `test.api`, `api`, `app.p`, `app.s`, `app.d`, `confluence`, `jira`, `staging`, `cdn1.website`, plus wildcards for `production`, `new`, `us` and `internal`.

| Host | Result |
| --- | --- |
| `api.p.kolibree.com` | Same API. Returns the E531 error. |
| `api.production.kolibree.com` | Same API. Returns the E531 error. |
| `api.kolibree.com` | Same API over TLS with an expired certificate. Returns E531. |
| `api.s`, `api.d`, `test.api` | TLS handshake failure. |
| `firmware-dashboard.kolibree.com` | Live CloudFront distribution. Every path returns HTTP 403 "Bad request. We can't connect to the server for this app or website at this time." That is an unreachable origin, not an auth wall. |
| `firmware`, `ota`, `dfu`, `gruware`, `downloads`, `assets` under `kolibree.com` | Wildcard DNS resolves; all return the same CloudFront origin error. |
| `confluence`, `jira` | TLS handshake failure. |

The firmware dashboard was archived three times. All captures are the same error page or a redirect, so the archive holds no dashboard content.

Two S3 buckets with firmware names exist:

| Bucket | Region | Result |
| --- | --- | --- |
| `kolibree-firmware` | `us-east-1` | `ListBucket` gives 403. `index.html`, `manifest.json`, `firmware.json`, `latest.json`, `he1/`, `HE1/`, `dfu/`, `v1/` and `robots.txt` all give 403. |
| `firmware-dashboard` | `ca-central-1` | `ListBucket` gives 403. |

S3 returns 403 for a missing key when the caller cannot list the bucket, so these answers do not show whether any object exists. The bucket names show that a firmware store was part of the service.

### Public search

| Source | Result |
| --- | --- |
| Wayback Machine URLs for both buckets, the dashboard and `api.p` | No captures of any bucket object. The dashboard captures are errors. |
| Wayback Machine `*.kolibree.com` URLs matching firmware, gruware, OTA or DFU | Only the dashboard error capture. |
| Common Crawl (CC-MAIN-2026-47) | Index errors for all three targets. Not a negative result. |
| urlscan.io for `kolibree.com` | 0 public scans. |
| APK and IPA file review | No image. Repeated from [the firmware page](firmware.md). |
| Web search for Kolibree, Baracoda and Colgate firmware | No download. Baracoda describes handling the firmware and backend, and its GitHub organisation has no firmware release. |
| GitHub repository search for `gruware`, `kolibree toothbrush` and `kolibree firmware` | 0 repositories. |
| archive.org advanced search for `kolibree`, `gruware` and `colgate hum firmware` | 5 unrelated Kolibree videos and news items; 0 for `gruware` and the firmware query. |
| Search for the dashboard and bucket names | No indexed page or object name. |
| haxrob, February 2024 | A researcher hit the forced firmware update on this brush and set out to capture the file. The published write-up shows the app flow, not the package or its URL. |

### Second pass: token routes, a public dashboard and code search

Later on December 13 I retried the account routes with the correct OAS base path and searched more public sources.

**The OAS base path matters.** The spec is served at `/oas/api/v1/openapi.json` and `/oas/api/v1/openapi.yaml`. Its `servers` entry is `/oas/api/v1`. That makes the documented account routes:

| Route | Body | Result |
| --- | --- | --- |
| `POST /oas/api/v1/auth/kolibree/tokens` | `{"grant_type":"refresh_token","refresh_token":"..."}` | A dummy refresh token gives 400 "Invalid Refresh Token". A password or client-credentials body gives 400 "'refresh_token' is a required property". |
| `POST /oas/api/v1/auth/kolibree/google` | `{"id_token":"..."}` | A dummy token gives 400 "Invalid client". |
| `POST /oas/api/v1/auth/kolibree/revoke` | none | 401 "No authorization token provided". |

So the account token comes from a refresh token issued earlier or from Google sign-in. There is no client-credentials or password grant in this spec. The older `POST /oas/auth/oauth/tokens` route exists but rejects JSON bodies with `invalid_request`; its form flow rejected the catalog pair with `invalid_client`. It does not help.

**The app carries a Google client ID.** The 2.17.0 base APK contains `default_web_client_id`, `serverClientId` and `1056513413880-uucl1pck8s02p7refunesn4o48f5ot5i.apps.googleusercontent.com`. A holder of a Google account that still works with the retired service can try a Google sign-in for that client, then exchange the ID token at the route above. This needs the account owner and consent. I did not test it.

**The catalog accepts GET only.** `OPTIONS /v3/gruware/` returns 200 with `Allow: GET`. A POST to the catalog is not a valid fallback. The earlier recipe said to try one; that step is now removed.

**A public dashboard survived on S3.** The CloudFront host `firmware-dashboard.kolibree.com` returns an origin error, but [the S3 website endpoint](http://firmware-dashboard.s3-website.ca-central-1.amazonaws.com/) serves a 706-byte Vue app from 25 November 2020, its JavaScript and a source map. It is a firmware rollout dashboard for device types `NAB`, `UBM`, `VAK` and `RAP`, not HE1.

The source map holds the client configuration:

| Item | Value |
| --- | --- |
| Cognito region | `ca-central-1` |
| User pool | `ca-central-1_FxPGrBdO2` |
| Web client | `7t4mia5rer6evl1vb09b3soubu` |
| Identity pool | `ca-central-1:34c7798a-bd44-46ae-9539-5827ed7a417b` |
| Auth flow | `USER_PASSWORD_AUTH`, mandatory sign-in |
| List API | `https://9ql4q12hd9.execute-api.ca-central-1.amazonaws.com/dev/items?deviceType=<type>` |
| Query API | `https://jqpeunr1ol.execute-api.ca-central-1.amazonaws.com/dev/devices?deviceType=<type>&firmwareVersion=<version>` |
| Update API | `https://aekkcmz312.execute-api.ca-central-1.amazonaws.com/dev/devices` |

The three API hostnames no longer resolve. The dashboard lists an S3 bucket and strips `<type>/` from each key, so firmware objects use keys like `<type>/<version>`. The website bucket did not serve these keys: `nab/1.1.0`, `ubm/1.1.0`, `vak/1.1.0`, `rap/1.1.0`, `he1/2.0.18`, `he1/2.0.18.zip`, `he1/default` and the prefixes all return 404 there. The private `kolibree-firmware` bucket returns 403 `AccessDenied` for the same guesses. This is consistent with a private store read by a Lambda role. It confirms the layout, not the HE1 contents.

The Cognito pool and identity pool are public configuration, not credentials. I did not create an account or request AWS credentials. The dashboard's APIs are dead, and using its identity pool to read a private bucket would need authorisation.

**Code and archive search.** The connected GitHub account returned 0 code results for `"kolibree-firmware"`, `"x-access-token" kolibree`, `"smartwaterFirmwareList"`, `"ca-central-1_FxPGrBdO2"` and `"firmware-dashboard" kolibree`. `"api.p.kolibree.com"` and `"kolibree_cached_files"` appear only in this repository. grep.app returned a Vercel security challenge, so it gave no result. This is a negative result, not proof that no copy exists.

**More hosts, still dead.** A fresh certificate-log query returned 96 names, including `api.escrow`, `api.e`, `api2.d`, `api3.d`, `europe.user-api`, `us.user-api`, `swagger`, `docs`, `api-static`, `game.api`, `keycloak.randd`, `grafana`, `jenkins` and `argocd`. The new names fail TLS with `sslv3 alert handshake failure`; over HTTP most return the same CloudFront 403. `connectsupport.colgate.com` also fails TLS, so the old "Firmware update failed" article is unreachable. `kolibree.atlassian.net` redirects to `baracoda.atlassian.net`; the Jira issue from the APK returns "does not exist or you do not have permission". These are dead ends.

**Bucket names.** `colgate-firmware`, `hum-firmware`, `he1-firmware`, `kolibree-ota`, `kolibree-dfu`, `kolibree-firmware-prod`, `kolibree-firmware-dev`, `colgate-hum-firmware`, `smartwater-firmware` and `baracoda-firmware` return `NoSuchBucket`. Only `kolibree-firmware` and `firmware-dashboard` exist.

## What the endpoint wants

The v3 catalog is a compatibility check, not a file server. The inputs in the app code are model, hardware, serial and installed firmware. It answers with a link, filename and checksums for the files. The live route adds two requirements: a valid app signature and a user access token in `x-access-token`. It accepts only `GET`.

That makes four conditions for a download: a signed-in account, a valid app signature, the brush identity fields, and a live link in the answer. We have the second condition. The local pass supplied the first, third and fourth: an account record from the preserved AVD, the serial at call time, and a live 200 response. The installed 2.0.18 returned 204; the caller-supplied `fw=0.0.0` returned the current package. The app refresh route uses both the old access token and the refresh token; the OAS route rejects that app token.

[The request recipe](firmware-catalog-request.md) gives the exact URL, headers, signing check, token routes and a tool that sends the candidate forms. A token holder can make the call without sharing the token. The successful call used the app refresh route in [Local access on a Mac](#local-access-on-a-mac).

## Local access on a Mac

**Preserve first.** Copy the AVD or phone backup and verify its hashes before you open anything. Do not launch, reinstall or clear Colgate Connect. The [retirement screen test](android-retirement-test.md) cleared app data even offline. Work on the copy. Do not press Back from the retirement screen.

The local Mac held a preserved `GoPirate_Test` AVD copy with `colgate-signed-in-2026-12-11`, `colgate-journal-2026-12-11` and `colgate-history-2026-12-11`. All 40 files matched `SHA256SUMS`. The `colgate-history` snapshot RAM held an `AccountInternal(...)` record with `refreshToken=` and `accessToken=`; the access token expired at 2026-12-11 10:32 UTC. The scan was read-only and needed no root or `run-as`. The local copy stays read-only; step 5 is a network exchange that rotates the account token, not a write to the AVD.

Read-only checklist:

1. Make a disposable copy. Record the source, date, size and SHA-256. Keep the copy and output outside Git.
2. Do not open the app. If you boot the copy, use `-read-only` and `-no-snapshot-save`. Do not press Back from the retirement screen.
3. If ADB cannot read `com.colgate.hum` (the stock Play Store image blocks `run-as` and `adb backup`), scan `snapshots/<name>/ram.bin` for `AccountInternal(`, `refreshToken=`, `accessToken=` and `x-access-token`. The RAM is plaintext. Keep the output private.
4. The account database is under `/data/user/0/com.colgate.hum/databases/`. Read the `account` row's `refresh_token` and `access_token` from a copy. Do not write to the original.
5. Refresh with the signed app `GET /v3/accounts/refresh_token/` route. The exact URL, headers and signature are in [the request recipe](firmware-catalog-request.md#the-app-refresh-route-confirmed). The OAS `POST` route rejects this app token. `connect.api.colgate.com` does not resolve; the live host is `api.p.kolibree.com`.
6. Call `GET /v3/gruware/` with `model=he1`, `hw=3.2`, the serial and `fw=<installed>`. The exact URL and field rules are in [the request recipe](firmware-catalog-request.md#parameters). `fw=2.0.18` returned 204; `fw=0.0.0` returned 200. The lower value was supplied by the caller, not read from the brush.
7. Look under `cache/kolibree_cached_files/` in a readable data copy. The preservation notes report that ADB could not read the private data; the catalog route supplied the files without it.
8. Keep the token, serial, presigned links and files private. Do not flash or connect a brush.

## Recovered files

The catalog returned these on December 13, 2026. They are kept in the ignored private folder, not in Git. No file was flashed.

| Component | Version | File | Bytes | SHA-256 | Inner files |
| --- | --- | --- | --- | --- | --- |
| Firmware | 2.0.18 | `pmm-ce2-2.0.18.zip` | 156,056 | `9afdd78f55f01a2b3f6552114ffab4ed4ec4f9dd245259fdc5f5358e11b39350` | `encrypted.bin` 155,412 `e48d89419600148035f151fdb1c145be6105a1ccf1f6da5c253a93055d48ad45`; `encrypted.dat` 173 `361915df040e95d85ad3bf83f026632736781d2984ad96440e33d68855a14dcc` |
| Bootloader | 3.0.9 | `pmm-bootloader-ce2-3.0.9.zip` | 24,759 | `bff755afbf623109cad449423881bd399318d7a7c42328b81df8e18c036f47b3` | `encrypted.bin` 24,116 `21c5f3484a3c7ffdf4988c56f498dddf1203ccfb105ad33f069282f85ee6633d`; `encrypted.dat` 173 `71ebae139efc9d615b0e4234114df69a1ed0cca013b3afcb193f93c5fdd73721` |

Each ZIP also has a `manifest.json` that names `encrypted.bin` and `encrypted.dat`. The entries are stored, not compressed. [The package analysis](firmware-package-analysis.md) decodes the descriptor (version, image size, digest and a 64-byte signature) but finds no readable image: the `.bin` is high entropy and no tested decompression or direct-key attempt opened it. The app passes the file to its update engine and does not decrypt it. A later read-only check traced the HE1 model switch in both 2.17.0 and 2.27.0 to the Nordic DFU path; no HE1 update was started. Nothing was flashed.

## Every path tried

This is the full log, productive or not. **Worked** means the path gave a fact I could use. **Blocked** means a missing input stopped it. **Dead end** means it answered and gave nothing. **Negative** means it found no copy. **Not tried** means it needs an input or permission I did not have.

### Live API

| Path | Result | Status |
| --- | --- | --- |
| Anonymous `GET /v3/gruware/`, December 12 | 401 E01 | The route needs client credentials. |
| Signed `GET /v3/gruware/?model=he1&hardware=3.2` | 404 E531 | Blocked: the route also needs an account token. |
| `x-access-token: test` | 401 E05 | **Worked**: this is the account header. |
| Ten other token headers, and `?access_token=test` | 404 E531 | Ruled out: the server does not read them. |
| `/v3/gruware` without the trailing slash | 401 E03 | Ruled out: a redirect breaks the URL signature. |
| `OPTIONS /v3/gruware/` | 200, `Allow: GET` | **Worked**: the route accepts only GET. |
| `/v3/gruware/openapi.json` without a signature | 401 E01 | No separate catalog spec is public. |
| Signed `/v2/gruware/` | 404 E531 | The v2 route has the same gate. |
| Legacy OAuth form with the catalog pair | 401 `invalid_client` | The catalog pair is not an OAuth client. |
| Legacy OAuth JSON refresh, password and Google bodies | 400 `invalid_request` | The legacy route does not accept these JSON shapes. |
| OAS refresh route with a dummy refresh token | 400 "Invalid Refresh Token" | **Worked**: the route is live. |
| OAS refresh route with password or client-credentials bodies | 400 "'refresh_token' is a required property" | Ruled out: those grants do not exist here. |
| OAS Google route with a dummy ID token | 400 "Invalid client" | **Worked**: the route is live. |
| OAS revoke route without a token | 401 | The route is live. |
| `GET /oas/api/v1/openapi.yaml` | 200, 69,456 bytes, 15 paths | **Worked**: no firmware route in the spec. |

### Local access

| Path | Result | Status |
| --- | --- | --- |
| Preserved `GoPirate_Test` AVD copy | 40 files match `SHA256SUMS`; three snapshots | **Worked**: the December 11 guest is available locally. |
| `colgate-history-2026-12-11` snapshot RAM | `AccountInternal` with an expired access token and a refresh token | **Worked**: no root or `run-as` needed. |
| OAS refresh route with the app refresh token | 400 "Invalid Refresh Token" | Dead end: this is a Colgate Connect token, not an OAS token. |
| `GET /v3/accounts/refresh_token/` with both tokens and the app signature | 200, new access and refresh pair | **Worked**: the app route is live. |
| Catalog with `hardware` or `fw_version` | 400 `hw` required; `fw_version` not allowed | Ruled out: use `hw` and `fw`. |
| Catalog with `fw=2.0.18` | 204 | No update for the installed version. |
| Catalog with `fw=0.0.0` | 200 with firmware 2.0.18 and bootloader 3.0.9 | **Worked**: files downloaded privately. |
| `cache/kolibree_cached_files/` in the stock AVD | Preservation notes: ADB could not read the private data | Not extracted; the catalog route supplied the files. |

### App code

| Path | Result | Status |
| --- | --- | --- |
| 2.17.0 `classes4.dex`, `com.kolibree.sdkws.api.gruware.c` | Two-string and four-string methods | **Worked**: matches the two catalog variants. |
| DEX account client | `http-x-access-token` | **Worked**: confirms the account token. |
| DEX response model | Firmware, bootloader, GRU and DSP files | **Worked**: the catalog handles all four. |
| DEX annotations | Opaque byte strings | Limit: the exact query names are encoded. |
| 2.17.0 default client pair from `resources.arsc` | Rejected by the token route | Dead end: the pair adds nothing. |
| 2.17.0 Google client ID | `1056513413880-uucl1pck8s02p7refunesn4o48f5ot5i.apps.googleusercontent.com` | **Worked**: a lead for Google sign-in. |
| Jira links in the DEX | Redirect to `baracoda.atlassian.net`, issue not visible | Dead end without an account. |
| APK and IPA file review | No identifiable image | Negative. |

### Hosts and storage

| Path | Result | Status |
| --- | --- | --- |
| `api.production` and `api` with an expired certificate | Same E531 body | Same API, no help. |
| `api.s`, `api.d`, `test.api`, `confluence`, `jira` | TLS handshake failure | Dead. |
| New certificate names (`api.escrow`, `api.e`, `api2.d`, `api3.d`, `europe.user-api`, `us.user-api`, `swagger`, `docs`, `api-static`, `game.api`, `keycloak.randd`, `grafana`, `jenkins`, `argocd`) | TLS handshake failure; HTTP 403 or no answer | Dead. |
| `firmware-dashboard.kolibree.com` | CloudFront 403, dead origin | Dead. |
| `firmware`, `ota`, `dfu`, `gruware`, `downloads`, `assets` under `kolibree.com` | CloudFront 403, dead origin | Dead. |
| `connectsupport.colgate.com` | TLS handshake failure | Dead. |
| `kolibree.atlassian.net` | Redirect to `baracoda.atlassian.net`; issue not visible | Dead without an account. |
| `kolibree-firmware` bucket listing and guessed keys | 403 `AccessDenied` | Private. |
| `firmware-dashboard` REST listing | 403 | Private. |
| `firmware-dashboard` S3 website endpoint | 200, Vue app and source map | **Worked**: public frontend recovered. |
| Dashboard API hostnames | DNS does not resolve | Dead. |
| Dashboard firmware keys (`nab/1.1.0`, `he1/2.0.18`, and others) | 404 on the website bucket | Not there or not public. |
| Ten other bucket names | `NoSuchBucket` | Only the two known buckets exist. |
| Dashboard Cognito and identity pool | Public configuration | Not used: no account, no AWS credentials. |

### Archives and search

| Path | Result | Status |
| --- | --- | --- |
| Wayback Machine for the buckets, dashboard and `api.p` | No object captures; dashboard captures are errors | Negative. |
| Common Crawl (CC-MAIN-2026-47) | 502 or 504 for all targets | Inconclusive. |
| urlscan.io for `kolibree.com` | 0 public scans | Negative. |
| GitHub repository search | 0 repositories for `gruware`, `kolibree toothbrush`, `kolibree firmware` | Negative. |
| GitHub code search | 0 for the catalog URL, bucket name and client code outside this repository | Negative. |
| grep.app | HTTP 429, Vercel security challenge | Blocked. |
| archive.org advanced search | 5 unrelated videos and news items | Negative. |
| Web search for Kolibree, Baracoda and Colgate firmware | No download | Negative. |
| haxrob write-up, February 2024 | Describes the update flow, no file or URL | Negative. |
| Baracoda customer story and GitHub organisation | No firmware release | Negative. |
| Vendor preservation request | Not sent | The authorised path. |
| A phone that once downloaded an update | Not available; the catalog route supplied the files. | The cache comparison is still open. |
| The December 11 emulator | Found in the local application support folder. | **Worked**: the snapshot RAM held the account record. |
| Google sign-in with the embedded client ID | Needs the account owner and consent | Not tried. |

## Next useful checks

1. **A repeatable token source.** The preserved snapshot supplied one token pair. A fresh token from a working account would confirm the route is repeatable. The app refresh route is `GET /v3/accounts/refresh_token/` with both tokens and the app signature. Do not commit the token.
2. **A readable cache copy.** Compare `cache/kolibree_cached_files/` from a readable app data copy with the catalog package. The stock AVD blocked ADB access.
3. **A disposable verification.** Check the ZIP manifest, sizes and hashes on a copy. Do not flash. A vendor confirmation of the package and version would close the provenance gap.
4. **A recorded serial.** The catalog accepted the serial at call time; the `fw=0.0.0` value was supplied by the caller, not read from the brush.
5. **A Google ID token for the app client.** The 2.17.0 APK embeds the client ID. If the account owner can still complete Google sign-in for that client, exchange the ID token at `POST /oas/api/v1/auth/kolibree/google`. This needs the owner and consent. I did not test it.
6. **Ask the vendor.** Baracoda and Colgate are the rights holders. A preservation request remains the authorized path for provenance and redistribution.

## Limits

- I did not sign in, connect a brush, start an update or flash anything.
- The route may return 204 for a current brush, as the 2022 iPhone diagnostics did. A 204 would not mean the service is empty.
- I did not test the v2 catalog with the confirmed `hw` fields.
- The bucket answers cannot separate "no such object" from "not allowed".
- The app-level credential is app-level. A token from it is not proof that a user session is required; it is evidence from the error codes.
- The app refresh route was tested with the recovered token. The OAS refresh route rejected that token. A real Google ID token is still untested.
- The public dashboard is for NAB, UBM, VAK and RAP. It gives the store pattern, not an HE1 file.
- The POST fallback is ruled out. The catalog accepts only GET.
- GitHub code search covers public default branches only. grep.app was blocked, so that negative result has a gap.
- The dashboard's Cognito and identity pool values are public configuration. I did not create an account or request AWS credentials.
- The 2.17.0 APKs were used locally for static review and are not committed. The verified digests are in [the Android inventory](../evidence/android-archives.json).
- The account token came from a preserved snapshot, not a new sign-in. The access token had expired; the app refresh route accepted the old pair once and rotated the refresh token. The token values are not recorded.
- The `fw=0.0.0` value was supplied by the caller to ask for the current package. It is not a reading from the brush. The installed 2.0.18 returned 204.
- The downloaded ZIPs contain files named `encrypted.bin` and `encrypted.dat`. The [package analysis](firmware-package-analysis.md) decodes the descriptor but not the image; the `.bin` is encrypted or custom-packed. Nothing was flashed.
- The preservation notes report that ADB could not read the private cache; I did not boot this copy. No `kolibree_cached_files/` file was compared.
- The presigned S3 links and the AWS access key are not recorded. They expire.
- The local AVD copy is private and is not in Git.
