# View Apple Health brushings alongside family captures

Use the original Apple Health ZIP or `export.xml` directly. The reader streams toothbrushing records from the original file and leaves it intact. Previously extracted duration CSVs and JSON Lines sidecars also work. Choose one input per export when you only want its brushing rows once. [Recover a timeline from Apple Health](apple-health.md)

From a [current checkout](../README.md#python-quick-start), choose a new CSV filename in an existing private folder. For Windows preview 2, follow the [packaged export steps](windows-quickstart.md#capture-and-export-from-powershell).

```sh
python -m hum_local.timeline captures --roster private/family-roster.json \
  --apple-health person-a private/apple-health.zip --apple-health person-b private/colgate-metadata.jsonl \
  --output private/health-timeline.csv
```

Repeat `--apple-health PROFILE FILE` for each separate export. The provided profile alias identifies the source account or device in your report. If the alias matches a person ID in the optional roster, the timeline fills that person directly. It also recognizes a handle alias from the roster. The import has no way to identify a physical brush or a specific family member from Apple's app name. For a shared phone, use a source alias that matches neither a roster person nor a handle. Otherwise you may attribute everyone's intervals to one person. If all you have is a Health export, omit the capture directory argument. To include cached Android sessions, add `--android-room PATH`. [Android Room in the family timeline](timeline-android-room.md)

- `apple_health_elapsed_seconds` is the interval between the timestamps in Apple Health. `active_seconds` reports the local brush capture or the device's stored active time. `app_duration_seconds` comes from Android Room. The timeline leaves the other duration columns empty for each row.
- `start_utc` and `apple_health_end_utc` are the Health interval after converting its original time-zone offsets to UTC. The import checks that the duration agrees with the interval.
- `file` gives the supplied export path. `apple_health_record` numbers toothbrushing records in the original Health document in encounter order. `source_line` gives the line in a CSV or JSON Lines input. `apple_health_source_name` and `apple_health_source_version` are the original app fields.
- `apple_health_metadata_count` counts metadata entries attached to the brushing in the original XML or in the optional JSON Lines sidecar. A blank in a report from an ordinary duration CSV means the extractor did not include metadata in that CSV. The timeline leaves the metadata keys and values in the private source file.

The combined view orders rows by time and keeps overlapping brushings from different sources distinct. An enriched CSV may include extra columns. Their original values and any optional metadata entries stay in the input file for local inspection. Preserve that file privately if you need to check for coverage evidence later. [Health metadata and what it can establish](apple-health.md#preserve-optional-metadata)
