# Firmware search log

A chronological record of the attempt to recover Hum Electric firmware. It lists the paths that worked, the paths that failed and the paths not finished. It supersedes the summary in [firmware.md](firmware.md) where they differ. Credentials and tokens are not repeated here; see [the request recipe](firmware-catalog-request.md) on `research/firmware-recovery`.

Times are UTC. "Observed" means a response this session received. "Inferred" means read from app code.

## Before this session

- **December 2 to 13:** Earlier review (see [firmware.md](firmware.md)). No HE1 image in 141 archives or 71 iPhone deliveries. Three HE1 handles reported firmware 2.0.18 and hardware 3.2.
- **December 13 (`research/firmware-recovery`, `0fe64be`):** Signing recipe reproduced. `GET /v3/gruware/` answered `404 E531 "Missing access token"` with the embedded production pair, and `x-access-token` was the only header that changed the answer. Account token routes exist but were tested only with dummy values. Public S3 bucket `kolibree-firmware` denies listing and reads. Haxrob's 2024 write-up gives no file.

## 2026-12-14

### 05:51 Baseline

- Branch `claude/freemilk_firmware` at `fa5d8a5` (AGENTS.md change only). Working tree had uncommitted edits to `docs/firmware.md` and `docs/project-handoff.md` from an earlier probe.
- Those uncommitted edits said the embedded credentials now return `401 E02` on every route. **Correction below: that statement could not be reproduced.**

### 05:55 Signing self-test (observed)

- The recipe reproduces the known-good vector `zZdKVcmJ…` exactly.

### 05:56 Credential check (observed, conflicts with earlier note)

| Request | Result |
| --- | --- |
| `GET /v1/assetbundle/?os_device=IOS&loader_version=3.0.3`, production pair | HTTP 200, 12 bundles listed |
| `GET /v3/gruware/?model=he1&hardware=3.2`, production pair | HTTP 404 `E531 Missing access token` |

So the production pair is still accepted. The earlier `E02` result could not be reproduced. We do not know the cause. Treat the earlier `E02` claim as unverified and retracted.

### 06:00 Gruware variants (observed, all failed to reach the token check)

- `/v2/gruware/?model=he1&hardware=3.2`: `E531`.
- `/v3/gruware/?model=he1&hardware=3.2&serial=…&firmware_version=2.0.18`: `E531`.
- `/v3/gruware/?model=HE1&hardware=3.2`: `E531`.
- `/v3/gruware/` with no query: `E531`.
- Conclusion: the gruware route needs a valid account token before it reads any inputs. Without a token, the query cannot be tested.

### 06:02 Other firmware-looking routes (observed)

- `/v1/gruware/` and `/v3/firmware/`: HTML 404, no such route.
- `/v2/firmware/`: `401 E03 "Need valid client credentials"`. The route exists, but this signature is rejected. Its key may differ.
- `/v1/firmware/` with no query: `400 E70 "Wrong arguments"`, with **no** `E531`. The route needs no account token.

### 06:05 First v1 sweep: failed

- Sweeps used guessed parameter names (`model`, `hardware`, `version`, `fw_version` and others) and path forms (`/v1/firmware/he1/3.2`). All returned `E70`.
- Cause: the parameter names were wrong. Not a lack of access.

### 06:15 Parameter names from app code (inferred from a public APK)

- The public APK catalog served Kolibree build version code 282 (2.11.2). Its size, 62,319,495 bytes, and SHA-256 `91bc2ee6…a28a5` match [the Android inventory](../evidence/legacy-android-games.tsv).
- Its `UpdateFirmwareRequest.buildUrl` builds `/v1/firmware/?fw=<firmware>&model=<model>` and adds `&hw=<hardware>` only when the model is not `kltb003`, and `&serial=` when set.
- Kolibree 2.11.2's `ToothbrushModel` enum maps `KLTB001` to Kolibree, `KLTB002` to Ara, `KLTB003` to **Connect M1**, and `CE1` to Connect E1. HE1 is not in this enum.

### 06:20 v1 probes with those names (observed)

- `fw=2.0.18&model=he1&hw=3.2`, and `HE1`, `hum`, `KLTB003` with `hw=3.2`: all `E70`.
- `fw=2.0.18&model=kltb003` (no `hw`): `HTTP 204` (no update offered).

### 06:25 v1 model and version sweep (observed, partial)

- `kltb002` with any firmware value: `HTTP 500 "Internal server error"`.
- `kltb003` with `fw=0.0.0`: `HTTP 200`, `{"link": "https://d2sbp0id6utdtx.cloudfront.net/fw/pmm-kltb003-0.11.1-gru_data_pmm_20.0.2.zip", "fw": "0.11.1"}`.
- `kltb003` with `fw` from `1.0.0` to `2.0.18`: `HTTP 204`.
- `KLTB001`, other codes, and HE1-style names: `E70`.
- A second sweep of `kltb001` to `kltb099` with `fw=0.0.0` was started but **not finished** because the turn was interrupted. Its results are not recorded.

