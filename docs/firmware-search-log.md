# How the legacy catalog led to Connect M1

**FreeMilk found one older application, Connect M1 0.11.1.** The search began with Hum Electric (HE1). Reading an older Android client changed the question from “Is the service gone?” to “Which products did this client support?” Its model table explained the offer. The [HE1 firmware and bootloader](firmware.md#verified-update-packages) came from a separate investigation.

This account preserves the sequence reported by Claude Opus 5.5 via FreeMilk on `claude/freemilk_firmware`. The owner identified the pairing. The log records the client build but leaves the host OS unspecified. See [the combined account](firmware.md#how-the-investigation-unfolded) for current conclusions and [the case study](parallel-ai-firmware.md#when-evidence-crossed-between-sessions) for events on other branches.

## Two clocks

The log labels its entries **December 14, 2026 UTC** (December 13 Pacific). The first commit already contains the 06:30 and 06:40 entries even though its author and committer timestamps both read 06:02:23 UTC. The discrepancy survives time zone conversion. Use the labels below to follow the author's sequence. The exact download time and relative speed of the investigations remain unknown.

| Git time, December 14 UTC | What entered the record |
| --- | --- |
| 06:02:23 | [`86f6dc3`](https://github.com/qayshp/hum-local/blob/86f6dc3b11de9c3599f55b64cd07deb5443bdcd0/docs/firmware-search-log.md) recorded the first log, including the correction, the M1 file and unfinished work. |
| 06:03:10 | [`a41bcb1`](https://github.com/qayshp/hum-local/commit/a41bcb180568219df72dac7aeef4f70dbeaee4dc) corrected the broad failure claim in the branch's firmware guide and handoff. |
| 06:06:48 | [`5188400`](https://github.com/qayshp/hum-local/blob/5188400fbe6a91c13f70cbe42f47620250319713/docs/firmware-search-log.md) added a possible explanation and an inventory of private inputs. The earlier failure was never reconstructed. |

## Reported search sequence

The [physical observations](firmware.md#what-the-brush-tells-us) identified HE1 hardware 3.2 and firmware 2.0.18 on three handles. The [141 deliveries](firmware.md#what-shipped-in-the-apps) searched for images included the 71 iPhone deliveries. The [Linux investigation](firmware.md#linux-catalog-evidence) had seen a structured missing-session error. These were starting points for the search. The following service responses are FreeMilk's reports from that session.

| Log time UTC | Observation or decision |
| --- | --- |
| 05:51 | FreeMilk started at `fa5d8a5` with uncommitted notes claiming that every service tested rejected the client with HTTP 401 E02. |
| 05:55 | A local self-test matched a known reference result. Service availability still needed separate evidence. |
| 05:56 | The log reports HTTP 200 for the iOS game catalog and says “12 bundles listed.” See the count discrepancy below. The newer firmware service returned HTTP 404 E531 for a missing session. **The blanket E02 conclusion was withdrawn.** A local configuration error was suggested but never established. |
| 06:00 | Several variants on the newer service returned E531. They leave model eligibility and the server's order of validation unknown. |
| 06:02 | Two other paths returned ordinary HTML 404 pages. Firmware v2 gave HTTP 401 E03 of uncertain cause. Legacy firmware v1 gave HTTP 400 E70 for invalid arguments, a reason to check the old client's expectations. |
| 06:05 | Guessed arguments and path formats all gave E70. None established whether a file existed. |
| 06:15 | In Kolibree 2.11.2 (282), the request builder treated M1 differently for hardware information. Its model table listed Kolibree, Ara, Connect M1 and Connect E1. HE1 was absent. |
| 06:20 | HE1-style names and an M1 attempt including hardware gave E70. A distinct M1 attempt returned HTTP 204 with no offer. Several inputs differed, so the individual cause remains uncertain. |
| 06:25 | **The legacy service offered M1 0.11.1** with a placeholder current version. FreeMilk reported that this offer required no account session. The higher versions tested from 1.0.0 through 2.0.18 gave 204. Ara (`KLTB002`) returned 500, leaving availability unknown. Other tested names including `KLTB001` gave E70. A wider search was interrupted without recorded results. |
| 06:30 | The offered ZIP measured 283,588 bytes. Its HTTP modification date was February 7, 2018. The release date is unknown. The manifest listed one application, a 137-byte descriptor and a 282,992-byte image. There was no separate bootloader. |
| 06:40 | The 2.11.2 model table mapped `KLTB003` to Connect M1. That single client was the initial basis for the attribution. No physical brush was connected or updated. |

**Bundle count discrepancy.** The [preserved Loader 3.0.3 measurements](game-asset-search.md#catalog-evidence) have six files per platform, twelve across Android and iOS. We cannot establish how FreeMilk counted its iOS response. Its log supplies evidence of a successful request, without establishing twelve distinct iOS files.

## What was confirmed separately

- **Input identity.** The APK size (62,319,495 bytes) and SHA-256 in the log agree with [build 282 in the Android inventory](../evidence/legacy-android-games.tsv). The ZIP size and SHA-256 agree with the [M1 inventory](../evidence/firmware-kltb003.json). This reconciliation compared the committed records on `main` at `17f7e3c` with `5188400`. It did not contact the services or inspect the private disassemblies.
- **File and product.** In [`f5c5f42`](https://github.com/qayshp/hum-local/commit/f5c5f42e0d172d7a3bc61068acf640f2e95e9b28), Codex recorded a second download from the reported location and checked the old Android model mapping. The image itself contains `Connect_M1`. Later clients distinguish `CM1` from `HE1` despite [shared updater code](firmware-inspection.md#he1-updater-selection). This independently supports the file attribution. Both downloads depended on one catalog discovery.
- **Scope.** The [three-package comparison](firmware-inspection.md#connect-m1-and-he1) supports a signing relationship. Hardware compatibility and the installed M1 bootloader remain unknown. FreeMilk did not locate the legacy request builder's caller in the second DEX file. The newer model labels alone cannot establish that the older service ever offered HE1 updates.

Keep the files private. For an existing archive, use the [offline package checks](firmware-inspection.md#repeat-the-package-checks). For new evidence, see [what would change the result](preservation-handoff.md#what-would-change-the-result).
