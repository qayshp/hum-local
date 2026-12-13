# Hum Local project handoff

**Checkpoint on December 13, 2026** at [f97491d](https://github.com/qayshp/hum-local/commit/f97491d85d95146f13c82b0da110f5c3ae8137bf). The US account deadline has passed. For everyday use start with [preserving history](retirement.md) or [using a new or previously connected brush](brush-setup.md). No Colgate account is required for ordinary powered brushing or local file recovery.

**Resuming development?** [Compare your checkout with upstream and run the offline baseline](../CONTRIBUTING.md#establish-a-baseline). At review time GitHub had only `main`, [eight open issues](https://github.com/qayshp/hum-local/issues), [no PRs](https://github.com/qayshp/hum-local/pulls) and three prereleases. [Actions](https://github.com/qayshp/hum-local/actions) showed dependency graph runs, no project test workflow. Recheck those sources before assuming work is unclaimed. For a no-hardware task see [the state inspector](#roadmap). For stock app research go directly to [preservation evidence and leads](preservation-handoff.md).

## Findings and how to reproduce them

The table separates implemented paths from experiments. Linked guides own the observations and procedures. Commit IDs attached to historical reports locate the evidence in Git. Unless the test revision is identified separately, the exact executable used is unknown.

| Component | Established | Still unknown or limited |
| --- | --- | --- |
| [Retirement and exports](retirement.md) | Colgate set December 11, 2026 as its US deadline and confirmed standalone brushing. Four personal-data PDFs from one Connect account contained profile details only. [Android 2.27.0](android-retirement-test.md) cleared its local data after Back on the retirement screen in an offline emulator. | Exact server shutdown, retention and further exports. The [iPhone wipe interface](ios-features.md#retirement-and-retrieving-history) is code evidence only. |
| [iPhone database recovery](ios-local-history.md#what-a-real-backup-yielded) | One encrypted Finder backup yielded sessions, dates, durations, direct profile relationships and per-surface times. In a sample, raw durations matched Journal seconds. | Whether each backup contains those files or all server history. The saved average did not consistently match the displayed coverage score. |
| [Hum Coach for iPhone](iphone-coach.md) | Xcode builds from source. An iPhone simulator displayed a real recovered report and verified per-person counts, dates and surface details. A separate synthetic report exercised the Files picker. | Physical iPhone Bluetooth and audio. The real report was loaded through the app's import code because the simulator picker did not show it. Recovered reports are exported separately from coach backups. |
| [Android history](export-fields.md#history-observed-in-the-mac-guest) | A fresh signed-in 2.17.0 emulator showed older check-ups on December 11. On December 12 a [restored checkpoint](export-fields.md#offline-restore-on-the-mac) reopened the cached Journal offline. The [Room reader](timeline-android-room.md) processes saved copies of two documented schemas in tests. | Encrypted traffic did not identify the actual response. Stock Android blocked direct database access. Current account validity and server completeness remain unknown. |
| [Other history sources](retirement.md#recover-history-from-what-you-have) | The [desktop viewer](windows-quickstart.md#view-brushing-history) combines local files. Apple Health intervals, Watch stores, screenshots and weekly recaps preserve different fields. | Overlap across sources can duplicate a brushing. A display name, time interval or current brush assignment alone cannot identify a past user. |
| [Bluetooth](bluetooth.md) and [firmware](firmware.md) | Windows queried three HE1 handles on firmware 2.0.18, hardware 3.2. Device information, battery, [calibration reads](clock-calibration.md) and Classic counts succeeded. [Repeated counts agreed on December 2, then one changed to zero on December 3](bluetooth.md#what-a-zero-count-tells-us). Owner and profile attempts timed out. A December 13 local read-only pass recovered firmware 2.0.18 and bootloader 3.0.9 from the live catalog; the files are private and not in Git. | Cause of the change and owner state unknown. No program readback over Bluetooth. The local pass used a preserved account token; the cache remains unreadable with ADB, and the package is encrypted. New-handle initialization, first offline storage, cross-device identity, ownership reassignment, reset effects and confirmation of clock writes on hardware remain open. Model 7 is ambiguous. |
| [Motor and motion](motor.md) | The [accelerated Windows demo](windows-quickstart.md) generated prompts with simulated playback. The [virtual Bluetooth lab](bluetooth-lab.md) exercised timing. Simulated notifications and motion inputs tested application behavior. | A complete physical coaching session with independent timing. Prompt completion cannot measure actual surface coverage. |
| [Stored files](stored-files.md) and [legacy records](legacy-history.md) | Code inspection and fixtures establish command formats, decoding, archive integrity and stop conditions. The simulated queue can return multiple files. | Physical file retention and advancement. [One-brushing trial](hardware-trial.md) requires an empty spare and disposable data. Unchanged counts across queries cannot establish what happens when a file is read. |
| [Android preview](android-standalone-coach.md) and [offline model](android-offline-scorer.md) | Earlier ARM64 emulator builds exercised coaching and scoring using the owner's local 2.27.0 XAPK. The published APK passed file, signature and manifest checks. | [Runtime acceptance for that exact APK](android-standalone-coach.md#verify-a-published-apk-in-an-offline-emulator), physical HE1 behavior and field accuracy. The trained model is separate from the download. |
| [Coverage research](native-coverage.md) | Saved processed times, default scores from the archived engine, [guided replay](live-zones.md) and [independent estimates](independent-zones.md) have different sources. Tests include synthetic controls and held-out public recordings. | Reproducing every Connect check-up or estimating actual surfaces for a new user. Use [observer labels](labeled-trials.md) and [held-out stored trials](stored-calibration.md) before drawing conclusions. |
| [Earlier Android game archives](legacy-android-games.md) | December 13 static review of 32 older Kolibree and Colgate packages found 19 with embedded GoPirate scenes. Five distinct Unity data sets include map, runner and audio content. | 32-bit Unity libraries. No verified offline session, hum support or standalone Rabbids package. The later downloadable bundles are recovered separately. [Unity asset recovery](unity-asset-recovery.md). |
| [Android hum archives](android-feature-matrix.md) and [iPhone archives](ios-release-history.md) | 38 signed Android forms cover 33 releases. 71 licensed iPhone deliveries cover 62 distinct builds. The latest acquired hum builds with GoPirate code were Android 2.17.0 and iPhone 2.13.2. | [Android](android-games.md) showed a brush prerequisite. [iPhone](ios-games.md) has compiled game code. The production catalog now returns the external assets; offline play remains unverified. [Recovered bundles](unity-asset-recovery.md). Earlier store availability may have changed. |

## Published builds and current source

All three [GitHub releases](https://github.com/qayshp/hum-local/releases) are previews published on December 4, 2026 UTC. On December 13 the Mac review verified the six payloads against their SHA-256 sidecars and GitHub asset digests. Packaged guides reflect their build date. Use the [current retirement guidance](retirement.md) today.

| Delivered artifact | Evidence and source differences |
| --- | --- |
| Windows ARM64 and x64 [preview 1](https://github.com/qayshp/hum-local/releases/tag/v0.1.0-preview.1) (`4b79f59`) and [preview 2](https://github.com/qayshp/hum-local/releases/tag/v0.1.0-preview.2) (`4c41764`) | Each ZIP's `build-info.json` identified the tagged commit. All bundled `hum_local` Python modules matched that tag after line-ending normalization. Preview 2 adds the combined viewer and source lists. Current source adds [explicit archive assignments](brush-setup.md#keep-two-users-history-separate) and direct UTF-8 CSV output. Preview 2 lacks these changes. [Windows 11 ARM64 results](windows-quickstart.md#build-from-source) report ten combined-history tests passing on each preview 2 ZIP, with x64 under emulation. The Mac checked files only. |
| [Android preview 1](https://github.com/qayshp/hum-local/releases/tag/android-v0.1.0-preview.1) (`3442f29`) | `apksigner verify --print-certs` matched the certificate digest in the release notes. `aapt dump badging` showed `org.humlocal.coach`, API 35 minimum, Bluetooth scan/connect and no internet permission. The synthetic recording matched [the fixture generator](../tools/bluetooth-lab/stock_classic_fixture.py) byte for byte. The [score verifier](../tools/android-model-lab/check_preview_score.py) arrived later at `6503573`. The APK still needs a runtime check. |
| [Hum Coach for iOS](iphone-coach.md#try-the-prototype) | Source only, iOS 17+. After the preview tags, `8e57a98` and `788adbb` added selected session counts, date range and measured-session count. No iPhone release here. |

An installed copy can differ from all three. Record its package, version, build, origin and hash where available. No personal installation was inventoried in this review. The archived Colgate apps and the Android diagnostic package `org.humlocal.scorelab` are separate from the previews.

## Reproduce the software checks

[Commands and dependencies](../CONTRIBUTING.md#component-checks) · [iOS simulator](iphone-coach.md#run-tests) · [Windows packaged checks](windows-quickstart.md)

On December 13, a clean Git archive of `2a25723` on Apple Silicon macOS 27.2.1 reproduced the December 12 suite totals at `788adbb`. Only documentation changed between these revisions. These are local runs with synthetic data.

| Executed on the Mac | Result |
| --- | --- |
| CPython 3.11.18 and 3.14.8, site packages disabled | 27 baseline tests passed on each. The processed fixture returned 8% coverage. With the package installed on 3.14.8 the demo reached the motor goal and ended. |
| CPython 3.14.11 with Tk, encrypted-backup extra, NumPy 2.5.5 and scikit-learn 1.8.0, physical temporary path | 374 passed, no skips. The smaller baseline overlaps this suite. |
| Node 26.11.1, npm 11.20.0, Realm 20.2.0 | Four reader tests passed, no skips. |
| Xcode 27.2, fresh iPhone 17 Pro simulator, iOS 27.2, signing disabled | 92 unit and four UI tests passed, no skips. The [manual recovered-report check](iphone-coach.md#run-tests) was separate. |

Both Android variants built locally with development keys, JDK 21.0.2, SDK 35 and Build Tools 36.0.0. The three entries compared between the standalone build and the release APK were byte-identical — `AndroidManifest.xml`, `classes.dex` and `assets/hum-local-live-callback.dex`. Development signing produces a different APK. A matching version label cannot authenticate an installed build.

A separate December 13 run on Windows 11 ARM64 used a clean Git archive of `f97491d` and synthetic inputs. All 374 Python tests passed without skips on native CPython 3.12.10 with Tk 8.6, Bleak 3.1.0, the encrypted-backup extra and the same research package versions as the Mac. One `ResourceWarning` came from the [synthetic pause comparison](../tests/test_stored_alignment.py). The nested test fixture’s `doCleanups()` returned false in isolation and garbage collection removed its temporary directory.

The four reader tests passed with preview 2’s x64 Node 24.18.0 and Realm 20.2.0. Both preview 2 ZIPs passed the ten combined-history tests again. See [PowerShell export checks](windows-quickstart.md#capture-and-export-from-powershell) and the [archive score round trip](android-offline-scorer.md#verified-results).

The December 13 Windows fixes based on `141cbf0` moved temporary-directory cleanup to the running test case. All 377 tests passed on the same Windows environment with resource warnings enabled and no cleanup warning. Synthetic tests covered one handle shared across two archives, roster reloads and CSV export. Windows PowerShell 5.1 and PowerShell 7.7 both passed the ZIP step and [direct UTF-8 export](windows-quickstart.md#capture-and-export-from-powershell) with a non-ASCII alias.

These reviews did not retest Android runtime behavior, authenticated services, private history imports, hardware or motion accuracy. Passing synthetic tests alone cannot verify a real brush, a particular backup or server completeness.

## Coordinate work across computers

- **Brush identity.** Windows physical results (`a25b69d`, `bda62b5`, `40b6000`, supplemented in `2a25723`) establish count replies without reading files. The [virtual transfer](bluetooth-lab.md) at `dd81f3d` exercises a simulated queue. There is no trace linking a queue change to recovered phone rows. A roster applies to earlier matching rows too. [Separate users before reassigning](brush-setup.md#keep-two-users-history-separate).
- **History.** [Mac recovery](ios-local-history.md#what-a-real-backup-yielded) (`449bcae`) and the [Android Journal](export-fields.md#history-observed-in-the-mac-guest) agreed on sample timestamps and durations for one profile. These are overlapping views of one account. A Windows [recovery report](ios-local-history.md#run-recovery-in-windows) starts unassigned. The Mac display used separately verified profile links and a private roster. Windows [weekly email checks](export-fields.md#recover-weekly-summaries-from-email) verified dates and aggregate metrics for 75 periods. Check damaged mail headers before interpreting an empty result.
- **Archives.** The December 2 inventories (`2391670` for Android, `4c6d561` for iPhone) identify deliveries. The Surface [Android search](android-games.md#surface-archive-and-runtime-check) and [Mac emulator](android-games.md#mac-emulator-launch) tested different stages of delivery. A local loader, account access and downloaded scenes are separate evidence. See [what would change the firmware result](preservation-handoff.md#what-would-change-the-result) before repeating a failed approach.

## Roadmap

Priorities and full acceptance criteria belong to the linked issues. These are entry points at the checkpoint. The updates above the historical plans in #1 and #2 take precedence over their original time-sensitive instructions.

| Tracked work | Useful next step and evidence needed |
| --- | --- |
| [#1 History recovery](https://github.com/qayshp/hum-local/issues/1) | One encrypted Finder backup succeeded. For another format, reproduce a gap with an invented fixture and verify counts, units, attribution and preservation of the input. [Mac](ios-mac-handoff.md) · [Windows](ios-local-history.md#run-recovery-in-windows) |
| [P0 #2 Original onboarding](https://github.com/qayshp/hum-local/issues/2) | The pre-retirement capture window passed. Inspect any authorized [saved trace](att-trace.md) against the [command catalogue](device-communication.md). Document ordering and gaps. Avoid resetting a brush or reopening a sole installation to recreate it. |
| [P0 #3 Initialization inspector](https://github.com/qayshp/hum-local/issues/3) | Start with [synthetic tests for the inspector](#start-issue-3-without-hardware). Existing `info --serial` lacks ownership state. A later comparison on a spare needs permission and a valid reference for setup. |
| [P1 #4 Identity bug](https://github.com/qayshp/hum-local/issues/4) | [Roster matching](../hum_local/family_status.py) and [iOS assignments](../ios/HumCoach/FamilyProfiles.swift) depend on local identifiers. Test missing, conflicting and duplicate identifiers without merging people or changing old rows. Cross-platform serial stability needs independent confirmation. |
| [P1 #5 Clock](https://github.com/qayshp/hum-local/issues/5) → [P1 #6 Offline onboarding](https://github.com/qayshp/hum-local/issues/6) | Use #2 evidence and #3 state before any authorized trial on a genuinely unconfigured spare. Distinguish enabling storage from correcting dates. Onboarding also depends on #4. Prove reconnect, motor observation and a correctly dated, retrievable disposable session offline on HE1 with Python/Windows before extending to phones. |
| [P2 #7 Reassignment](https://github.com/qayshp/hum-local/issues/7) and [P2 #8 Reinitialization](https://github.com/qayshp/hum-local/issues/8) | Establish minimal supported operations and effects on pending data first. Require explicit confirmation, failure recovery, verification after reconnect and unchanged historical attribution. Firmware changes remain outside routine setup. |

### Start issue 3 without hardware

Read the [owner and profile evidence](bluetooth.md#what-a-zero-count-tells-us) and [query formats](device-communication.md#device-parameters-catalogue). The stock app treats owner zero as a wildcard and profile one as shared. Neither proves factory state. Physical attempts timed out. At this revision [advertisement parsing](../hum_local/protocol.py) keeps model and seamless mode only. Keep advertised and queried values distinct.

After [installing the base package](../CONTRIBUTING.md#component-checks) with Bleak, start with these synthetic checks. All 18 tests passed at the checkpoint. Extend these fixtures to cover the new behavior.

```sh
python -m unittest tests/test_device_info.py tests/test_protocol.py tests/test_file_transport.py
```

Follow the [CLI](../hum_local/cli.py) through [selection](../hum_local/transport.py), [device info](../hum_local/device_info.py) and [queue counts](../hum_local/history.py). Test explicit selection, redaction, split advertisements, little-endian replies, missing versus zero/shared, malformed replies, timeouts and disconnects. Assert only expected queries and count operations, no file selection or settings changes.

### Other verification opportunities

These have no assigned priority. Exercise [the exact Android preview](android-standalone-coach.md#verify-a-published-apk-in-an-offline-emulator) with the matching owner-supplied XAPK and exported score. A synthetic iOS regression could check [recovered report filters](iphone-coach.md#view-recovered-colgate-history) including missing dates, partial measurements, explicit zero and empty selections. The [physical queue experiment](hardware-trial.md) is separate and automatically selects files. It needs explicit authorization, an empty spare and disposable data.
