# Recover toothbrushing times from Apple Health

You can export previously shared brushing intervals from Apple Health without reopening Colgate Connect. The [US account deadline](retirement.md) has passed. Colgate described writing a brushing to Health when Connect processed the session, provided integration was already enabled. Earlier activity was excluded. [Colgate's Apple Health instructions](https://shop.colgate.com/pages/colgate-connect)

1. On each iPhone holding the relevant Health data, open **Health → Summary → profile picture or initials → Export All Health Data**. Save the export to a private location. The archive contains all Health categories. [Apple's export instructions](https://support.apple.com/guide/iphone/iph5ede58c3d/ios)
2. In the Windows bundle, open **History.cmd → Open source → Apple Health export** and select the original ZIP or `export.xml`. The viewer reads it locally, shows only brushing records, and keeps the source app on each record. It leaves the person unassigned because the export may come from a phone shared by several Colgate profiles. You can also use the original export directly in a [family timeline](timeline-apple-health.md).

   To save a smaller CSV instead, run the extractor locally with Python 3.11 or newer. The examples assume you are in the repository root and have saved the archive in the parent directory.

   ```sh
   python tools/apple_health_brushings.py ../export.zip ../brushing-times.csv
   python tools/apple_health_brushings.py ../export.zip ../colgate-times.csv --source Colgate
   ```

   An extracted `export.xml` also works as the first argument. The CSV destination is replaced after successful parsing. The optional source filter matches a case-insensitive substring of Apple's `sourceName`. Start with the unfiltered CSV to see the exact names present. The completion message reports rows written and total toothbrushing records found.

3. Each CSV row contains start and end timestamps with their original UTC offsets, elapsed seconds, and the source name and version as recorded by Health. The extractor preserves overlapping or repeated records so you can identify their sources. A header-only CSV means no matching records were present.

Apple defines toothbrushing as a HealthKit category event. The time interval alone gives the start and end, with the brush identity, family profile and mouth-zone coverage unverified. Use a separate Health export for each known source when combining results. [Apple's HealthKit toothbrushing event](https://developer.apple.com/documentation/healthkit/hkcategorytypeidentifier/toothbrushingevent)

## Preserve optional metadata

Apple defines the standard toothbrushing event's category value as `notApplicable`. HealthKit category samples also accept app-defined metadata. All 61 Colgate iPhone archives with a Watch extension import an app symbol named `surfaceMetadataKey` and Apple's toothbrushing event in that extension. The local viewer counts metadata entries attached to each brushing. A populated entry needs its key and value checked before it can be attributed to Colgate's surface coverage. [Apple's toothbrushing category](https://developer.apple.com/documentation/healthkit/hkcategorytypeidentifier/toothbrushingevent) · [Apple's metadata API](https://developer.apple.com/documentation/healthkit/hkobject/metadata) · [Colgate's iPhone and Watch evidence](ios-features.md#apple-health-apple-watch-and-the-widget)

The readable Swift string storage identifies the key as 16 ASCII characters in all 71 iPhone packages and the 29 Watch packages with an ARM64 Foundation slice. Rebases point to protected string bytes. In 2.20.0 the literal starts at slice offsets `0x4a0d0` on iPhone and `0x49770` in the ARM64 Watch copy. The older `armv7k` and `arm64_32` Watch copies use zero-filled storage. The archives leave the key's exact spelling, encoded value, and whether a given record contains it unresolved. A local Health export can be checked without opening a backup. [Swift string representation](https://github.com/swiftlang/swift/blob/main/stdlib/public/core/StringObject.swift) · [iPhone build inventory](ios-release-history.md)

```sh
python tools/apple_health_brushings.py ../export.zip ../colgate-times.csv --source Colgate --metadata-jsonl ../colgate-metadata.jsonl
```

The additional file has one JSON object per matching toothbrushing record, with the same interval and source fields as the CSV. Its `metadata_entries` list preserves the parsed text values of direct XML `MetadataEntry` children in order, including repeated keys. An empty list means the Health export contained no entries for that particular record. The usual CSV is unchanged. Both outputs are staged until parsing succeeds, and the JSON Lines destination must be a new file. Keep the original ZIP or XML if you need the exact bytes. [XML attribute normalization](https://www.w3.org/TR/xml/#AVNormalize)

The metadata values may contain information specific to a device or account. Keep the JSON Lines file private. The extractor copies fields as supplied by Health and provides no interpretation of a Colgate surface score. [Toothbrushing archive evidence](../evidence/ios-features.tsv)

The extractor streams the local XML or ZIP and has no dependencies outside Python's standard library. Tests use invented Health records and exercise both file formats, source filtering, daylight-saving offsets, and incomplete input.
