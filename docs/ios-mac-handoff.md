# MacBook handoff for Hum Local

**Colgate's December 11, 2026 US account deadline has passed.** Work from local copies first. The Mac recovery tools extracted brushing records with dates, durations, profile links and surface times from an encrypted Finder backup. Hum Coach displayed the resulting report in an iPhone simulator. The completeness of that backup against the server remains unknown. [Colgate retirement notice](https://shop.colgate.com/pages/colgate-connect-retirement) · [Recovery evidence](ios-local-history.md#what-a-real-backup-yielded) · [Simulator evidence](iphone-coach.md#run-tests)

Use the current `main` branch of [qayshp/hum-local](https://github.com/qayshp/hum-local). Recovery needs a completed backup and the reader dependencies. You can skip the [archive study](#completed-iphone-archive-study) and its Apple Account steps entirely. [Cross-platform handoff](project-handoff.md)

## Preserve an iPhone backup first

**Existing backup or new backup?** Hum Local can check either encrypted or unencrypted backups for Colgate files. Use an existing copy as it is. For a new backup, encryption protects private files and allows Finder to include Health and Activity data. Keep the password somewhere safe. Archive earlier copies before enabling encryption because [Apple says this can overwrite previous backups](https://support.apple.com/en-us/108353). The Colgate reader checks the two app domains. Use a [separate Health export](apple-health.md) to check for brushing intervals.

1. In Finder, select the iPhone that used Colgate Connect. Use **General → Manage Backups** to archive any relevant existing backup before making a new one. If the phone is available, connect it by USB, unlock it, and have the owner respond to any Trust or passcode prompt. Choose **Back up all of the data on your iPhone to this Mac → Back Up Now**. Wait for Finder to show the new last backup date and time. The progress circle beside the phone can advance during sync without confirming backup completion. Use **Manage Backups → Archive** and **Show in Finder** to preserve and locate the completed backup. [Create a Finder backup](https://support.apple.com/en-us/108796) · [Find and archive backups](https://support.apple.com/en-us/108809)
2. Use the single backup folder containing `Manifest.plist` and `Manifest.db`. Finder normally stores it under `~/Library/Application Support/MobileSync/Backup/`. An earlier SSH session received a macOS access denial there. If this recurs, check from the logged-in Mac desktop. In Finder, copy the **entire archived backup folder** to a private local folder the terminal can read. Preserve the original. A denied listing establishes an access problem. Verify whether a backup exists in Finder. A completed Apple Devices backup with a matching manifest layout is a candidate. Windows tests used synthetic backups. Recovery from a real Apple Devices backup remains unverified. [macOS file-access controls](https://support.apple.com/guide/mac-help/control-access-to-files-and-folders-on-mac-mchld5a35146/mac) · [Windows recovery](ios-local-history.md#run-recovery-in-windows)
3. Preserve any screenshots you already have and export Apple Health if brushing events may already be there. Avoid launching, updating or removing Colgate Connect to test access on the only phone with history. The 2.20.0 executable links a local wipe routine whose trigger and effect on an iPhone are unknown. [Retirement evidence](ios-features.md#retirement-and-retrieving-history) · [Check-up screenshots](save-checkup-screens.md) · [Apple Health](apple-health.md)

## Recover and verify brushing rows on macOS

Use an Apple Silicon Mac with Python 3.11 or later and native Node.js. Run from the repository root. Check `python3 --version` first. If it is older than 3.11, use your newer Python executable in the virtual environment command. Replace the two example paths with the actual backup and a private local directory outside the checkout and backup. The Python extra supplies the encrypted-backup reader. Realm JS 20.2.0 is pinned. After installing the dependencies, the recovery runs offline. [Realm setup and recovery evidence](ios-local-history.md#recover-brushing-history-from-one-backup)

```sh
umask 077
backup='/absolute/path/to/the/archived iPhone backup'
private_dir='/absolute/path/to/local Hum history'
mkdir -p "$private_dir"
python3 -m venv "$private_dir/venv"
. "$private_dir/venv/bin/activate"
python -m pip install '.[ios-backup]'
npm --prefix tools/ios-realm ci --ignore-scripts
(cd tools/ios-realm/node_modules/realm && ../.bin/prebuild-install --runtime napi)
python -m hum_local.ios_recover "$backup" "$private_dir/recovery-1" \
  --reader "$PWD/tools/ios-realm/read.mjs"
```

Choose a new directory on a private local volume that supports hard links. On macOS the [output writer](../hum_local/ios_backup.py) uses a hard link to avoid overwriting existing files. If a transfer drive lacks that capability, create the exports locally first. Enter an encrypted archive's existing password at the hidden terminal prompt. The reader searches the verified `AppDomain-com.colgate.hum` and `AppDomainGroup-group.com.colgate.hum` backup domains for recognized database filenames. It checks the Realm header and inspects copies for `KLBrushing`, leaving the backup intact. [Domain, schema and recovery evidence](ios-local-history.md)

| Outcome | Next check |
| --- | --- |
| `recovered` | Keep `iphone-brushings.jsonl` and `iphone-profile-evidence.json` privately. Check the selected database, row count, dates, durations and parsed surface data. Compare a few rows with known stock-app check-ups. Review profile links before assigning sessions. |
| `ambiguous` | Rerun with `--realm DOMAIN 'APP_RELATIVE_PATH'` and a separate new output directory for each populated candidate. Compare dates and overlaps before combining them. |
| `no_recoverable_brushings` | Review candidate statuses. The lower-level backup inspector can also show domain file counts. Missing payloads, unreadable candidates, and readable Realm tables with zero brushings call for different follow-ups. This result describes the current search. Try another archived backup if available. |
| Older Realm format | Retry with `--upgrade-copy`. The reader upgrades a disposable copy and retains the original. |
| Backup or password unavailable | Preserve the existing archive and use the other sources below while the owner locates the backup or enters its password locally. |

For diagnosis, [the lower-level backup inspector](ios-local-history.md#find-and-copy-one-database-candidate-manually) lists or copies candidates and takes `--encrypted` for encrypted backups. The [Realm reader](ios-local-history.md#inspect-or-export-brushing-rows) can report the schema of a copied database. After successful recovery, make a private report for Hum Coach. The Windows history viewer can open the brushing JSON Lines file directly. [Import the report through Files](iphone-coach.md#view-recovered-colgate-history)

```sh
python -m hum_local.ios_history_report \
  "$private_dir/recovery-1/iphone-brushings.jsonl" \
  "$private_dir/recovered-colgate-history.json"
```

The command above leaves people unassigned. To label them, first [check the profile links](ios-local-history.md#review-profile-links-before-assigning-history) and create a [private roster](ios-local-history.md#combine-iphone-rows-with-local-brush-history). Use `--roster "$private_dir/family-roster.json"` and a new output filename. In the roster, use the export path relative to that roster, such as `recovery-1/iphone-brushings.jsonl`. Reimporting the report from the same source refreshes the assignments in Hum Coach.

For activity labels, check the original JSON Lines export for `game` before repeating recovery. The [activity code guide](ios-local-history.md#activity-codes) explains how to handle older exports without double-counting sessions. The [guided and offline comparison](family-dashboard.md#compare-guided-and-offline-brushing) is available in the current desktop dashboard. Hum Coach for iPhone filters the report by person.

## Other sources and what they preserve

| Source | What it can preserve |
| --- | --- |
| Another archived Finder or Apple Devices backup | Older or missing Colgate rows, if present. Keep each backup's provenance. |
| [Saved check-up screenshots](save-checkup-screens.md) | Session details and surface feedback visible at capture time. |
| [Apple Health export](apple-health.md) | Previously shared brushing intervals, source app and any available raw metadata. Family attribution and per-surface coverage remain unverified. |
| [Weekly results emails](export-fields.md#recover-weekly-summaries-from-email) | Period-level averages and frequency. The separate personal-data PDFs tested contained account and profile details only. |
| [A preserved Android guest](export-fields.md#offline-restore-on-the-mac) | A copy of the named 2.17.0 checkpoint restored the cached Journal offline. Stock Android blocked direct access to the private databases. |
| [A saved Watch store](ios-local-history.md#apple-watch-brushing-history-in-core-data) | Another local schema if a compatible SQLite store was preserved. Inclusion in a computer backup and coverage interpretation remain unverified. |
| [Pending Hum recordings](../README.md#read-stored-brushings) | [Windows recovered one distinct file](android-ble.md#physical-he1-transfer-on-windows) from a queue of four. Leave valuable queues alone. Successive access and the iPhone client still need controlled tests. |

Keep backups, credentials, Realm files, exports, screenshots, simulator data and identifiers outside Git. Share only sanitized technical findings, such as whether a database could be read and which fields were present. Distinguish real results from synthetic tests and access failures. [Share results through GitHub](project-handoff.md#coordinate-work-across-computers)

## After the backup work

- Verify the [exact signed Android preview](android-standalone-coach.md#verify-a-published-apk-in-an-offline-emulator) on an Apple Silicon ARM64 Android emulator. Earlier builds verified offline scoring and synthetic Bluetooth. The published APK passed signature and package checks. Its behavior in that emulator remains untested.
- Start with the [brush setup guide](brush-setup.md). Check [serial and profile evidence](bluetooth.md#compare-a-handle-with-saved-iphone-history) before matching saved history. [iPhone motion capture](iphone-coach.md#record-a-motion-trial), the [combined live and stored trial](hardware-trial.md), [successive file access](https://github.com/qayshp/hum-local/issues/11) and field accuracy need separate verification.

## Completed iPhone archive study

The collection contains **71 licensed iPhone deliveries across 62 distinct versions**. Use the existing collection for further inspection. The [iPhone release history](ios-release-history.md) records the evidence for Bluetooth, stored brushing and games. The remaining steps document the original acquisition and inspection. Delivery may no longer be available. None of these steps is required for backup recovery.

### Initial acquisition outcome

The iPhone bundle is `com.colgate.hum`, App Store ID `1505852279`. The US App Store served all three requested iPhone archives on December 2, 2026. The [release inventory](ios.md) gives package fingerprints, native framework observations and remaining device experiments. Apple controls build download availability separately from Colgate account access. The December 2 results establish availability only for that license at that time. [US listing and release dates](ios-release-history.md#us-listing-and-release-dates)

| iOS release | Verified external version ID | Inspected build |
| --- | --- | --- |
| 2.20.0 | `895532701` | `69065` |
| 2.19.0 | `885036863` | `68434` |
| 2.18.2 | `877873787` | `67659` |

The initial SSH check found no usable ipatool account and no connected Configurator device. After interactive sign-in on the Mac, authenticated lookups and downloads succeeded with the existing App Store license. All three archives are held locally. Start with the existing files for further inspection.

### Reproduce the acquisition

1. Clone or update this repository on the Mac. Create a separate local directory for IPAs and tool output. The original run used a temporary copy of `ipatool` 2.8.1. If acquisition is necessary, use a verified copy of that upstream release. Check its archive against the publisher's SHA-256 checksum. [ipatool 2.8.1 downloads](https://github.com/majd/ipatool/releases/tag/v2.8.1)
2. ipatool is a third-party client. In 2.8.1 its sign-in code stores the submitted password and Apple’s token in the local account keychain item. [Credential handling](https://github.com/majd/ipatool/blob/v2.8.1/pkg/appstore/appstore_login.go) · [Local credential removal](https://github.com/majd/ipatool/blob/v2.8.1/pkg/appstore/appstore_revoke.go)

   Check `ipatool auth info` privately as the logged-in Mac user. If a usable account is absent, pause at `ipatool auth login` and have the owner enter credentials and the verification code in the Mac terminal. Have the owner confirm when the command has finished. Capture only the resulting session status in the work notes. [ipatool sign-in implementation](https://github.com/majd/ipatool/blob/v2.8.1/cmd/auth.go)
3. Verify the 2.20.0 candidate using version metadata, then download it to the local archive directory. List the available builds and resolve the earlier targets by their marketing versions before downloading. Use the iPhone platform and the account's existing license throughout. Keep raw App Store responses in the local work directory. [Apple's prior-version availability controls](https://developer.apple.com/help/app-store-connect/manage-your-apps-availability/make-a-version-unavailable-for-download/)

```sh
# Use a path to the verified binary here if ipatool is outside PATH.
: "${IPA_DIR:?Set IPA_DIR to your local archive directory}"
ipatool get-version-metadata -b com.colgate.hum --platform iphone --external-version-id 895532701
ipatool download -b com.colgate.hum --platform iphone --external-version-id 895532701 -o "$IPA_DIR/ColgateConnect-2.20.0.ipa"
ipatool list-versions -b com.colgate.hum --platform iphone

# In this run, these two entries from that list matched the requested versions.
ipatool get-version-metadata -b com.colgate.hum --platform iphone --external-version-id 885036863
ipatool download -b com.colgate.hum --platform iphone --external-version-id 885036863 -o "$IPA_DIR/ColgateConnect-2.19.0.ipa"
ipatool get-version-metadata -b com.colgate.hum --platform iphone --external-version-id 877873787
ipatool download -b com.colgate.hum --platform iphone --external-version-id 877873787 -o "$IPA_DIR/ColgateConnect-2.18.2.ipa"
```

Set `IPA_DIR` to the separate, existing local archive directory before running the download. Confirm the marketing version inside each resulting file. If a target version is unavailable to this account, record which lookup or download established that and continue with the accessible versions. The owner can also provide any existing authorized iPhone IPA for the same inventory workflow. Apple Configurator's documented personal-account flow adds an app to an attached device. The preferred workflow here is archive-only and leaves the installed iPhone app in place. [Apple Configurator workflow](https://support.apple.com/en-by/guide/apple-configurator-mac/cad4cd08c03/2.21/mac/15.7)

### Inspect and compare

1. Run the checked-in inventory tool from the repo root for each real IPA. Report the acquisition date, App Store platform and storefront, external version ID, bundle ID, marketing version, build number, minimum iOS version, archive byte count and SHA-256. Identify the SHA-256 as a fingerprint of the locally obtained archive. The tool also lists Bluetooth and Health usage keys, background modes and candidate bundled frameworks, extensions and models. [Inventory tool](../tools/inspect_ios_ipa.py)

   ```sh
   python3 tools/inspect_ios_ipa.py "$IPA_DIR/ColgateConnect-2.20.0.ipa"
   ```

2. In a private scratch directory, inspect the main Mach-O and relevant bundled frameworks. Identify an executable using its bundle's `CFBundleExecutable`. Use `xcrun lipo -archs "$EXECUTABLE"` and `xcrun otool -arch all -l "$EXECUTABLE"` to record architectures and the presence and values of `LC_ENCRYPTION_INFO` or `LC_ENCRYPTION_INFO_64`. Use ordinary readable metadata, resources, and legitimately inspectable code. If encryption limits a component, report the flag and which questions remain open from that component. A framework name or usage key alone supplies an inventory lead.
3. Compare the observable iOS evidence with the Android notes. Prioritize whether iOS exposes the same Bluetooth GATT services, how it retrieves queued brushing sessions, and where live or historical zone data is computed. For each finding, give the build and the file, symbol, or documented behavior that supports it. If stronger evidence requires runtime observation on the owner’s iPhone and a known brush, record the specific experiment it would take.

### Record new archive findings

Add new verified findings to the [iOS evidence](ios.md) or [archive inventory](ios-release-history.md). Include the build, reproducible command, fingerprint and observation for each binary-level claim. Keep IPAs, store receipts, account responses, credentials, private paths and family data in local records. [Share results through GitHub](project-handoff.md#coordinate-work-across-computers)
