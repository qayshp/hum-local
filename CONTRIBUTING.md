# Contributing to Hum Local

Start with the [current state and roadmap](docs/project-handoff.md). For ordinary use see the [README](README.md). No assistant, connected account, personal records or brush is required for the first check.

## Establish a baseline

Start from a checkout of [the repository](https://github.com/qayshp/hum-local). Run commands at its root. Check the remote name and [default branch](https://github.com/qayshp/hum-local/branches) first. For a fork, substitute the upstream remote for `origin`. Offline, use the local revision and flag remote state as unknown.

```sh
git status -sb
git remote
git fetch origin --tags
git branch -avv
git log -1 --oneline
git rev-list --left-right --count HEAD...origin/main
```

The counts are local-only and upstream-only commits, in that order. Inspect both sides and any uncommitted edits before integrating. Check [PRs](https://github.com/qayshp/hum-local/pulls) and the issue's latest updates. Coordinate concurrent work on separate branches. Preserve the starting branch and other contributors' changes.

Use Python 3.11+ as `python` below. Check `python --version` or substitute your interpreter, for example `python3.14` or Windows `py -3.14`. These source checks use only the standard library and invented inputs.

```sh
python -B -S -m unittest tests/test_android_room.py tests/test_ios_backup.py tests/test_surfaces.py
python -B -S -m hum_local.surfaces tests/fixtures/native-processed-v1.json --checkup
```

At the [documented checkpoint](docs/project-handoff.md#reproduce-the-software-checks) expect 27 passing tests and 8% coverage with a 5,000 ms zone goal. This fixture already contains processed data. The Android preview uses a different original recording and model.

## Where to work

| Task | Start in the implementation | Contract or evidence |
| --- | --- | --- |
| Discovery, protocol and motor timing | [CLI](hum_local/cli.py) → [transport](hum_local/transport.py) → [protocol](hum_local/protocol.py), [device info](hum_local/device_info.py), [motor](hum_local/motor.py) | [Bluetooth](docs/bluetooth.md), [timing](docs/motor.md), [virtual lab](docs/bluetooth-lab.md) |
| Original recordings and scores | [Decoder](hum_local/stored_file.py), [archive](hum_local/history_archive.py), [surfaces](hum_local/surfaces.py) | [Stored formats](docs/stored-files.md), [legacy](docs/legacy-history.md), [coverage](docs/native-coverage.md) |
| Recover saved history | [Backup selection](hum_local/ios_backup.py) → [recovery](hum_local/ios_recover.py) → [Realm reader](tools/ios-realm/read.mjs) → [report](hum_local/ios_history_report.py), or [Android Room](hum_local/android_room.py) | [iPhone recovery](docs/ios-local-history.md), [Android and email](docs/export-fields.md), [other sources](docs/retirement.md#recover-history-from-what-you-have) |
| Desktop and family attribution | [Coach](hum_local/coach.py), [timeline](hum_local/timeline.py), [collection](hum_local/history_collection.py), [viewer](hum_local/history_viewer.py) | [Family timeline](README.md#keep-a-family-timeline), [Windows](docs/windows-quickstart.md) |
| Shared history prototypes | [Manifest](hum_local/shared_manifest.py), [SQLite importer](hum_local/consolidation.py), [family](hum_local/shared_history.py), [research](hum_local/artifact_catalog.py), [rehearsal](hum_local/recovery_drill.py) | [Synthetic checks](docs/shared-history.md#try-the-prototypes), [consolidation](docs/consolidation.md), [recovery drill](docs/recovery-drill.md) |
| Consolidated history | [Viewer](hum_local/consolidated_viewer.py), [encrypted backup](hum_local/encrypted_history.py), [synthetic relay](hum_local/sync_lab.py) | [Local access](docs/windows-quickstart.md#view-a-consolidated-family-database), [restore](docs/encrypted-history.md), [sync lab](docs/sync-lab.md), [process checks](docs/sync-process.md#local-run-first) |
| Family dashboard | [Summaries](hum_local/dashboard.py), [Tk controls](hum_local/dashboard_view.py), [synthetic demo](hum_local/dashboard_demo.py) | [Viewer checks](docs/family-dashboard.md#verification), [two full clients](docs/family-dashboard.md#compare-two-synchronized-clients) |
| Local assignment review | [Review dialog](hum_local/assignment_review.py), [transaction](hum_local/consolidation.py) | [Permissions and correction steps](docs/family-dashboard.md#review-one-session-in-family-coach), [checks](docs/family-dashboard.md#verification) |
| Synthetic journal review | [Two-client UI](hum_local/sync_coach.py), [client status](hum_local/sync_status.py), [conflict driver](hum_local/sync_conflict.py), [lost client](hum_local/sync_loss.py) | [Offline corrections](docs/sync-conflict.md#reproduce-the-automated-trial), [backup and sync checks](docs/sync-status.md#repeat-the-checks), [combined recovery](docs/sync-loss.md#run-it) |
| Separate dashboard and replacement workers | [Reader](hum_local/sync_reader.py), [recovery](hum_local/sync_transfer.py), [driver](hum_local/sync_trial.py) | [Restricted viewer](docs/scoped-dashboard.md#repeat-across-processes-and-computers), [replacement](docs/sync-transfer.md#run-with-invented-data) |
| Coordinator recovery | [Generation](hum_local/sync_generation.py), [process and peer trial](hum_local/sync_coordinator.py) | [Checks and prerequisites](docs/sync-coordinator.md#run-the-trial), [Windows control](docs/coordinator-windows.md) |
| Separate custody | [Workers](hum_local/sync_custodian.py), [recovery trial](hum_local/sync_custody.py) | [Checks](docs/sync-custody.md#run-the-trial), [Windows rollback control](docs/custody-windows.md), [service proposal](docs/household-service.md) |
| Household service prototype | [Authority and publication](hum_local/sync_service.py), [uploads](hum_local/sync_upload.py), [driver](hum_local/sync_service_trial.py) | [Repeat the checks](docs/sync-service.md#repeat-the-checks), [process interruption](tests/test_sync_service_crash.py), [scope and limits](docs/sync-service.md#what-remains-experimental) |
| Loopback HTTP trial | [Gateway and client](hum_local/sync_http.py), [wire](hum_local/sync_http_wire.py), [originals](hum_local/sync_http_objects.py), [driver](hum_local/sync_http_trial.py) | [Run the trial and checks](docs/sync-http.md), [HTTP checks](tests/test_sync_http.py), [Windows queued-view control](docs/fresh-view-windows.md), [Windows recovery control](docs/retained-windows.md) |
| Scoped access and queue recovery | [Relay](hum_local/sync_permissions.py), [profile selection](hum_local/sync_projection.py), [client backup](hum_local/sync_recovery.py) | [Permissions](docs/sync-permissions.md#reproduce-the-test), [replacement client](docs/sync-recovery.md#run-the-drill) |
| iOS app | [CoachModel](ios/HumCoach/CoachModel.swift), [portable backup](ios/HumCoach/PortableHistory.swift), [recovered reports](ios/HumCoach/RecoveredHistoryView.swift) | [Hum Coach](docs/iphone-coach.md). The two history formats have separate import and export paths. |
| Android app and research | [Builder](tools/android-model-lab/build.py), [coach](tools/android-model-lab/CoachActivity.java), [import checks](tools/android-model-lab/CoachArchive.java) | [Standalone preview](docs/android-standalone-coach.md), [diagnostic scorer](docs/android-offline-scorer.md), [independent estimates](docs/independent-zones.md) |

## Component checks

Run `python -m venv .venv` with your chosen interpreter. Choose a new path if that environment already exists. On macOS and Linux, activate it with `. .venv/bin/activate`. On Windows, use PowerShell to run `.\.venv\Scripts\Activate.ps1`. Dependency installation needs network access or a prepared cache.

- **Python** — `python -m pip install .` installs the [base package](pyproject.toml) and Bleak. Run `python -m hum_local demo` for a simulated two-minute motor goal. For targeted tests see the [state inspector example](docs/project-handoff.md#start-issue-3-without-hardware). To run the [full suite](docs/project-handoff.md#reproduce-the-software-checks) without optional skips, use Tk, a display, both extras and the research packages below. The pins describe the test environment. The CLI alone has fewer dependencies.

```sh
python -m pip install '.[ios-backup,recovery-drill]' numpy==2.5.5 scikit-learn==1.8.0 ecdsa
python -m unittest discover -s tests -v
```

On macOS, if assertions compare aliases like `/var/…` and `/private/var/…`, resolve the temporary path for this run.

```sh
TMPDIR="$(cd "${TMPDIR:-/tmp}" && pwd -P)" python -m unittest discover -s tests -v
```

- **Firmware preservation** — From the repository root, run `python -B -S -m unittest tests/test_he1_packages.py` against the published inventories and synthetic files. The [offline verifier guide](docs/firmware-inspection.md#repeat-the-package-checks) covers the optional signature test and authorized private ZIPs. No device or account is needed.
- **Realm** — Install the [pinned native dependency](docs/ios-local-history.md#recover-brushing-history-from-one-backup) in the checkout, then run `npm --prefix tools/ios-realm test` on the Mac. No backup is needed for tests. [Windows](docs/ios-local-history.md#run-from-a-checkout) uses x64 Node even on ARM64. The Python package alone omits this reader. When running recovery outside the checkout, specify `--reader` with the absolute path to the prepared `tools/ios-realm/read.mjs`.
- **Windows** — Follow [bundle build and packaged tests](docs/windows-quickstart.md#build-from-source) in PowerShell. Verify both architectures and record native versus emulated execution. Running tests against checkout code alone does not exercise a ZIP.
- **iOS** — Open [HumCoach.xcodeproj](ios/HumCoach.xcodeproj) on a Mac with Xcode and a compatible iOS simulator runtime. Use the [isolated simulator test command](docs/iphone-coach.md#run-tests). No signing or physical phone is needed.
- **Android** — [Build locally](docs/android-standalone-coach.md#build-from-source) with Python, JDK 21, Android SDK 35 and Build Tools 36.0.0. Installation is separate. [Preview acceptance](docs/android-standalone-coach.md#verify-a-published-apk-in-an-offline-emulator) requires the release APK and fixture, a private matching XAPK and a clean ARM64 guest. A [lab replay](docs/android-offline-scorer.md) exercises another package.

## Protect data and devices

- Preserve original bytes, hashes, source references, units and historical assignments. Verify CRCs and fingerprints where applicable. Report missing values separately from measured zero. A timed prompt, observed motor interval, saved surface measurement and model estimate answer different questions.
- Use invented fixtures in reviews and tests. Treat `private/`, `captures/` and sample output names throughout the guides as placeholders. Substitute paths outside the checkout in a private, unsynced directory. Keep sensitive data there, including names, account output, device IDs, rosters, histories, screenshots, traces, backups, emulator images and credentials. Review filenames and staged content. Ignore rules cannot catch everything.
- For a private check, get the owner's permission and ask them to run the relevant guide locally or provide access to an authorized working copy. They handle passwords, sign-in and verification locally. Share only sanitized results. Identify the required build or fingerprint in the [Android inventory](docs/android-archive-inventory.md) or [iPhone inventory](docs/ios-release-history.md). Use only legitimately available copies. [Acquisition notes](docs/ios-mac-handoff.md#completed-iphone-archive-study) are historical. When an input is unavailable, record the blocked check and use fixtures.
- Leave original installations and saved guests intact. Use disposable, explicitly selected test targets. Obtain separate authorization for physical tests, private recovery, changes to devices or publication. Do not run setup, sync, clock writes, queue reads, erase, firmware operations, signing for distribution or releases during routine checks. Even a [single recording trial](docs/hardware-trial.md) can change the queue and needs an empty spare and disposable data. Local person labels cannot transfer firmware ownership.

## Hand off a change

Include relevant documentation in the same change or PR. Put commands, decisions, reasons, unsuccessful approaches and observations in the affected guide. Cite the tested revision or build, date, platform, fixture or evidence type, result and outstanding limits. Keep old results scoped to their versions. Update the [handoff](docs/project-handoff.md) if status or direction changes and link the issue for acceptance criteria. Note the next check and any dependency. Verify changed links, run safe examples and relevant tests, distinguish inspected commands from executed ones, and review `git diff --check` and the staged diff. [Agent instructions](AGENTS.md) summarize these shared expectations.

### Periodic review

At a milestone, compare local and upstream history, active branches, issues, PRs, checks and [release artifacts](https://github.com/qayshp/hum-local/releases). Trace claims back to source, fixtures and dated observations on each platform. Check links and paths, repeat the safe baseline in a fresh checkout, and distinguish verified downloads, installed versions and runtime tests. Ask a fresh reader to choose a task from the README, find its constraints, reproduce a check and name the next decision. Correct gaps at their source.
