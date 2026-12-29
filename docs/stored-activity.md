# Activity and movement in a saved brushing

A complete Classic v2 or Glimmer v1 record preserves which half-second intervals the brush marked active. The decoder groups adjacent intervals with the same flag, including intervals that cross an eight-sample block boundary. Times are relative to the first sample. This calculation works offline even when the handle's clock was set incorrectly.

```sh
python -m hum_local.stored_file session.brush
python -m hum_local.stored_file session.brush --samples
```

The first command reports total active and elapsed sampling time, the number of continuous active periods, the longest continuous active period, and the total time flagged inactive. An **internal pause** is an inactive period with active samples on both sides. Inactive time before the first or after the last active sample contributes only to the inactive total. A half-second event is the smallest the file represents. The flag alone cannot identify why someone paused.

The second command adds `activity.intervals` and the decoded motion samples. Each interval includes its activity flag, an inclusive `start_ms`, and an exclusive `end_ms`. On the synthetic nine-sample Classic and Glimmer fixtures verified against the Android native library, indices 0, 7 and 8 are active. The report gives 1.5 seconds active over 4.5 seconds, a 3-second pause from 0.5 to 3.5 seconds, and 1 second as the longest continuous active period. The native pause-removal routine independently retained three samples. [Stored file format and native fixture verification](stored-files.md)

An empty, successful Classic or Glimmer file has zero samples and zero intervals. A nonzero status has no decoded activity sequence. Adopt v1 stores a total number of excluded intervals and cannot supply their positions. The report leaves `activity` null for these latter records and retains the available header and aggregate fields.

## View recorded activity in the family history

The desktop history shows the recorded span, total inactive time, internal pauses, number of active bouts, and longest bout when you select a supported recording. This works for loose capture files, a Hum Local SQLite archive, and recordings embedded in a Hum Coach iPhone backup. The activity comes from the brush's saved flags. The view keeps that timing distinct from any separate surface measurements.

From a [current checkout](../README.md#python-quick-start), add `--stored-activity` to include these six columns in a timeline CSV. Rows without a supported stored activity sequence leave them blank. Choose a new filename in an existing private folder.

```sh
python -m hum_local.timeline captures --stored-activity --output private/history-with-activity.csv
```

## Motion sample fields

The Android 2.27.0 ARM64 library identifies all eight fields that it writes to its stored-brushing Avro record. With `--samples`, the JSON key `sample_fields` supplies their names in the same order as each sample's arrays.

| Encoded array | Wire order | Units and limits |
| --- | --- | --- |
| `angles_degrees` | `roll`, `pitch`, `yaw` | Signed angles, quantized in two-degree steps in the −180° to 180° range. A change from +178° to −178° crosses the wrap boundary. The mapping from these three angles to how a user held a particular handle still needs physical verification. |
| `scaled_channels` | `std_acc_x`, `std_acc_y`, `std_acc_z`, `std_acc_x_plus_acc_y`, `std_acc_y_plus_acc_z` | The named acceleration standard-deviation features are unsigned code values multiplied by five. Their calibration into physical units remains unverified. |

The stored sample includes three angles and five measures of variability. It contains no stroke count, individual stroke timings or directly reported mouth region. Estimating stroke cadence or time spent on each tooth surface would require additional measurements and validation.

The native Classic and Glimmer parsers place the decoded features in the first eight float slots of a 40-byte `StdFeatures` record. `StoredBrushingAvroBuilder::setFeatures` at ELF virtual address `0x24cf84` reads offsets 0, 4, 8, 12, 16, 20, 24 and 28 and calls the double-valued `kml::avro::setRecordField` for each. The eight string views it supplies at `0x5e85a8` through `0x5e8618` resolve to the names in the table, in 16-byte steps. The corresponding library SHA-256 and the full parse and pause-check procedure are in the [native verification notes](stored-files.md#cross-check-against-the-original-android-library).

The verifier also executes this native writer on the first sample returned by each parser. It intercepts the field names and values at the write call. For both synthetic records, the writer produced −180°, 10° and 180° for roll, pitch and yaw, followed by 0, 5, 25, 40 and 1275 for the five variability fields in the table. [Reproducible native check](../tools/verify_native_stored.py)
