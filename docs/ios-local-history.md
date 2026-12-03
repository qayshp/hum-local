# Recovering brushing records from a local iPhone backup

The iPhone release study found a local Realm query for the most recent brushing. `KLBrushing` exposes `durationMs`, `healthKitUUID`, and `kmlJson`. These names identify a plausible local source of brushing time and processed surface data. The Watch extension includes a separate Core Data schema. The exact phone Realm path, whether a backup includes it, and whether a saved row contains surface data still require a real copy of the app's data. [iPhone executable and schema evidence](ios-features.md)

The signed 2.18.2, 2.19.0, and 2.20.0 WebServices binaries contain the same brushing selectors and Swift exports. The demangled functions include `KLBrushing.brushings(for:before:in:)`, `KLBrushing.brushing(identifier:in:)`, and `KLBrushing.lastBrushing(game:realm:)`. The 2.20.0 `_OBJC_CLASS_$_KLBrushing` superclass fixup binds to Realm's `RLMObject`. Readable accessors include `createdByUserAt`, `assignedDate`, `endDate`, `profileObjectId`, `duration`, `jsonData`, and `checkupData`. The presence of `+[KLBrushing ignoredProperties]` also shows why an accessor alone cannot establish which fields are persisted. The reader checks the actual table schema before projecting any fields. [Archive inventory](ios-release-history.md)

The phone symbols include `setCreatedByUserAt:endDate:timeZoneOffset:` and a separate `KLAssignableDate` class with `year`, `month`, and `day` accessors. The Watch's separate schema defines `assignedDate` as a link to those three calendar components and declares `createdByUserAt` and `endDate` as dates. The phone profile also has separate local `key` and remote `remoteObjectId` accessors. The actual iPhone Realm schema and the relationship between these identifiers and an exported brushing remain unverified. [Watch schema by build](ios-features.md#how-the-phone-and-watch-represent-a-brushing)

