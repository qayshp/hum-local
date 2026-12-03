# View Android brushing history alongside local captures

The family timeline can include JSON Lines files created from an owner's saved Android database. Run the Room extractor first if you have the database and its matching SQLite sidecars. [Recover rows from a saved Android database](export-fields.md#recover-rows-from-a-saved-android-database)

```sh
python -m hum_local.timeline captures --roster private/family-roster.json --android-room private/brushings.jsonl > private/family-history.csv
```

Repeat `--android-room` to include more than one export. The combined view is chronological and retains one row per Room export line. The `file`, `source_line` and `room_row_id` columns record the original location. Copies and similar sessions in different sources remain distinct. Earlier capture-only commands keep their original columns and order.

If you only have a Room export, omit the `captures` directory argument.

Room records supply `app_duration_seconds` from the cached app duration. The `active_seconds` column remains the duration measured by the local observation or stored-record decoder. The Room profile identifies an app profile that may have used several handles. Its physical alias is blank. To identify the person, add an explicit mapping to your private roster. The export path is relative to the roster file.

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
