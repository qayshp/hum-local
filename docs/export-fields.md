# Recover brushing history and surface measurements

The US account deadline passed on **December 11, 2026**. Start with [preserved local copies](retirement.md#recover-history-from-what-you-have). Avoid reopening Colgate Connect for a fresh sync or export. Dismissing the retirement screen cleared local app data in an [offline Android 2.27.0 test](android-retirement-test.md). The server paths below describe the inspected app and earlier observations. Current server access is unknown.

- With an [iPhone computer backup](ios-local-history.md), look for brushing rows, dates, duration, profile evidence and saved surface times.
- With [saved Android data](#recover-rows-from-a-saved-android-database), check both brushing tables and preserve matching journals.
- With [screenshots](save-checkup-screens.md), [Apple Health data](apple-health.md) or [results emails](#recover-weekly-summaries-from-email), keep the displayed values, previously shared intervals or weekly summaries separately.

## What the emailed request returned

On December 3, 2026, four Colgate Connect requests from one shared account each downloaded a two-page PDF. Every PDF listed the same four profiles across all four selections. Each PDF included account metadata and a `profiles` list with identifiers, owner flags, and settings such as `brushing_goal_time`. Comparing the extracted text showed differences only in two account timestamp fields and a profile picture URL. None contained individual brushing records, duration or coverage measurements, or embedded attachments. The result describes the tested Connect account.

The retirement FAQ describes how to request the emailed link and gives it a ten-minute lifetime. In Android 1.16.0, 2.11.0, 2.13.0 and 2.27.0, the signed app annotates the same account export-request route. In 2.27.0, `a41.a.m` makes that request, and `a41.c$k.a` treats HTTP 204 as acknowledgment. The request handler does not declare a download format. [Colgate retirement FAQ](https://shop.colgate.com/pages/colgate-connect-retirement)

Separate Android storage and sync code does have a verified format. The Room brushing table stores `processed_data` as text. Gson maps `coverage`, `duration`, `datetime`, and `processed_data` in `com.kolibree.sdkws.data.model.c`. The sync model `k41.a` represents its `processed_data` field as a Gson JSON element. This identifies a possible input when someone already has these fields and provides no guarantee about the personal export.

Android 2.11.0, 2.13.0 and 2.27.0 all name the Room database `com.kolibree.sdkws.db` and declare the same current `brushing` table. The relevant fields include `uuid`, `profile_id`, `timestamp`, `timestampZoneOffset`, `duration`, `goal_duration`, and nullable `processed_data`. Handle identifiers also reside in this table. The anchors in each build's `classes4.dex` are `com.kolibree.sdkws.room.ApiRoomDatabase$a.<init>` and `ApiRoomDatabase_Impl$a.a`. The repository includes a synthetic sample produced by the Android session serializer. Recovery from an owner's actual Room database remains unverified. [Synthetic processed brushing](../tests/fixtures/native-processed-v1.json)

## Recover weekly summaries from email

Search your mail for the Colgate Connect subject **Your results are in! Let's see how you did**. The older hum by Colgate template and the newer Colgate Connect template store the same six statistics in the message body. The dates are the period printed in the message. Average duration is shown in minutes and seconds. The other figures are average coverage, average daily brushing frequency, smile points, offline brushings, and brushing activities. These reports contain weekly figures and omit individual brushing times, surface details, and a verified brush or profile identifier.

Open **Weekly recaps…** in the Hum Local desktop history window and select a downloaded `.eml` message, a `.mbox` mail export, or a weekly recap CSV. Use **Save CSV…** to keep a copy of the parsed figures. The app reads the local text and HTML without loading images, opening links, or signing in.

```sh
python -m hum_local.weekly_email saved-mail.mbox --out weekly-recaps.csv
```

The CSV keeps the reported start and end dates, the six metrics, and the original message date and Message-ID when present. Duration is stored in seconds. The [reader](../hum_local/weekly_email.py) keeps overlapping weeks as separate messages. It skips unrelated subjects in a mailbox and reports an error if a matching English subject lacks one consistent set of dates and six metrics. A gap cannot establish that nobody brushed.

On Windows ARM64, we checked all six metrics and dates for **75 distinct periods** against the email text. The test mailbox was rebuilt from the report sections. One intermediate copy had doubled carriage returns (`CR CR LF`) in its headers. The parser saw 75 messages but matched zero subjects. Correcting only those line endings in memory reproduced all 75 saved CSV rows exactly. If an import unexpectedly returns zero rows, inspect the subject and header line endings in a working copy. Keep the original mail intact.

## How Android 2.17.0 reads brushing history

**Email Me My Data** requests an account export by email. The app's ordinary history synchronization fetches individual brushing records for a profile. The tested email export contained account and profile details. The signed Android 2.17.0 (6825) package declares a separate history response that can contain brushing IDs, dates, durations and processed brushing data. [Account export trace](android-games.md#separate-account-data-export)

In `classes4.dex`, `mw0.a.b` (`BrushingApi.kt`) declares `GET /v2/accounts/{accountId}/profiles/{profileId}/brushings/`. The request accepts `pd`, date bounds, brushing ID bounds, `limit`, and `offset`. The synchronization path through `rw0.a$c.a` uses one profile ID per invocation and calls `sw0.a.b`, which uses brushing ID bounds, a first request with limit 100 and offset 0, and follow-up offsets 100, 200, and so on as needed based on the response's `total_count`. The response `ow0.c` maps `brushings` and `total_count`. Its `ow0.a` rows have fields including `id`, `datetime`, `duration`, `goal_duration`, and `processed_data`. The app maps rows to `BrushingInternal` and has a Room DAO for persisted brushings.

In `classes2.dex`, `np0.d.a` separately calls `up0.l.a` at `GET /v2/account/{accountId}/synchronize/`, with a map of synchronization versions. These package declarations establish paths for ordinary history synchronization and local cache recovery. [Verified archive](android-archive-inventory.md) · [Mac sign-in test](android-games.md#mac-emulator-launch)

### History observed in the Mac guest

On December 11, 2026, a fresh Android emulator running signed Connect 2.17.0 displayed check-ups from before the guest was created after the account owner signed in. The guest had never been paired with a brush. The earlier records support recovery of some server-origin history through the signed app. A packet capture showed encrypted traffic to a Colgate production host while the Journal opened. The capture leaves the exact HTTPS route, response fields, and count of records returned unverified. A manual review preserved visible check-ups from one profile. Other profiles lacked the same Journal view in that test. An absent tab tells us nothing about whether other sessions existed.

An offline check of the [ARM64 2.17.0 archive](android-games.md#surface-archive-and-runtime-check) on the Surface found no `android:networkSecurityConfig` entry in the base manifest. `classes4.dex` contains the string `CertificatePinner`. Neither observation establishes whether the Journal client pins certificates. The app targets API 33, where [Android's default trust settings](https://developer.android.com/privacy-and-security/security-config) exclude user-added certificate authorities. A proxy certificate rejection alone would be inconclusive. We have no verified proxy capture of brushing records.

If **Journal** is already accessible in a preserved test copy, use the previous-week arrow, select an eligible date, and open each session in the Goals card. Confirm the detail date matches the selected day before saving the timestamp, duration, coverage, and any needed views of the mouth. The calendar itself provides no session count per date. A sweep counts the check-ups visible on the dates visited. Preserve its screenshots alongside the extracted values and keep both files private. [Save check-up screens](save-checkup-screens.md)

### Request a broader copy from Colgate

Colgate's app privacy notice describes requesting an electronic copy of information associated with the account. Ask for all retained session records across the account's profiles and date range, including timestamps, duration, coverage and any surface-level or processed brushing data, in a machine-readable format where available. The notice does not specify the fields or date range Colgate can still deliver after retirement. [Colgate app privacy notice](https://shop.colgate.com/pages/app-privacy) · [Retirement FAQ](https://shop.colgate.com/pages/colgate-connect-retirement)

## Recover rows from a saved Android database

### Preserve a running Android guest

When a disposable Android guest is already signed into Colgate Connect, preserve the running guest and its app data before changing app versions or signing out. If the existing emulator exposes a snapshot command or **Take snapshot**, save a new named snapshot while the guest is running and retain it locally. If the guest is stopped, preserve a copy of the existing snapshot and emulator files before attempting a restore. A snapshot preserves a recovery opportunity. The files that the app downloaded for history still need to be checked. [Android Emulator snapshots](https://developer.android.com/studio/run/emulator-snapshots) · [Retirement behavior observed on 2.27.0](android-retirement-test.md)

The Mac's signed Android **2.17.0 (6825)** package contains both database names and their brushing tables. The app's normal private location for user 0 is `/data/user/0/com.colgate.hum/databases/`. Confirm the actual guest and Android user first. This stock installation rejected ordinary ADB `run-as` access to its private storage. With existing, authorized filesystem access, use SQLite's read-only online backup to take consistent copies if the guest has a suitable SQLite tool. Otherwise preserve the guest with its existing snapshot tooling and work from that copy if its files are accessible. Keep any matching `-wal` or `-journal` from the same snapshot as each database. Android's credential-encrypted storage may require the original guest context. [Mac sign-in test](android-games.md#mac-emulator-launch) · [SQLite backup API](https://www.sqlite.org/backup.html) · [SQLite WAL files](https://www.sqlite.org/wal.html) · [Android file-based encryption](https://source.android.com/docs/security/features/encryption/file-based)

Although the 2.17.0 manifest sets `allowBackup="true"`, [Android's ADB backup restriction](https://developer.android.com/about/versions/12/behavior-changes-12#adb-backup-restrictions) excludes this non-debuggable API 33 app's private data from `adb backup` on the Android 16 guest. The preserved check-ups came from the Journal screen. No Room database rows were extracted.

If the signed-in app already displays brushing check-ups, save the important views too. A successful sign-in establishes account access at that moment. The rows in a recovered database show what is cached, which can be a subset of the account's history. Report counts and availability of dates, durations, profiles and surface data. Keep the snapshot, databases, credentials and individual records private. [Save check-up screens](save-checkup-screens.md)

### Offline restore on the Mac

On December 12, 2026, a separate working copy of a signed-in Android 16 ARM64 guest ran the original Colgate Connect 2.17.0 (6825). The host blocked external network access. Android reported no active default network. A cold boot reopened the home screen. A separate load of the named December 11 history checkpoint then restored the cached Journal. In both tests **Devices** showed no devices. The emulator accepted the checkpoint load, and the restored UI provided an independent check of the result.

The test used the preserved AVD directory and matching emulator and system image. The other exported snapshot archive was checked for integrity separately. We did not test restoring from that export. All 40 files in the preserved AVD copy matched their recorded hashes after shutdown. The disposable working copy was removed.

This verifies local access to the Journal interface on that guest. It leaves direct access to the private Room databases, server-side session validity and history completeness unresolved. The [firmware test](firmware.md#when-the-app-checks-for-an-update) stopped at the missing brush. Keep any guest that contains account state private.

### Export the saved rows

Use this path if you already have a consistent copy of an Android app database. Replace `private/` with a private working directory outside the repository and the original backup. Keep its original name and put any matching `-wal` or `-journal` from the same snapshot beside it. A missing write-ahead log can leave recent committed sessions out of the result. The extractor runs SQLite on a temporary copy and writes a new UTF-8 file. Each row keeps the saved profile and device fields, any deletion and test-session flags, and original `processed_data` text, including nulls. The output can contain family history, serial numbers and Bluetooth addresses. Use a private directory. [Extractor source](../hum_local/android_room.py)

```sh
python -m hum_local.android_room private/com.kolibree.sdkws.db private/brushings.jsonl
python -m hum_local.android_room private/kolibree-room-db private/orphan-brushings.jsonl
```

The second database is named `kolibree-room-db`, with no extension. It stores `orphan_brushing` rows with an optional `assigned_profile_id`. A null ID stays unassigned. The export keeps the original fields, including the synchronization and deletion flags, and marks the source table with `room_table`. Where the app saved a supported version-1 payload, Hum Local can recover the times for the reported surfaces directly from `processed_data`. [Android history and source fields](timeline-android-room.md)

Open the JSON Lines file in a text editor. Each line is one row, ordered by the source table's local `id`. To examine the surfaces from a particular row, substitute its ID and use the corresponding database. A row with null or unrecognized `processed_data` still preserves its recorded time and duration. Matching a stored profile to a family member requires your own records.

```sh
python -m hum_local.android_room private/com.kolibree.sdkws.db private/session-42.json --row 42
python -m hum_local.surfaces private/session-42.json
```

The 2.27.0 row stores `timestamp` as Unix seconds and `duration` as seconds. It stores the original zone offset separately in `timestampZoneOffset`. The Room insert adapter `l41.b$h.o` binds those three values to columns 4, 3 and 5, respectively. Entity `m41.a` builds the timestamp from the offset date-time and passes the duration to `Duration.ofSeconds`. The extractor keeps the original values. The focused tests use a synthetic table matching the signed schema and include a committed session present only in its write-ahead log. The number of recovered rows measures what is in this database copy. Account-wide completeness remains unverified. [Recovery tests](../tests/test_android_room.py)

## Interpreting surface times

The native `ProcessedBrushing::toJSON()` at 0x49722c in the 2.27.0 ARM64 KML library serializes its 16-zone form via 0x49f58c. It writes numeric version 1, capabilities, and the map entries as top-level zone identifiers. The exact zone string table starts at 0x5f1cf8. Its per-zone writer (0x49e94c) opens a `passes` array even if the zone has no passes. Each pass contains integer `pass_datetime` and `effective_time` values. Both divide a chrono millisecond field by 100 before writing the integer. The native zone writer emits the literal `expected_time` value 50. The serialized time unit is one tenth of a second. A missing zone provides no observation for that zone. A present zone with an empty array explicitly reports no passes.

The legacy Android path uses Gson to encode a map of all 16 mouth zones in `zo0.a.b/d/e`. The annotated fields in `ap0.a/b` are `expected_time`, `passes`, `pass_datetime`, and `effective_time`. The default for each zone is an empty pass list. Its expected time is integer `goal_seconds * 10 / 16` (75 for a 120-second goal). The bytecode names this quantity tenths of seconds per zone. Its per-pass time axis is also derived in tenths of seconds (`zt0.d.j`). The legacy algorithm can transform sample classifications into aggregate passes. Preserve the reported times and zone names when importing a processed brushing.