The embedded code-signature entitlements of all 71 authorized iPhone archives were readable. The main executable in all 63 deliveries from 1.4 through 2.20.0 declares the sole `com.apple.security.application-groups` entry `group.com.colgate.hum`. The eight earlier deliveries through 1.3.1 have no app-group entry. None of the 61 archived Watch extensions declares an app group. The ordinary iPhone app container and the declared iPhone group are both candidates for finding local Colgate data in a backup. The entitlement grants access to the shared container. Whether Colgate stores its brushing database there remains unverified. [Apple's App Groups entitlement](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.application-groups) · [Per-archive evidence](../evidence/ios-app-groups.tsv) · [Archive inventory](ios-release-history.md)

The survey read the XML entitlement slot from `LC_CODE_SIGNATURE` in each executable's Mach-O slices. All slices of each executable agreed. In the table, `-` means the entitlement has no app-group entry and `absent` means the archive has no Watch extension. The group entry in 2.18.2 (67659), 2.19.0 (68434), and 2.20.0 (69065) also appeared when read with macOS `codesign -d --entitlements - --xml` on the archived `Payload/Colgate.app/Colgate` executable. [Build fingerprints](ios.md#release-inventory)

## Find and copy one database candidate

Use the specific folder of a completed computer backup of your iPhone. On a Mac, select your iPhone in Finder and open **General → Manage Backups**. Right-click the completed backup and choose **Archive** to keep later backups from replacing it. Use **Show in Finder** to locate its folder. You can also browse `~/Library/Application Support/MobileSync/Backup/`. On Windows, Apple Devices offers **Manage Backups** and **Show in Explorer**. Use the backup with its existing encryption setting. [Apple's backup locations and archive instructions](https://support.apple.com/en-us/108809)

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

On an Apple Silicon Mac with Node.js installed, load the pinned Realm JS 20.2.0 dependency and fetch its official prebuilt module. Run the commands from the repository root. After installing that dependency, the reader works offline. [Realm JS release and supported platforms](https://github.com/realm/realm-js/releases/tag/v20.2.0) · [Realm JS read-only configuration](https://github.com/realm/realm-js/blob/v20.2.0/packages/realm/src/Realm.ts#L389-L443)

```sh
npm --prefix tools/ios-realm ci --ignore-scripts
(cd tools/ios-realm/node_modules/realm && ../.bin/prebuild-install --runtime napi)
node tools/ios-realm/read.mjs private/colgate.realm
```

With no output option, the reader reports the `KLBrushing` field names and types, row count, file format, and source hash. If the reader reports that an older file format requires an upgrade, add `--upgrade-copy`. It upgrades a disposable copy, opens it read-only, and removes the temporary copy when finished. The supplied Realm file stays intact. Encrypted or incompatible files may still fail to open.

```sh
node tools/ios-realm/read.mjs private/colgate.realm --out private/iphone-brushings.jsonl
node tools/ios-realm/read.mjs private/colgate.realm --row 1 --out private/iphone-session-1.jsonl
python -m hum_local.surfaces private/iphone-session-1.jsonl
```

The export contains one JSON line per brushing with the present, supported accessor fields. Dates retain their original field names. An `assignedDate` that points to `KLAssignableDate` becomes a calendar date such as `2026-12-03`, with no time or zone. The export preserves both `duration` and `durationMs` if the database has them, and leaves the units of `duration` open. Binary data is represented as base64. Unhandled field types appear as field names in the `unsupported_fields` summary. Row numbers identify positions within this export. The data may include profile and brush identifiers and should stay in a private directory. The link between `profileObjectId` and the IDs in the emailed PDF is unverified, so the reader leaves the original ID fields as stored.

The surface reader recognizes a complete, version-1, 16-zone payload in `kmlJson` or `jsonData`. Its optional `--checkup` calculation applies the verified Android default formula. The actual iPhone scoring and whether any recovered row contains this payload are still unverified. [Native score and time units](native-coverage.md)

Backup inspection and copy passed tests on Windows and the MacBook using synthetic encrypted and unencrypted inputs. A separate MacBook check entered a synthetic password at the hidden prompt, preserved every source backup file byte-for-byte, and exported a brushing row from the recovered Realm. The Realm reader also passed checks against synthetic format-24 and format-23 databases, including the disposable upgrade for format 23. macOS denied SSH access to the standard backup folder, so recovery from a real iPhone backup remains unverified. The emailed PDF preserves profile details, and Apple Health may preserve intervals already shared by the iPhone app. [Account export](export-fields.md#what-the-emailed-request-returned) · [Apple Health export](apple-health.md)

## Review profile links before assigning history

The signed iPhone releases 2.18.2, 2.19.0, and 2.20.0 expose `KLProfile.key`, `remoteObjectId`, `firstName`, and `lastName`. The first archived build 1.0.2 already exposes these four getters. In 2.20.0 both `KLProfile` and `KLBrushing` inherit Realm's `RLMObject`. Account export PDFs include numeric profile IDs, and how those IDs relate to `KLBrushing.profileObjectId` in a real phone database remains unverified. The report checks the runtime schema of the recovered file for the stored fields and relationships. [iPhone release inventory](ios-release-history.md) · [Account export](export-fields.md#what-the-emailed-request-returned)

```sh
node tools/ios-realm/read.mjs private/colgate.realm --profile-report private/iphone-profile-evidence.json
```

The JSON includes the source hash and available profile keys, remote IDs, and names. The terminal prints counts and schema information. Keep the report in the private directory.

- `brushing_profiles` groups rows by stored `profileObjectId` and its type. Text, numeric IDs, BSON ObjectIds, and BSON UUIDs form separate groups. BSON values have a `profile_object_id_type` marker on the group and a `field_types` entry on the matching profile row. Rows with a missing or unsupported ID appear under `null`.
- `links` counts distinct sessions with a stored Realm link for each profile and field. Links can point from a brushing to a profile or from a profile to its brushings. Use the field name and count to see which links exist and how many rows they cover. [Realm relationship schema](https://github.com/realm/realm-js/blob/v20.2.0/packages/realm/src/schema/types.ts#L1490-L1536) · [Realm backlink lookup](https://github.com/realm/realm-js/blob/v20.2.0/packages/realm/src/Object.ts)
- `candidates` lists profiles with a `key` or `remoteObjectId` of the same type and exported value. Check direct links or independently confirmed sessions before assigning the ID in the roster. A roster entry applies to every row with the same typed ID in the selected export. Leave that mapping out if the evidence points to different profiles or the ID is `null`.

A synthetic MacBook test verified both directions of stored links, duplicate candidate IDs, and conflicting links. The family’s actual Realm profile and session rows have yet to be inspected.

## Combine iPhone rows with local brush history

Use the same timeline command for local brush captures and one or more Realm exports. Omit `captures` when you only have app exports. Keep the resulting CSV private since it contains household brushing times and app profile IDs.

```sh
python -m hum_local.timeline captures --roster private/family-roster.json \
  --ios-realm private/iphone-brushings.jsonl > private/family-history.csv
```

Each iPhone row keeps the export filename, JSON line number, Realm row number, and stored `profileObjectId`. The `ios_created_by_user_at`, `ios_assigned_date`, and `ios_end_date` columns keep the values from the Realm export. The report uses the first date and time with an explicit offset in that order to place the row chronologically. Rows with only a calendar day or without a date and time appear at the end. `start_utc` and `active_seconds` are blank for these rows because the saved fields have yet to be compared with a physical brushing. `ios_duration_ms` uses the explicitly named `durationMs` field when it contains a nonnegative number. `ios_reported_duration` and `ios_reported_timestamp` preserve the separate stored values with their units unspecified.

`ios_coverage_status` shows `decoded` for a supported payload, `unsupported` when a stored payload could not be decoded, and `absent` when both payload fields are missing or null. `ios_surfaces_with_times` counts surfaces with explicit time measurements, including recorded zeros. A partial version-1 payload can supply surface times. Default whole-mouth scoring requires all 16 surfaces. When both payload fields are supported, the reader prefers a complete version-1 payload. Otherwise it uses the first supported field in `kmlJson`, `jsonData` order. `ios_reported_checkup_average` preserves the stored value when available.

To see the saved times in Windows, use **History.cmd → Open phone history → iPhone Realm export**, select a session, and choose **View surface times**. The `hum_local.surfaces` command can also read a single-row export.

After verifying the profile against your own records, add it to the corresponding person's private roster. The `file` path is relative to the roster and `profile_object_id` must match the exact text or integer in the export. If the JSON line has `profile_object_id_type`, include the same value (`objectId` or `uuid`) in the roster mapping. That type also appears in the CSV's `ios_profile_object_id_type` column. Earlier exports can represent BSON IDs as ordinary strings. Re-export the Realm before assigning those IDs when their original type matters. A mapping applies only to that file. Unmapped records remain visible with a blank `person` column. Similar records from the brush, Apple Health, and the Realm export remain separate.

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
