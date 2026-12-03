# View Android brushing history alongside local captures

The family timeline can include JSON Lines files created from an owner's saved Android database. Run the Room extractor first if you have the database and its matching SQLite sidecars. [Recover rows from a saved Android database](export-fields.md#recover-rows-from-a-saved-android-database)

```sh
python -m hum_local.timeline captures --roster private/family-roster.json --android-room private/brushings.jsonl > private/family-history.csv
```

Repeat `--android-room` to include more than one export. The combined view is chronological and retains one row per Room export line. The `file`, `source_line` and `room_row_id` columns record the original location. Copies and similar sessions in different sources remain distinct. Earlier capture-only commands keep their original columns and order.

If you only have a Room export, omit the `captures` directory argument.

Room records supply `app_duration_seconds` from the cached app duration. The `active_seconds` column remains the duration measured by the local observation or stored-record decoder. The Room profile identifies an app profile that may have used several handles. Its physical alias is blank. To identify the person, add an explicit mapping to your private roster. The export path is relative to the roster file.

In signed Android 2.27.0, the account response's `profiles[].id` flows through the account mapper and profile merge to `profiles.id`. When a new brushing is saved through the traced local path, the app passes the selected profile's ID to the brushing factory. For a synced brushing, the remote record's `profile` field supplies the ID. Room writes both values to `brushing.profile_id`. The `brushing.id` column separately identifies each row. Room's profile insert can generate an ID when supplied zero. Verify the mapping against the cached database or a known session before applying it to a family timeline. Equality with an emailed PDF ID or an iPhone Realm ID remains unverified.

The 2.27.0 anchors are the account mapper `c41.a.a`, profile merge `ez.b.b`, profile insert `cz.b$g`, selected-profile save `a51.w.H`, brushing factory `m41.a$a.a`, remote brushing mapper `k41.c.f`, and brushing insert `l41.b$h.o`. [Signed build inventory](android-releases.md) · [Room extraction notes](export-fields.md#recover-rows-from-a-saved-android-database)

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
