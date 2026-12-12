# Hum Local project handoff

**Reviewed December 12, 2026. The US account deadline has passed.** The [retirement guide](retirement.md) covers what to preserve now. The [brush guide](brush-setup.md) covers first use, switching apps or phones, and changing users. Start there for everyday use.

For another research session, start with the [Colgate Connect preservation handoff](preservation-handoff.md). It covers the app archives, client authentication evidence, firmware, the restored Android guest, GoPirate and the remaining recovery opportunities.

## Findings and how to reproduce them

Each result below names the environment or source that supports it. A successful test with a simulated brush establishes how the software responds to those inputs. Physical tests must also show what the handle sends and retains.

| Component | Established | Still unknown or limited |
| --- | --- | --- |
| [Retirement and exports](retirement.md) | Colgate set December 11, 2026 as its US deadline and confirmed standalone brushing. Four personal-data PDFs from one Connect account contained profile details only. [Android 2.27.0](android-retirement-test.md) cleared its local data after Back on the retirement screen in an offline emulator. | Exact server shutdown, retention and further exports. The [iPhone wipe interface](ios-features.md#retirement-and-retrieving-history) is code evidence only. |
| [iPhone database recovery](ios-local-history.md#what-a-real-backup-yielded) | One encrypted Finder backup yielded sessions, dates, durations, direct profile relationships and per-surface times. In a sample, raw durations matched Journal seconds. | Whether each backup contains those files or all server history. The saved average did not consistently match the displayed coverage score. |
| [Hum Coach for iPhone](iphone-coach.md) | Xcode builds from source. An iPhone simulator displayed a real recovered report and verified per-person counts, dates and surface details. A separate synthetic report exercised the Files picker. | Physical iPhone Bluetooth and audio. The real report was loaded through the app's import code because the simulator picker did not show it. Recovered reports are exported separately from coach backups. |
| [Android history](export-fields.md#history-observed-in-the-mac-guest) | A fresh signed-in 2.17.0 emulator showed older check-ups on December 11. On December 12 a [restored checkpoint](export-fields.md#offline-restore-on-the-mac) reopened the cached Journal offline. The [Room reader](timeline-android-room.md) processes saved copies of two documented schemas in tests. | Encrypted traffic did not identify the actual response. Stock Android blocked direct database access. Current account validity and server completeness remain unknown. |
| [Other history sources](retirement.md#recover-history-from-what-you-have) | The [desktop viewer](windows-quickstart.md#view-brushing-history) combines local files. Apple Health intervals, Watch stores, screenshots and weekly recaps preserve different fields. | Overlap across sources can duplicate a brushing. A display name, time interval or current brush assignment alone cannot identify a past user. |
| [Bluetooth](bluetooth.md) and [firmware](firmware.md) | Windows queried three HE1 handles on firmware 2.0.18, hardware 3.2. Device information, battery, [calibration reads](clock-calibration.md) and repeated Classic counts succeeded. Both stock apps contain update clients. | No verified firmware image or program readback. New-handle initialization, first offline storage, cross-device identity, ownership reassignment, reset effects and confirmation of clock writes on hardware remain open. Model 7 is ambiguous. |
| [Motor and motion](motor.md) | Desktop demos and the [virtual Bluetooth lab](bluetooth-lab.md) exercised timed cues. Simulated notifications and motion inputs tested application behavior. | A complete physical coaching session with independent timing. Prompt completion cannot measure actual surface coverage. |
| [Stored files](stored-files.md) and [legacy records](legacy-history.md) | Code inspection and fixtures establish command formats, decoding, archive integrity and stop conditions. The simulated queue can return multiple files. | Physical file retention and advancement. [One-brushing trial](hardware-trial.md) requires an empty spare and disposable data. Unchanged counts across queries cannot establish what happens when a file is read. |
| [Android preview](android-standalone-coach.md) and [offline model](android-offline-scorer.md) | Earlier ARM64 emulator builds exercised coaching and scoring using the owner's local 2.27.0 XAPK. The published APK passed file, signature and manifest checks. | [Runtime acceptance for that exact APK](android-standalone-coach.md#verify-a-published-apk-in-an-offline-emulator), physical HE1 behavior and field accuracy. The trained model is separate from the download. |
| [Coverage research](native-coverage.md) | Saved processed times, default scores from the archived engine, [guided replay](live-zones.md) and [independent estimates](independent-zones.md) have different sources. Tests include synthetic controls and held-out public recordings. | Reproducing every Connect check-up or estimating actual surfaces for a new user. Use [observer labels](labeled-trials.md) and [held-out stored trials](stored-calibration.md) before drawing conclusions. |
| [Android archives](android-feature-matrix.md) and [iPhone archives](ios-release-history.md) | 38 signed Android forms cover 33 releases. 71 licensed iPhone deliveries cover 62 distinct builds. The latest acquired GoPirate builds were Android 2.17.0 and iPhone 2.13.2. | [Android](android-games.md) showed a brush prerequisite. [iPhone](ios-games.md) has compiled game code. Neither result proves acquisition of external assets or offline play. Earlier store availability may have changed. |

## Published builds and current source

The December 12 software checks below used [788adbb](https://github.com/qayshp/hum-local/commit/788adbb73c3d48158cc7238bcb7cdbbdac852dc0). Subsequent documentation commits record the firmware investigation. Check the current branch before resuming. The repository contains newer documentation and iPhone source than the preview tags. The packaged instructions describe their release date. Use the [current retirement guidance](retirement.md) when handling data today.

- Both ARM64 and x64 ZIPs for [Windows preview 1](https://github.com/qayshp/hum-local/releases/tag/v0.1.0-preview.1) and [preview 2](https://github.com/qayshp/hum-local/releases/tag/v0.1.0-preview.2) matched their published SHA-256 files. Each ZIP's `build-info.json` identified its tag's commit. The bundled `hum_local` Python modules matched those commits after normalizing line endings. Preview 2 adds the combined viewer and source lists. Windows execution results are recorded in the release notes. This review inspected the downloads on macOS.
- The [Android preview](https://github.com/qayshp/hum-local/releases/tag/android-v0.1.0-preview.1) APK and synthetic recording matched their SHA-256 files. Android SDK `apksigner verify --print-certs` matched the release certificate. `aapt dump badging` reported API 35 minimum, Bluetooth scan and connect permissions, and no internet permission.
- [Hum Coach](iphone-coach.md#try-the-prototype) is an Xcode project. There is no iPhone binary among these GitHub releases. The preserved Colgate apps are distinct from the Hum Local clients.

## Reproduce the software checks

From a checkout in a Python 3.11+ virtual environment, install the project and optional dependencies for the encrypted-backup and research tests. For the optional research packages below, use Python 3.14 as tested on macOS. Desktop tests also need Tk and a display.

```sh
python -m pip install '.[ios-backup]' numpy==2.5.5 scikit-learn==1.8.0
python -m unittest discover -s tests -v
```

If macOS test assertions compare `/var/…` with `/private/var/…`, retry with the physical temporary directory path. This affects the test process only.

```sh
TMPDIR="$(cd "${TMPDIR:-/tmp}" && pwd -P)" python -m unittest discover -s tests -v
```

On the Mac, 374 Python tests passed with Tk, the optional dependencies and the physical temporary path. After [installing the pinned Realm reader](ios-local-history.md#recover-brushing-history-from-one-backup), `npm --prefix tools/ios-realm test` passed four native database tests. These runs used invented inputs. In a separate fresh iOS 27.2 simulator, [92 Hum Coach unit tests and four interface tests](iphone-coach.md#run-tests) passed on the same revision. These tests used synthetic data and did not connect to a brush.

## Coordinate work across computers

Fetch `origin`, check the local base against `origin/main`, and use separate branches for concurrent changes. Record the tested source revision, environment, fixture type, result and remaining uncertainty on the relevant evidence page. Keep backups, named reports, account output, simulator data, screenshots, raw traces, device identifiers, licensing material and signing keys private.

- [History recovery #1](https://github.com/qayshp/hum-local/issues/1) now has a real Mac result. Further work can compare other backup formats with synthetic fixtures. [Mac runbook](ios-mac-handoff.md) · [Windows quick start](windows-quickstart.md)
- The original pre-retirement capture window in [#2](https://github.com/qayshp/hum-local/issues/2) has passed. Prefer [saved traces](att-trace.md) and the [command catalogue](device-communication.md). Do not reopen a private installation or reset a brush to reproduce the original setup.
- Work on the [state inspector](https://github.com/qayshp/hum-local/issues/3), [physical identity](https://github.com/qayshp/hum-local/issues/4), [clock trial](https://github.com/qayshp/hum-local/issues/5) and [offline onboarding](https://github.com/qayshp/hum-local/issues/6) remains open. Treat [owner reassignment](https://github.com/qayshp/hum-local/issues/7) and [reinitialization](https://github.com/qayshp/hum-local/issues/8) as research until the behavior and consequences for queued files are established.
