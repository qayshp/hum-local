# Recovering brushing records from a local iPhone backup

**Start with an archived computer backup.** Colgate's US account deadline of December 11, 2026 has passed. You can [check a completed backup offline](#recover-brushing-history-from-one-backup) without opening Colgate Connect or signing in. Preserve older backups before making another one. If you only have the phone, back it up before opening, updating or removing the app. The iPhone 2.20.0 executable references a local wipe routine. Its trigger and impact on a real iPhone remain unknown. [Retirement evidence](ios-features.md#retirement-and-retrieving-history) · [Mac steps](ios-mac-handoff.md#preserve-an-iphone-backup-first)

## What a real backup yielded

On a Mac, the recovery tools found a populated `KLBrushing` table in one encrypted Finder backup and left the original backup intact. Every recovered session had a duration and a profile link. All but one had times for all 16 surfaces. The remaining session lacked a surface payload, so its surface times are unknown. This result leaves open how much history the server held, what other backups contain and whether the app retains the same files after a retirement screen.

Every [Android Journal check-up](export-fields.md#history-observed-in-the-mac-guest) in the saved sample matched an iPhone row by timestamp, and raw `duration` matched the displayed seconds in each case. The sample covered one profile. It supplied no independent total for the account. The stored `checkupAverage` did not consistently reproduce the displayed coverage percentage. The export retains both original duration fields. The desktop [duration check](family-dashboard.md#check-reported-duration) interprets `duration` as reported seconds and keeps the explicitly named `durationMs` separate. [View the exported measurements in Hum Coach](iphone-coach.md#view-recovered-colgate-history)

In a December 26, 2026 check, the named report matched its upstream JSON Lines digest. Comparing each Realm row's original duration, creation and end fields with the report ruled out a conversion error in that export step. Most creation-to-end intervals equaled the reported seconds exactly. The exceptions included a consecutive run of identical timestamps with positive measurements and a separate group with longer intervals. The cause of either pattern is unconfirmed.

To reproduce the check privately, use the original export that matches the report digest. Sort by creation time, compare the timestamp intervals, and check the [version 1 surface passes](export-fields.md#interpreting-surface-times) independently. In the identical-timestamp run, the largest `pass_datetime + effective_time` across surfaces, divided by ten, was either the reported seconds or half a second later. This supports a real interval despite the identical dates. Some other records had different offsets. The last pass is a cross-check, not a general duration formula. Neither the source versions responsible nor the physical motor intervals were independently established.

When the timestamp interval exceeded reported duration by more than a second, the final pass usually ended closer to the reported value. The one-second group had mixed results. Compare the absolute differences against both values separately. Neither result proves what the person or brush was doing during the gap.

The [archived Android 2.27.0 build](android-archive-inventory.md) supplies a useful comparison. The offline reader in `yt0.t` gets a timestamp in seconds and a separate duration in milliseconds from `ProcessedBrushing16`. The supervised path in `oe0.c.H` also takes a checkup date and duration separately. The Android history model accepts whole seconds. Discarding a fractional second during that conversion alone cannot explain a gap of several seconds. These paths do not establish how iOS handles pauses or writes the two timestamps.

## Activity codes

An additional private check on December 26, 2026 verified the original Realm digest, matched every stored brushing key to the earlier recovery and found both `game` (text) and `isRemoteBrushing` (boolean). The latter spanned multiple activities. It cannot identify offline or guided sessions. No per-session app version was available in that table.

The iPhone WebServices framework names offline, Coach Plus, GoPirate and other activity constants and exposes `KLBrushing.game`. The [archived Android 2.27.0](android-archive-inventory.md) code maps the short identifiers in `ug0.k` through `ge0.d.a`. The offline and guided writers in `rm0.q.h` and `oe0.c.H` provide independent examples. The [dashboard](family-dashboard.md#compare-guided-and-offline-brushing) interprets `of` as offline, `co` and `co+` as guided, `sm` as brushing test, and `gp`, `ra`, `ar` and `mk` as GoPirate, Rabbids, Archaeology and Magik. These are cross-platform interpretations. Unverified aliases such as `mti` stay under Other with the code visible.

The current Realm reader includes the original `game` string when available. The timeline column is `ios_activity_code` and the recovered v1 report can carry `activity_code`. A valid code starts with an ASCII letter or digit and may contain up to 39 more letters, digits or `+._-` characters. Update strict desktop readers before importing reports with this optional field. A missing field in an older report cannot be inferred from dates or coverage.

For an older recovery, keep the original files. If the JSON Lines source already contains `game`, regenerate a report from those exact bytes. Otherwise repeat the recovery to a new location with the current reader. **A new JSON Lines export can change the upstream fingerprint.** Preview it in a separate empty database to avoid counting the same history twice. The private verification used a distinct read-only copy, supplementing only the verified original rows after checking both source fingerprints and matching the complete set of unique brushing keys. Row numbers alone cannot link separate exports.

The archived phone `WebServicesSDK` in 2.5.0, 2.6.1 and 2.7.2 exposes a single `date` on `KLBrushing`. The 2.8.0 build exposes `createdByUserAt`, `endDate` and a combined date setter. This is separate from the [Watch schema](ios-features.md#how-the-phone-and-watch-represent-a-brushing). Historical conversions and sync behavior remain unverified. The [US publication dates](../evidence/ios-us-catalog.json) cannot establish which app version saved a particular session.

## What the archived app establishes

The signed 2.18.2, 2.19.0, and 2.20.0 WebServices binaries contain the same brushing selectors and Swift exports. The demangled functions include `KLBrushing.brushings(for:before:in:)`, `KLBrushing.brushing(identifier:in:)`, and `KLBrushing.lastBrushing(game:realm:)`. The 2.20.0 `_OBJC_CLASS_$_KLBrushing` superclass fixup binds to Realm's `RLMObject`. Readable accessors include `createdByUserAt`, `assignedDate`, `endDate`, `profileObjectId`, `duration`, `jsonData`, and `checkupData`. The presence of `+[KLBrushing ignoredProperties]` also shows why an accessor alone cannot establish which fields are persisted. The reader checks the actual table schema before projecting any fields. [Archive inventory](ios-release-history.md)

The phone symbols include `setCreatedByUserAt:endDate:timeZoneOffset:` and a separate `KLAssignableDate` class with `year`, `month`, and `day` accessors. The Watch's separate schema defines `assignedDate` as a link to those three calendar components and declares `createdByUserAt` and `endDate` as dates. The phone profile also has separate local `key` and remote `remoteObjectId` accessors. [Check how profiles link to brushings in your export](#review-profile-links-before-assigning-history) · [Watch schema by build](ios-features.md#how-the-phone-and-watch-represent-a-brushing)

The embedded code-signature entitlements of all 71 authorized iPhone archives were readable. The main executable in all 63 deliveries from 1.4 through 2.20.0 declares the sole `com.apple.security.application-groups` entry `group.com.colgate.hum`. The eight earlier deliveries through 1.3.1 have no app-group entry. None of the 61 archived Watch extensions declares an app group. The ordinary iPhone app container and the declared iPhone group are both candidates for finding local Colgate data in a backup. The entitlement grants access to the shared container. Use the recovery output to identify the domain and file that actually contain brushings for your backup. [Apple's App Groups entitlement](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.application-groups) · [Per-archive evidence](../evidence/ios-app-groups.tsv) · [Archive inventory](ios-release-history.md)

The survey read the XML entitlement slot from `LC_CODE_SIGNATURE` in each executable's Mach-O slices. All slices of each executable agreed. In the table, `-` means the entitlement has no app-group entry and `absent` means the archive has no Watch extension. The group entry in 2.18.2 (67659), 2.19.0 (68434), and 2.20.0 (69065) also appeared when read with macOS `codesign -d --entitlements - --xml` on the archived `Payload/Colgate.app/Colgate` executable. [Build fingerprints](ios.md#release-inventory)

## Recover brushing history from one backup

Use the specific folder of a completed computer backup of your iPhone. On a Mac, select your iPhone in Finder and open **General → Manage Backups**. Right-click the completed backup and choose **Archive** to keep later backups from replacing it. Use **Show in Finder** to locate its folder. You can also browse `~/Library/Application Support/MobileSync/Backup/`. On Windows, Apple Devices offers **Manage Backups** and **Show in Explorer**. To create a backup on Windows, use **General → Back Up Now** with the iPhone connected. Use the backup with its existing encryption setting. [Apple's backup locations and archive instructions](https://support.apple.com/en-us/108809) · [Apple Devices backup steps](https://support.apple.com/en-us/108967)

On an Apple Silicon Mac with Python 3.11 or later and native Node.js, prepare the pinned Realm JS 20.2.0 dependency from the repository checkout. The [complete Mac example](ios-mac-handoff.md#recover-and-verify-brushing-rows-on-macos) sets up a Python environment, the encrypted-backup reader and a private output folder. After setup, recovery can run offline. [Realm JS release and supported platforms](https://github.com/realm/realm-js/releases/tag/v20.2.0) · [Realm JS read-only configuration](https://github.com/realm/realm-js/blob/v20.2.0/packages/realm/src/Realm.ts#L389-L443)

```sh
npm --prefix tools/ios-realm ci --ignore-scripts
(cd tools/ios-realm/node_modules/realm && ../.bin/prebuild-install --runtime napi)
```

For an encrypted backup, also install the Python extra with `python -m pip install '.[ios-backup]'`. Run the recovery in a local terminal. It checks the backup's encryption setting and prompts once for the existing password using hidden input. Here and below, replace `private/` with an existing private folder outside the checkout and backup. Choose a new name for the output subfolder.

```sh
python -m hum_local.ios_recover '/path/to/completed iPhone backup' private/iphone-history
```

The command looks in the two verified Colgate domains and opens disposable copies of Realm candidates to check for `KLBrushing`. It reports the original candidate paths, whether they could be read, and the number of brushings where available. Profile-only databases and empty brushing tables are skipped. Byte-identical copies count once. If exactly one distinct readable database contains brushings, the new folder receives `iphone-brushings.jsonl` and `iphone-profile-evidence.json`. Review the candidate statuses for unavailable or unreadable files, then check profile evidence before assigning sessions to people.

If several different databases contain brushing rows, the command reports the ambiguity and keeps the output path free for a new run. Review the reported domain and app path, then pass them with `--realm DOMAIN APP_PATH`. Recover distinct databases into separate folders to preserve their provenance. Use `--upgrade-copy` when an older Realm format requires an upgrade on a disposable copy. [Review profile links](#review-profile-links-before-assigning-history)

Open `iphone-brushings.jsonl` in **History.cmd → Open source → iPhone Realm export**, or include it in the [family timeline](#combine-iphone-rows-with-local-brush-history). To view these sessions in Hum Coach, make a recovery report and import it on the iPhone. Both recovery files can contain family information. Keep them in a private folder. [View recovered Colgate history on the iPhone](iphone-coach.md#view-recovered-colgate-history)

On the MacBook, the command recovered both files from unencrypted and encrypted synthetic backups containing native Realm databases. The encrypted run used one hidden password prompt. A synthetic version-23 Realm opened with `--upgrade-copy`. Distinct populated databases triggered an ambiguity report, and an explicit selection exported the chosen database. Every input file and directory entry matched the originals after recovery.

### Run recovery in Windows

In Apple Devices, archive any relevant existing backup under **Manage Backups** first. To make a new one, connect and unlock the iPhone that used Colgate Connect. Select that iPhone, open **General**, choose the computer backup option, and click **Back Up Now**. Wait for the new backup time to appear. Use **Manage Backups** to archive the completed backup, then open **Show in Explorer** and note the backup folder path. Keep an existing encryption setting. An encrypted backup requires its original password, entered locally when prompted. [Apple's Windows backup steps](https://support.apple.com/en-us/108967) · [Find and archive a backup](https://support.apple.com/en-us/108809)

Extract the Windows bundle whose filename ends in `-iphone-recovery.zip`. Open **iPhone Recovery.cmd**, choose a completed Apple Devices or iTunes backup, then choose a private local destination that supports hard links, such as an NTFS folder. The [recovery tool](../hum_local/ios_recover.py) stages files there and the [Realm reader](../tools/ios-realm/read.mjs) uses hard links to publish the exports. You can copy the completed exports elsewhere. [Windows downloads](https://github.com/qayshp/hum-local/releases)

The [backup picker](../hum_local/ios_recovery_window.py) checks immediate subfolders of `%USERPROFILE%\Apple\MobileSync\Backup` and `%APPDATA%\Apple Computer\MobileSync\Backup` for both `Manifest.plist` and `Manifest.db`. It skips inaccessible folders and sorts by the modification time of `Manifest.db`. Confirm the last successful backup time in Apple Devices. If the list is empty or an archived copy is elsewhere, use **Choose folder…** and select the folder containing those two files.

Select **Recover brushing records**. Enter the existing backup password if the backup is encrypted. Choose a database if the app finds multiple populated candidates. If an older database cannot be opened, retry with the option to upgrade a temporary copy. The tool creates a new `Colgate iPhone history` folder inside the destination you chose and writes the brushing and profile exports there. Use **View recovered brushings** to open the results on Windows, or **Save report for iPhone** to prepare a file for Hum Coach. [Open the report in Hum Coach](iphone-coach.md#view-recovered-colgate-history)

**Save report for iPhone** preserves the stored profile IDs and leaves people unassigned. A roster selected in the history viewer applies only there. To include names, [check the profile links](#review-profile-links-before-assigning-history), [map the exact export in a private roster](#combine-iphone-rows-with-local-brush-history), then run this from the extracted bundle with your own paths and a new report filename.

```powershell
.\runtime\python.exe -I -X utf8 -m hum_local.ios_history_report "C:\private\iphone-brushings.jsonl" "C:\private\family-report.json" --roster "C:\private\family-roster.json"
```

The bundle includes its own Python, x64 Node.js, Realm reader, and encrypted-backup reader. Recovery runs locally using the existing backup. Keep the two exported files in a local folder you use for private records.

Both portable builds passed the same window-level checks from freshly extracted ZIPs on a Windows ARM64 host. Encrypted and unencrypted synthetic backups produced the expected exports. Cancelling a password prompt or entering an incorrect password left the destination empty. The ARM64 build also recovered an older Realm after a temporary upgrade and recovered the selected database when two different populated candidates were present. Checksums of the synthetic input backups stayed the same.

In a freshly extracted ARM64 build, **Save report for iPhone** produced the same report bytes as the command line for both encrypted and unencrypted synthetic backups. It preserved 15 measured surfaces, including a recorded zero, and left the missing surface unavailable. The original backup files and previously saved report stayed intact during the retry checks.

#### Run from a checkout

The same reader runs on Windows with x64 Node.js and the Windows x64 build of Realm JS. On Windows ARM64, use the x64 Node.js executable through Windows emulation. Use Python 3.11 or later for the backup command. Python can run natively. [Node.js Windows x64 archive](https://nodejs.org/en/download/archive/v24.18.0) · [Realm JS 20.2.0](https://github.com/realm/realm-js/releases/tag/v20.2.0)

Extract the x64 ZIP anywhere you can read. In PowerShell at the repository root, set `$nodeDir` to the extracted folder. Run the npm commands with that copy of Node.js so the Realm binary matches it.

```powershell
$nodeDir = 'C:\path\to\node-v24.18.0-win-x64'
$node = Join-Path $nodeDir 'node.exe'
$npm = Join-Path $nodeDir 'node_modules/npm/bin/npm-cli.js'
& $node $npm --prefix tools/ios-realm ci --ignore-scripts
Push-Location 'tools/ios-realm/node_modules/realm'
try {
    & $node '../prebuild-install/bin.js' --runtime napi
} finally {
    Pop-Location
}
```

For synthetic tests in the same PowerShell session, use `& $node --test tools/ios-realm/read.test.mjs tools/ios-realm/profile-report.test.mjs` from the repository root. Substitute `& $node` for bare `node` in the manual examples below so they also use the x64 runtime.

Use `python -m pip install '.[ios-backup]'` for an encrypted backup. In the next command, replace both example paths. Choose a new output folder whose parent already exists.

```powershell
python -m hum_local.ios_recover 'C:\path\to\completed iPhone backup' 'C:\private\iphone-history' --node $node
```

On Windows ARM64, this ran with x64 Node.js 24.18.0 and recovered the expected sessions and profile evidence from encrypted and unencrypted synthetic format-24 backups. It also recovered a format-23 session using `--upgrade-copy`. The encrypted run used one hidden password prompt. The source backup files and directory inventories matched before and after, and recovered version-1 surface measurements were readable by Hum Local. The [real backup recovery](#what-a-real-backup-yielded) was on macOS. [Node.js release checksums](https://nodejs.org/dist/v24.18.0/SHASUMS256.txt)

#### Build the portable recovery bundle

Follow the [PowerShell build instructions](windows-quickstart.md#build-from-source) and add `-WithIphoneRecovery`. Use `arm64` for Windows on ARM and `amd64` for Intel or AMD x64 Windows. Both builds use the verified x64 Realm reader. The build checks the runtime archives, the native Realm addon, and the Python wheel hashes. It installs the JavaScript dependencies from the checked-in lock file with installation scripts disabled. Package setup downloads those dependencies as needed. The extracted app runs offline. [Bundle builder](../tools/build_windows_bundle.ps1) · [Backup dependency hashes](../tools/windows-iphone-recovery-dependencies.txt)

```powershell
.\tools\build_windows_bundle.ps1 -Architecture arm64 -WithIphoneRecovery -OutputDirectory .\dist -WorkDirectory .\build-iphone-recovery
```

## Find and copy one database candidate manually

### Unencrypted backup

For an unencrypted backup, run the inspector with its folder path.

```sh
python -m hum_local.ios_backup PATH_TO_ONE_BACKUP
```

The command queries two exact backup domains, `AppDomain-com.colgate.hum` and `AppDomainGroup-group.com.colgate.hum`. It returns each domain's indexed file count and each database candidate's domain, path, length, and short file-header signature. A Realm signature identifies a file format. It supplies no evidence that a particular file contains a brushing table. A file may be absent from the backup, stored under another app domain, or use an unexpected filename. The command reads the completed manifest in immutable SQLite mode. It skips backup settings, Health records, and all other app domains. [Manifest layout and group domain names](https://github.com/slammingprogramming/iOS-backup-explorer/blob/main/docs/HOW_BACKUPS_WORK.md) · [Realm header validation in source](https://github.com/realm/realm-core/blob/master/src/realm/alloc_slab.cpp)

Choose an entry whose `header_signature` was `Realm`. Substitute its exact `domain` and `app_path` below. Create the private output folder first and use a new output filename. The command copies one database to a location outside the backup and keeps the original manifest and payload intact.

```sh
python -m hum_local.ios_backup PATH_TO_ONE_BACKUP \
  --copy-realm AppDomain-com.colgate.hum 'Library/Application Support/example.realm' \
  --out private/colgate.realm
```

### Encrypted backup

From the repository root, install the optional `ios-backup` extra. It pins `iphone-backup-decrypt` to version 0.12.0 for local encrypted backups made with iOS 13 or later. Run the inspection in a local terminal and enter the existing password when prompted. The terminal hides what you type. [Pinned decryption package](https://pypi.org/project/iphone-backup-decrypt/0.12.0/) · [Apple's backup password guidance](https://support.apple.com/en-is/108313)

```sh
python -m pip install '.[ios-backup]'
python -m hum_local.ios_backup PATH_TO_ONE_BACKUP --encrypted
```

The inspection reads a private temporary copy of the decrypted manifest and lists database candidates in `AppDomain-com.colgate.hum` and `AppDomainGroup-group.com.colgate.hum`. Pick one candidate by its exact `domain` and `app_path`. Create the private output directory first and choose a new filename outside the backup.

```sh
python -m hum_local.ios_backup PATH_TO_ONE_BACKUP --encrypted \
  --copy-realm AppDomain-com.colgate.hum 'Library/Application Support/example.realm' \
  --out private/colgate.realm
```

The copy command decrypts only the selected payload into private staging and checks its Realm header before publishing the output file. The original backup stays intact. The header identifies the format. The next step checks for brushing rows.

## Inspect or export brushing rows

To inspect a Realm copy directly, use the pinned dependency setup in [Recover brushing history from one backup](#recover-brushing-history-from-one-backup) and run this command from the repository root.

```sh
node tools/ios-realm/read.mjs private/colgate.realm
```

With no output option, the reader reports the `KLBrushing` field names and types, row count, file format, and source hash. If the reader reports that an older file format requires an upgrade, add `--upgrade-copy`. It upgrades a disposable copy, opens it read-only, and removes the temporary copy when finished. The supplied Realm file stays intact. Encrypted or incompatible files may still fail to open.

```sh
node tools/ios-realm/read.mjs private/colgate.realm --out private/iphone-brushings.jsonl
node tools/ios-realm/read.mjs private/colgate.realm --row 1 --out private/iphone-session-1.jsonl
python -m hum_local.surfaces private/iphone-session-1.jsonl
```

The export contains one JSON line per brushing with the present, supported accessor fields. Dates retain their original field names. An `assignedDate` that points to `KLAssignableDate` becomes a calendar date such as `2026-12-03`, with no time or zone. The export preserves both `duration` and `durationMs` if the database has them, and leaves the units of `duration` open. Binary data is represented as base64. Unhandled field types appear as field names in the `unsupported_fields` summary. Row numbers identify positions within this export. The data may include profile and brush identifiers and should stay in a private directory. The link between `profileObjectId` and the IDs in the emailed PDF is unverified, so the reader leaves the original ID fields as stored.

The surface reader preserves explicit measurements from a supported version-1 `kmlJson` or `jsonData` payload, including when some surfaces are missing. Its optional `--checkup` calculation requires all 16 zones and applies the verified Android default formula. The original iPhone scoring rule remains unverified. [Native score and time units](native-coverage.md)

If the terminal cannot read the standard backup folder, check **Manage Backups** in Finder and copy the entire archived backup to a private, readable location. A file-access error tells you nothing about whether Colgate rows are present. Other saved sources include [account PDFs for profile details](export-fields.md#what-the-emailed-request-returned) and [Apple Health exports for intervals](apple-health.md).

## Review profile links before assigning history

The signed iPhone releases 2.18.2, 2.19.0, and 2.20.0 expose `KLProfile.key`, `remoteObjectId`, `firstName`, and `lastName`. The first archived build 1.0.2 already exposes these four getters. In 2.20.0 both `KLProfile` and `KLBrushing` inherit Realm's `RLMObject`. Treat the numeric IDs in an account PDF as leads. The direct relationships in the recovered database provided the evidence in our test. We did not rely on the PDF to assign people. The report checks the runtime schema of the recovered file for the stored fields and relationships. [iPhone release inventory](ios-release-history.md) · [Account export](export-fields.md#what-the-emailed-request-returned)

```sh
node tools/ios-realm/read.mjs private/colgate.realm --profile-report private/iphone-profile-evidence.json
```

The JSON includes the source hash and available profile keys, remote IDs, and names. The terminal prints counts and schema information. Keep the report in the private directory.

- `brushing_profiles` groups rows by stored `profileObjectId` and its type. Text, numeric IDs, BSON ObjectIds, and BSON UUIDs form separate groups. BSON values have a `profile_object_id_type` marker on the group and a `field_types` entry on the matching profile row. Rows with a missing or unsupported ID appear under `null`.
- `links` counts distinct sessions with a stored Realm link for each profile and field. Links can point from a brushing to a profile or from a profile to its brushings. Use the field name and count to see which links exist and how many rows they cover. [Realm relationship schema](https://github.com/realm/realm-js/blob/v20.2.0/packages/realm/src/schema/types.ts#L1490-L1536) · [Realm backlink lookup](https://github.com/realm/realm-js/blob/v20.2.0/packages/realm/src/Object.ts)
- `candidates` lists profiles with a `key` or `remoteObjectId` of the same type and exported value. Check direct links or independently confirmed sessions before assigning the ID in the roster. A roster entry applies to every row with the same typed ID in the selected export. Leave that mapping out if the evidence points to different profiles or the ID is `null`.

In the real Finder backup, `KLProfile.allBrushings` linked each session to a single profile. In every case, that profile's integer `remoteObjectId` also matched the brushing's `profileObjectId`. This was the basis for assigning people in that export. Synthetic Mac tests covered both directions of stored links, duplicate candidate IDs and conflicting links. Repeat the check for each backup, especially if people shared or exchanged handles. A brush's current owner alone cannot establish who used it in the past.

A [December 25 comparison with physical HE1 handles](bluetooth.md#compare-a-handle-with-saved-iphone-history) matched three serials in this export. On the one handle checked for a profile match, getter `32` agreed with the saved remote profile ID for that serial. Use this as corroboration when reviewing a roster. Keep the original database links even if the current assignment changes.

## Combine iPhone rows with local brush history

From a [current checkout](../README.md#python-quick-start), combine local brush captures and one or more Realm exports. Omit `captures` when you only have app exports. Choose a new filename in an existing private folder. `--output` writes UTF-8 and refuses to replace an existing file. The CSV contains household brushing times and app profile IDs. For Windows preview 2, follow the [packaged export steps](windows-quickstart.md#capture-and-export-from-powershell).

```sh
python -m hum_local.timeline captures --roster private/family-roster.json \
  --ios-realm private/iphone-brushings.jsonl --output private/iphone-timeline.csv
```

Each iPhone row keeps the export filename, JSON line number, Realm row number, and stored `profileObjectId`. The `ios_created_by_user_at`, `ios_assigned_date`, and `ios_end_date` columns keep the values from the Realm export. The timeline uses the first date and time with an explicit offset in that order to place the row chronologically. Rows with only a calendar day or without a date and time appear at the end. `start_utc` and `active_seconds` are blank for iPhone Realm rows because the saved fields have yet to be compared with a physical brushing. `ios_duration_ms` uses the explicitly named `durationMs` field when it contains a nonnegative number. `ios_reported_duration` and `ios_reported_timestamp` preserve the separate stored values with their units unspecified.

`ios_coverage_status` shows `decoded` for a supported payload, `unsupported` when a stored payload could not be decoded, and `absent` when both payload fields are missing or null. `ios_surfaces_with_times` counts surfaces with explicit time measurements, including recorded zeros. A partial version-1 payload can supply surface times. Default whole-mouth scoring requires all 16 surfaces. When both payload fields are supported, the reader prefers a complete version-1 payload. Otherwise it uses the first supported field in `kmlJson`, `jsonData` order. `ios_reported_checkup_average` preserves the stored value when available.

To see the saved times in Windows, use **History.cmd → Open source → iPhone Realm export**, select a session, and choose **View surface times**. The `hum_local.surfaces` command can also read a single-row export.

After verifying the profile against your own records, add it to the corresponding person's private roster. Use a distinct `id` for each person. This is the label displayed in Hum Coach. The required `handles` list can be empty when you only have iPhone data. The `file` path is relative to the roster and `profile_object_id` must match the exact text or integer in the export. If the JSON line has `profile_object_id_type`, include the same value (`objectId` or `uuid`) in the roster mapping. That type also appears in the CSV's `ios_profile_object_id_type` column. Earlier exports can represent BSON IDs as ordinary strings. Re-export the Realm before assigning those IDs when their original type matters. A mapping applies only to that file. Unmapped records remain visible with a blank `person` column. Similar records from the brush, Apple Health, and the Realm export remain separate.

```json
{
  "people": [
    {
      "id": "person-a",
      "handles": [{"id": "teal"}],
      "ios_realm": [{"file": "iphone-brushings.jsonl", "profile_object_id": "profile-a"}]
    }
  ]
}
```

## Apple Watch brushing history in Core Data

The Watch companion ships a separate Core Data model with a `KLCDBrushing` entity. An owner who already has a consistent copy of a Watch SQLite store can identify the model by reading the binary property list in `Z_METADATA.Z_PLIST` and comparing `NSStoreModelVersionHashes["KLCDBrushing"]` with the table below. These hashes match the selected model in each of the 61 Watch-bearing iPhone archives. Whether an iPhone backup includes a Watch store with brushing records, and under which domain or path, remains unverified. [Model properties by archive](../evidence/ios-features.tsv) · [Watch model history](ios-features.md#how-the-phone-and-watch-represent-a-brushing)

| Current Watch model | Archives | Columns in `ZKLCDBRUSHING` | Brushing entity version hash (hex) |
| --- | ---: | --- | --- |
| `WebServicesSDKLite_1` | 16 | `ZDATE` | `a60b28a51343f4a8b38036af9c4e641504822f02d2df2409ccefd8a06ae3bbf1` |
| `WebServicesSDKLite_2` | 28 | `ZDATE` plus `ZTOOTHBRUSHMODEL`, `ZTOOTHBRUSHSERIAL` and `ZTOOTHBRUSHMACADDRESS` | `c4e48221994b65b33210f115b67415197234a987692404e049c4c8ffb3963c32` |
| `WebServicesSDKLite_3` | 17 | `ZCREATEDBYUSERAT` and `ZENDDATE` plus the three handle fields | `9f0ee7f511d6d0e55172d4830707ed527f883032f1a944bb754b86c81beec749` |

To verify SQLite's representation, we loaded each numbered `.mom` from the 2.20.0 Watch extension's `KLWebServices.framework/WebServicesSDKLite.momd` into an Apple `NSManagedObjectModel`. On macOS we created a fresh `NSSQLiteStoreType` with `NSPersistentStoreCoordinator`, saved a synthetic brushing with linked date and profile objects, closed the store, and queried it with SQLite. The resulting columns and values were consistent across the three models.

- The date attributes are optional `NSDate` values. A date set to 12,345.25 seconds after January 1, 2001 at 00:00 UTC appeared in SQLite as `12345.25`. Adding 978,307,200 converts that number to Unix seconds. `ZASSIGNEDDATE` separately joins to `ZKLCDASSIGNABLEDATE.Z_PK`, whose `ZYEAR`, `ZMONTH` and `ZDAY` give a calendar day. [Apple's reference date](https://developer.apple.com/documentation/foundation/date/timeintervalsincereferencedate-swift.property)
- `ZPROFILE` joins to `ZKLCDPROFILE.Z_PK`. The synthetic brushing's local relationship key was 1 while its `ZPROFILEREMOTEOBJECTID` was 8765. The separate `ZDURATION` and `ZGOALDURATION` attributes are signed 16-bit integers, and `ZTIMEZONEOFFSET` is a signed 64-bit integer. Their application-level units remain unverified.
- `ZHEALTHKITUUID` stored the supplied UUID as 16 bytes in canonical order. `ZJSONDATA` is optional binary data. Supplying the two bytes for `{}` produced exactly `7B7D` in the SQLite BLOB. Its encoding and surface fields in a real Watch brushing remain unverified.

### Read a saved Watch store

In Windows, open **History.cmd → Open source → Apple Watch database** and select a consistent, saved Watch SQLite database. Keep any matching `-wal` or `-journal` from the same snapshot next to it. The reader checks the model hash and the expected tables and reads a temporary copy. It accepts the three verified numbered models above.

The reader matched all nine synthetic rows created and read back by Apple's Core Data across the three compiled models. Each SQLite file on its own contained one row. The matching write-ahead log supplied two more per model. Source hashes matched before and after reading. A separate test verified that recovering a rollback journal kept the committed value.

From a [current checkout](../README.md#python-quick-start), use the first command to keep a new JSON Lines export or the second to include the database directly in a family timeline. Choose new filenames in an existing private folder.

```sh
python -m hum_local.watch_history private/watch-store.sqlite private/watch-rows.jsonl
python -m hum_local.timeline --watch-coredata private/watch-store.sqlite --output private/watch-history.csv
```

The reader preserves the Core Data row number, dates, local and remote profile IDs, reported duration and goal, and HealthKit UUID when present. The JSON Lines export retains the original `jsonData` bytes as base64. The timeline shows the number of saved payload bytes. When model 3 provides both creation and end dates in order, their difference appears as an elapsed interval. The raw duration, goal, and timezone offset remain separate values with unverified units. Coverage still requires interpreting a real Watch payload. Keep the exports private.

Watch sessions appear as **Unassigned** until you add an explicit mapping for that store and its saved remote profile ID. The `file` path is relative to the roster file.

```json
{"people": [
  {"id": "person-a", "handles": [], "watch_coredata": [
    {"file": "watch-store.sqlite", "profile_remote_id": 17}
  ]}
]}
```

### Repeat the native Watch comparison

First run the [synthetic SQLite checks](../tests/test_watch_history.py) on any supported desktop. On macOS with Swift command line tools, the second command compiles the [native writer](../tools/watch-lab/WatchFixture.swift) without loading a model. Use the [same Python 3.11+ interpreter](../CONTRIBUTING.md#establish-a-baseline) for both commands. Even the build-only check imports `hashlib.file_digest`, which the test Mac's system Python 3.9 lacks.

```sh
python -B -S -Werror -m unittest tests/test_watch_history.py
python -B -S tools/watch-lab/verify.py --build-only
```

To repeat the original comparison, the archive holder can run the [comparison tool](../tools/watch-lab/verify.py) locally with `--ipa /path/to/ColgateConnect-2.20.0.ipa` instead of `--build-only`. It requires the exact [recorded build 69065](../evidence/ios-archives.json) and checks its SHA-256 before reading the three Watch models. Keep the licensed archive private. A different delivery of the same version may have a different digest. There is no need for a Watch, account login or personal database.

The tool creates temporary synthetic stores, checks a single checkpointed row against three with the matching WAL, compares native rows and Python exports including missing, empty and populated payloads, and verifies both input files stayed unchanged. On December 29, 2026, the recovered harness based on `770ca4b` compiled on macOS 27.3 ARM64 with Swift 6.4.4 and Python 3.14.8 and refused a deliberately incorrect archive. Six SQLite checks passed on Windows 11 ARM64 with Python 3.12.10. The nine-row result above belongs to the earlier experiment. The licensed-model run was not repeated in this pass.
