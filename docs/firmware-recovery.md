# Firmware and bootloader search for hum handles

**December 13, 2026 · Live API probing and public-source search on Linux.** The firmware catalog route exists and still answers. It needs a signed-in account token, not only the app credential that opened the game catalog. I found no public firmware or bootloader image. The `kolibree-firmware` S3 bucket exists but denies listing and object reads.

This record follows the method in [the Unity asset recovery](unity-asset-recovery.md). The exact requests and responses are in [the probe evidence](../evidence/firmware-catalog-probes.json). No brush was connected, no update was started and nothing was flashed.

## Result at a glance

| Question | Answer | Confidence |
| --- | --- | --- |
| Does the firmware catalog still exist? | Yes. `GET /v3/gruware/` returns a JSON error, not a 404 page. | Observed |
| Does the app credential alone open it? | No. It returns HTTP 404 with E531 "Missing access token". | Observed |
| Which header carries the token? | `x-access-token`. A dummy value changes the error to 401 E05 "Invalid access token". | Observed |
| Can the app mint an app-only token? | Not with the recorded client pair. The token route answers 401 `invalid_client`. | Observed |
| Is there a public image? | None found in APKs, IPAs, archives, buckets or web search. | Observed, with the limits below |
| Is a bucket named for firmware? | Yes. `kolibree-firmware` in `us-east-1` denies `ListBucket` and the object keys I tried. | Observed |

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

The token route is `POST /oas/auth/oauth/tokens`. The app also uses `POST /oas/auth/oauth/tokens` for OAuth. I tried the recorded client pair in several shapes:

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

The default client pair in `resources.arsc` (`kolibree_client_id` plus `kolibree_client_secret`, AES-CBC with IV `A1496678BE2F59B59A1BA6644F85248E`) decrypts to an 86-character secret. The OAS token route rejects it with HTTP 400 "Invalid client", as it rejects the production pair. The dev pair has the placeholder ID `17` and was not tested. The values are not recorded here because they add nothing.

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

## What the endpoint wants

The v3 catalog is a compatibility check, not a file server. The inputs in the app code are model, hardware, serial and installed firmware. It answers with a link, filename and checksums for the files. The live route adds one more requirement: a user access token in `x-access-token`.

That makes four conditions for a download: a signed-in account, a valid app signature, the brush identity fields, and a live link in the answer. We have the second condition. On December 13 a serial was reported from the search; it is not recorded here. We lack only a signed-in account token.

[The request recipe](firmware-catalog-request.md) gives the exact URL, headers, signing check and a tool that sends the candidate forms. A token holder can make the call without sharing the token.

## Failed paths

| Path | Result | What it showed |
| --- | --- | --- |
| Trust the OAS as the full API | 15 paths, no firmware | The OAS covers accounts and brushing, not every service. |
| Anonymous gruware request, December 12 | 401 E01 | The route needs client credentials. |
| Signed gruware request with app credentials | 404 E531 | The route exists and also needs an access token. |
| `Authorization: Bearer` | 404 E531 | The token is not read from that header. |
| Query `access_token` | 404 E531 | The token is not read from the query. |
| Client-credentials grant with the catalog pair | 401 `invalid_client` | The catalog client is not an OAuth client for this route. |
| `api.s`, `api.d`, `test.api` | TLS handshake failure | The staging hosts are gone. |
| `*.kolibree.com` web hosts | CloudFront origin error | The wildcard points at a dead origin. |
| S3 bucket listing and key guesses | 403 | The buckets are private. |
| Archive indexes | No object records | No public copy was indexed under these names. |

## Next useful checks

1. **A signed-in account token.** Log in with the app or the OAS token route, read the access token from the client, and send it as `x-access-token` with the signed request. Success condition: HTTP 200 with a JSON body, or 204 for a current brush. Do not share the password; a token is enough. Accounts may already be deleted. The ready request and a signing self-test are in [the request recipe](firmware-catalog-request.md).
2. **A recorded serial.** The response may differ by serial. A serial was reported on December 13 from the search. It is not recorded here; pass it at call time. The four-input variants are in [the request recipe](firmware-catalog-request.md).
3. **A phone that once updated a brush.** Look for `kolibree_cached_files/` in the Android app data, or for the iOS update cache. Success condition: a ZIP or `.bin` with a Nordic manifest or a version string. Keep the original and its SHA-256.
4. **A token from the signed-in emulator.** The December 11 emulator still holds the app data. Read `accounts.access_token` from `com.colgate.hum` in that emulator, then send it as `x-access-token`. A proxy capture of the app's own update request carries the same header if the database is gone.
5. **Ask the vendor.** Baracoda and Colgate are the rights holders. A preservation request is the only path that can produce an authorised image.

## Limits

- I did not sign in, connect a brush, start an update or flash anything.
- The route may return 204 for a current brush, as the 2022 iPhone diagnostics did. A 204 would not mean the service is empty.
- I did not test the v2 catalog with a token.
- The bucket answers cannot separate "no such object" from "not allowed".
- The app-level credential is app-level. A token from it is not proof that a user session is required; it is evidence from the error codes.
- The 2.17.0 APKs were used locally for static review and are not committed. The verified digests are in [the Android inventory](../evidence/android-archives.json).
