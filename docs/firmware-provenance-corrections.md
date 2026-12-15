# Firmware provenance corrections across branches

**December 15, 2026.** A read of all remote branches found firmware text that is older than the evidence on `main` and on this branch. This note keeps that text from returning in a merge. It does not change the private ZIPs or the recovery result.

## What I checked

I compared the two private ZIPs with `evidence/firmware-package-analysis.json`. Both ZIP SHA-256 values, all six member SHA-256 values and the descriptor digest in reverse byte order match. I did not decrypt an image, connect a brush or start an update. The files stay in the ignored private folder.

## Older text to keep as history

| Branch and last commit | Older text | Current record |
| --- | --- | --- |
| `codex/gopirate-offline-evidence` `d3109d7` and `docs/unity-asset-recovery` `fe94c51` | `docs/firmware.md` is dated December 12 and says there is "no verified firmware image". It has no M1 section. | The HE1 firmware 2.0.18 and bootloader 3.0.9 were recovered on December 13. `main` also records the Connect M1 0.11.1 comparison. See [firmware](firmware.md) here and [package inspection](https://github.com/qayshp/hum-local/blob/main/docs/firmware-inspection.md) on `main`. |
| `claude/freemilk_firmware` `5188400` | `docs/firmware.md` says there is "no verified HE1 firmware or bootloader image" and has no M1 section. | Its own `firmware-search-log.md` records the M1 offer. `main` records the [older comparison package](https://github.com/qayshp/hum-local/blob/main/docs/firmware.md#older-comparison-package). |
| `research/firmware-recovery` and `freebuff/colgate-hum-rescue` `0fe64be` | `docs/firmware-recovery.md` lists a phone as "Not available" and the December 11 AVD as "Not available in this environment", and lists the catalog call as a next check. | The [local pass](firmware-recovery.md#local-access-on-a-mac) used the preserved AVD, refreshed the token and downloaded both ZIPs. |
| `codex/astra-firmware` `87b720f` | `docs/firmware-inspection.md` is an earlier snapshot ("starting at `e708732`"). | Its package results remain valid. Keep the later `main` page for the full checks. Its `docs/firmware.md` already includes the HE1 pair and M1. |

These branches are history. Do not delete them. Do not merge their older firmware pages over the newer text.

## Durable corrections

- **Digest order.** The descriptor digest is `SHA-256(encrypted.bin)` in reverse byte order. Text that says the digest does not match, without naming direct order, is wrong. The byte offsets and field labels are in [the package analysis](firmware-package-analysis.md#the-descriptor).
- **Field names.** Nordic `InitCommand` fields 6 and 7 are `bl_size` and `app_size`. In these two single-component packages, the unused slot is zero.
- **Two-input request.** `?model=he1&hw=3.2` returned HTTP 204. That shows the names passed validation. It does not show that the server read both values or that a manual lookup is possible.
- **Engine trace.** The HE1 Nordic DFU path is code evidence in 2.17.0 and 2.27.0. No update was started, so the runtime path and the brush response are unknown.

## Merge rule

- `docs/firmware.md`: keep the text on this branch. It is newer than the December 12 headers on the other branches.
- `docs/firmware-inspection.md`: `main` owns this page; this branch does not have it. Keep `main`'s copy.
- `docs/firmware-package-analysis.md`: this branch owns this page. Keep its copy.

Check any firmware sentence that states a digest, a field number or a catalog status against the package analysis and this page before you merge it.