### 06:30 Download of the offered package (observed)

- File: `pmm-kltb003-0.11.1-gru_data_pmm_20.0.2.zip`, from the link above. S3 `Last-Modified: 2018-02-07`.
- Size: 283,588 bytes. SHA-256 `480827b82e45d555b20ec135bb756a1bc91efe7c8e38e30c2618466d80bff4c5`.
- Contents: `manifest.json` (Nordic application entry), `app_gru.dat` (137 bytes, Nordic init packet), `app_gru.bin` (282,992 bytes, Cortex-M image; first word `0x2000ff80` is a plausible SRAM stack pointer).
- Stored in the scratchpad only. **Not committed.** Not flashed or installed.

### 06:40 Identity of the package (inferred from app code)

- The package is for `KLTB003`, which the 2.11.2 app names **Connect M1**. It is **not** evidence of HE1 firmware.
- It is a usable firmware image for a different product and a different version line, and it shows the catalog still serves old packages without an account token.

### Where the earlier E02 answer came from (inferred)

Before 05:56 on December 14 a probe of the same routes answered `E02 "Invalid client credentials"` everywhere, including the assetbundle route that then returned HTTP 200. That result is withdrawn.

The likely cause is a secret derived with the wrong initialization vector. The probe did not use the production secret recorded in [the request recipe](firmware-catalog-request.md), and a garbled secret that is still valid Base64 receives exactly `E02`, because the server rejects the credential value rather than the signature format. The recipe's pair reproduces both recorded signatures and was accepted on December 14. This explanation is inferred. The earlier run was not reconstructed, so the cause is not established.

Keep both results with their dates. A route answer is only as good as the credential derivation behind it, so reproduce the signature vector before reading a negative answer as a property of the service.

### Records kept outside Git

Licensed and private material from this session stays in the chat scratchpad. The repository records only sizes and digests.

| Item | Size | SHA-256 |
| --- | --- | --- |
| `com.kolibree` 2.11.2 (282) APK | 62,319,495 | `91bc2ee6c1f8f27c6bff70a1d7bc48431ee1525dd83d11caaaffc4ca138a28a5` |
| `pmm-kltb003-0.11.1-gru_data_pmm_20.0.2.zip` and its extracted files | 283,588 | `480827b82e45d555b20ec135bb756a1bc91efe7c8e38e30c2618466d80bff4c5` |
| `dexdump -d` of `classes.dex` and `classes2.dex` | 127,641,076 and 58,140,691 | not recorded |

The APK came from the public catalog the project's [archive fetcher](../tools/fetch_android_archives.py) already uses (`api.pureapk.com`). It was accepted only because its size and SHA-256 matched the row already in [the older Android inventory](../evidence/legacy-android-games.tsv); a catalog download is not evidence until the recorded digest agrees. The firmware package carries the S3 `Last-Modified` date 2018-02-07 and a Nordic `manifest.json`, init packet and application image. Neither file was installed, connected or flashed.

### Repeat the probes

[The probe tool](../tools/probe_kolibree.py) sends one signed or anonymous request and prints only the status and error code. Its `--self-test` checks the signing code against the two recorded vectors, which must match before any answer is read. `--save` writes one request's status, headers and body to a directory outside Git, so a file link is recorded before it can expire. Credentials come from `KOLIBREE_CLIENT_ID` and `KOLIBREE_CLIENT_SECRET` and are never printed or written.

## What is not done

- The `kltb001`–`kltb099` sweep was not finished.
- The caller of `UpdateFirmwareRequest` (which app version sends it, and which models it uses) was not located in `classes2.dex`.
- No model string for HE1 was found on the v1 route. `he1`, `HE1`, `hum`, and `hum-electric` all returned `E70`.
- The HE1 model code on the newer app (2.17.0, 2.27.0) has not been traced to a v1 or v3 string.

## Limits

- The 2018 package's product identity rests on one enum in one app version. It has not been checked against a physical Connect M1.
- Whether `KLTB003` firmware is the same family as HE1 is unknown. The package is not evidence of HE1 firmware.
- The `/v2/firmware/` `E03` answer may mean the route needs a different key. That is untested.
- The unexplained `E02` result from earlier on December 14 is not reproduced. The cause is unknown.

## Next useful checks

1. **Find the HE1 model string on the v1 route.** Trace the `ToothbrushModel` enum in a newer app, 2.17.0 or 2.27.0, for an HE1 entry. Try its `KLTB` code on `/v1/firmware/?fw=…&model=…`. Prerequisite: the newer APK, from the archive inventory. Success condition: a 200 with a link for a version above 2.0.18, or a 204 that matches the HE1 firmware.
2. **Finish the `kltb001`–`kltb099` sweep** with `fw=0.0.0` and record every non-`E70` answer.
3. **Verify the Connect M1 identity** of the package against a physical Connect M1 handle, if one is available. Do not connect or update a brush without explicit authorization.

No brush was connected. No update was started. Nothing was flashed.
