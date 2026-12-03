# Recover toothbrushing times from Apple Health

If Apple Health integration was already enabled in Colgate Connect, the iPhone may have a second copy of session times. Colgate says it writes a brushing to Health when Connect processes the session. Data from before Health integration was enabled is excluded. [Colgate's Apple Health instructions](https://shop.colgate.com/pages/colgate-connect)

1. On each iPhone holding the relevant Health data, open **Health → Summary → profile picture or initials → Export All Health Data**. Save the export to a private location. The archive contains all Health categories. [Apple's export instructions](https://support.apple.com/guide/iphone/iph5ede58c3d/ios)
2. Run the extractor locally with Python 3.11 or newer. The two examples assume you are in the repository root and have saved the archive in the parent directory.

   ```sh
   python tools/apple_health_brushings.py ../export.zip ../brushing-times.csv
   python tools/apple_health_brushings.py ../export.zip ../colgate-times.csv --source Colgate
   ```

   An extracted `export.xml` also works as the first argument. The CSV destination is replaced after successful parsing. The optional source filter matches a case-insensitive substring of Apple's `sourceName`. Start with the unfiltered CSV to see the exact names present. The completion message reports rows written and total toothbrushing records found.

3. Each CSV row contains start and end timestamps with their original UTC offsets, elapsed seconds, and the source name and version as recorded by Health. The extractor preserves overlapping or repeated records so you can identify their sources. A header-only CSV means no matching records were present.

Apple defines toothbrushing as a HealthKit category event. This extractor recovers its time interval. It cannot determine mouth-zone coverage, which brush was used, or which child was brushing from the event interval. Keep separate Health exports attributable to their owners if you combine the results. [Apple's HealthKit toothbrushing event](https://developer.apple.com/documentation/healthkit/hkcategorytypeidentifier/toothbrushingevent)

## Preserve optional metadata

Apple defines the standard toothbrushing event's category value as `notApplicable`. HealthKit category samples also accept app-defined metadata. All 61 Colgate iPhone archives with a Watch extension import an app symbol named `surfaceMetadataKey` and Apple's toothbrushing event in that extension. The archive evidence leaves the actual key, value format, and whether a particular brushing writes it unresolved. A local Health export can be checked without opening a backup. [Apple's toothbrushing category](https://developer.apple.com/documentation/healthkit/hkcategorytypeidentifier/toothbrushingevent) · [Apple's metadata API](https://developer.apple.com/documentation/healthkit/hkobject/metadata) · [Colgate's iPhone and Watch evidence](ios-features.md#apple-health-apple-watch-and-the-widget)

```sh
python tools/apple_health_brushings.py ../export.zip ../colgate-times.csv --source Colgate --metadata-jsonl ../colgate-metadata.jsonl
```

The additional file has one JSON object per matching toothbrushing record, with the same interval and source fields as the CSV. Its `metadata_entries` list preserves the original text values of direct XML `MetadataEntry` children in order, including repeated keys. An empty list means the Health export contained no entries for that particular record. The usual CSV is unchanged. Both outputs are staged until parsing succeeds, and the JSON Lines destination must be a new file.

The metadata values may contain information specific to a device or account. Keep the JSON Lines file private. The extractor copies fields as supplied by Health and provides no interpretation of a Colgate surface score. [Toothbrushing archive evidence](../evidence/ios-features.tsv)

The extractor streams the local XML or ZIP and has no dependencies outside Python's standard library. Tests use invented Health records and exercise both file formats, source filtering, daylight-saving offsets, and incomplete input.
