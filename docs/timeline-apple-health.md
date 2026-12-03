# View Apple Health brushings alongside family captures

Run the Apple Health extractor first. Use its duration CSV or, if you asked the extractor to preserve metadata, its JSON Lines sidecar. Choose one input per export when you only want its brushing rows once. [Recover a timeline from Apple Health](apple-health.md)

```sh
python -m hum_local.timeline captures --roster private/family-roster.json --apple-health person-a private/colgate-times.csv --apple-health person-b private/colgate-metadata.jsonl > private/family-history.csv
```

Repeat `--apple-health PROFILE FILE` for each separate export. The provided profile alias identifies the source account or device in your report. If the alias matches a person ID in the optional roster, the timeline fills that person directly. It also recognizes a handle alias from the roster. The import has no way to identify a physical brush or a specific family member from Apple's app name. If all you have is a Health export, omit the capture directory argument. To include cached Android sessions, add `--android-room PATH`. [Android Room in the family timeline](timeline-android-room.md)

- `apple_health_elapsed_seconds` is the interval between the timestamps in Apple Health. `active_seconds` reports the local brush capture or the device's stored active time. `app_duration_seconds` comes from Android Room. The timeline leaves the other duration columns empty for each row.
- `start_utc` and `apple_health_end_utc` are the Health interval after converting its original time-zone offsets to UTC. The import checks that the duration agrees with the interval.
- `file` gives the supplied export path, and `source_line` identifies the original data row, starting with line 2 in the ordinary CSV. `apple_health_source_name` and `apple_health_source_version` are the original app fields.

The combined view orders rows by time and keeps overlapping brushings from different sources distinct. An enriched CSV may include extra columns. Their original values and any optional metadata entries stay in the input file for local inspection. Preserve that file privately if you need to check for coverage evidence later. [Health metadata and what it can establish](apple-health.md#preserve-optional-metadata)
