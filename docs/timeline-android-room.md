# View Android brushing history alongside local captures

Start here if you already have an authorized copy of Colgate Connect data. This desktop importer reads local files. It cannot open another app's private storage or recover rows that were never cached. Tests used synthetic Room databases, including a committed row in a write-ahead log. A signed-in 2.17.0 emulator displayed older check-ups, but ordinary ADB access to the private databases failed. [Preserve the guest](export-fields.md#preserve-a-running-android-guest) · [Avoid local cleanup on 2.27.0](android-retirement-test.md)

In **History.cmd → Open source → Android database or export**, choose a consistent copy of `com.kolibree.sdkws.db`, `kolibree-room-db`, or an existing Room JSON Lines export. Keep a matching `-wal` or `-journal` beside the database when available. The reader works from a temporary snapshot of those files. Select a row and choose **View surface times** for its decoded measurements. [Recover rows from a saved Android database](export-fields.md#recover-rows-from-a-saved-android-database)

From a [current checkout](../README.md#python-quick-start), choose a new CSV filename in an existing private folder. For Windows preview 2, follow the [packaged export steps](windows-quickstart.md#capture-and-export-from-powershell).

```sh
python -m hum_local.timeline captures --roster private/family-roster.json \
  --android-room private/com.kolibree.sdkws.db --output private/android-timeline.csv
```

Repeat `--android-room` to include more than one database or JSON Lines export. The combined view is chronological and retains one row per source brushing. The `file` and `room_row_id` columns record the original location. JSON Lines inputs also populate `source_line`. Copies and similar sessions in different sources remain distinct. Earlier capture-only commands keep their original columns and order.

If you only have a Room export, omit the `captures` directory argument.

Room records supply `app_duration_seconds` from the cached app duration. The `active_seconds` column remains the duration measured by the local observation or stored-record decoder. The Room profile identifies an app profile that may have used several handles. Its physical alias is blank. To identify the person, add an explicit mapping to your private roster. Set `file` to the selected database or JSON Lines file, relative to the roster file.

In signed Android 2.27.0, the account response's `profiles[].id` flows through the account mapper and profile merge to `profiles.id`. When a new brushing is saved through the traced local path, the app passes the selected profile's ID to the brushing factory. For a synced brushing, the remote record's `profile` field supplies the ID. Room writes both values to `brushing.profile_id`. The `brushing.id` column separately identifies each row. Room's profile insert can generate an ID when supplied zero. Verify the mapping against the cached database or a known session before applying it to a family timeline. Equality with an emailed PDF ID or an iPhone Realm ID remains unverified.

The 2.27.0 anchors are the account mapper `c41.a.a`, profile merge `ez.b.b`, profile insert `cz.b$g`, selected-profile save `a51.w.H`, brushing factory `m41.a$a.a`, remote brushing mapper `k41.c.f`, and brushing insert `l41.b$h.o`. [Signed build inventory](android-releases.md) · [Room extraction notes](export-fields.md#recover-rows-from-a-saved-android-database)

In signed 2.27.0, `AccountRoomDatabase$a.<init>` (DEX offset `0x2cf380` in `classes2.dex`) names `account.db`. `AccountRoomDatabase_Impl$a.a` (`0x2cfbd8`) creates its `profiles` table with `id`, `first_name`, and `is_owner_profile`. The separate `ApiRoomDatabase$a.<init>` (`0x1a15a8` in `classes4.dex`) names `com.kolibree.sdkws.db`, where `ApiRoomDatabase_Impl$a.a` (`0x1a1b88`) creates `brushing`. The brushing database can preserve session history and numeric profile IDs. Use the companion data or a known session to verify names. The signed app's file provider lists external-files and cache paths in `res/xml/file_paths.xml`. This import requires a saved copy of the database.

```json
{
  "people": [
    {
      "id": "person-a",
      "handles": [{"id": "teal"}],
      "android_room": [{"file": "brushings.jsonl", "profile_id": 17}]
    }
  ]
}
```

The same numeric profile in another database needs its own mapping. Rows preserve any local-deletion and test-brushing flags. Keep these flags visible when interpreting a history report.

The `coverage_status` column records whether the row's `processed_data` decoded, was absent, or was unsupported. `surfaces_with_times` counts the surfaces with explicit time information, including recorded zeros. `default_checkup_percent` uses the verified Android five-seconds-per-zone scoring rule only for a complete version-1 dataset. This is a recomputed default score and the original app may have used a different goal. For times on individual surfaces, extract the corresponding Room row and read it with the surface tool. [Stored surface data and score](native-coverage.md)

## Brushings without a profile assignment

Android Connect's multi-user handling can store processed sessions in the separate `kolibree-room-db` database. Its `orphan_brushing` table can hold a timestamp, duration, processed surface data, and brush identifiers independently of a profile assignment. Hum Local labels these rows **Android Room orphan brushing**. An empty `assigned_profile_id` remains **Unassigned**. If the app assigned a profile, the timeline can use the same explicit file-and-profile roster mapping described above. Local row IDs belong to their source database.

The signed 2.27.0 `classes3.dex` anchors are `OfflineBrushingsRoomDatabase$a.<init>` at `0x2c0e74` for the filename and `OfflineBrushingsRoomDatabase_Impl$a.a` at `0x2c1158` for the table definition. The app branches into this path from `rm0.j.C` for multi-user mode and forwards the processed row to the orphan DAO from `rm0.j.P`. The local write path passes whole seconds from `rm0.q$d.a` and `gc1.e.h`. The date factory `rm0.u$a.a` calls `gc1.l.T` for the Unix timestamp and keeps the offset separately. The Room insert adapter `tm0.d$a.o` binds the original processed text and nullable profile assignment. The importer accepts an earlier layout that omits `toothbrush_model`. Tests recovered a committed row from the matching write-ahead log and decoded synthetic coverage for an unassigned session. [Signed Android releases](android-releases.md) · [Room import tests](../tests/test_android_room.py)
