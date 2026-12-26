# Portable family evidence, version 1

This [phase 1 prototype](https://github.com/qayshp/hum-local/issues/12) checks a proposed set of links in memory. It uses invented data. It does not read existing family files, import a database, authenticate a reviewer, or change a device.

## Try the example

From the checkout root with Python 3.11 or later, run the [tests](../tests/test_shared_history.py) and this example. Both work offline without installed dependencies.

```sh
python -B -S -m unittest tests/test_shared_history.py
python -B -S -m hum_local.shared_history
```

Expect two original objects, receipt counts `[3, 1, 1]`, session states `['assigned', 'unknown', 'unassigned']` and one missing fingerprint. The [complete example](../hum_local/shared_history.py) includes all record types. In Python, `example()` returns the synthetic JSON bytes and a dictionary of originals.

- Three transfers on two installations share a confirmed handle and one verified frame. A second frame on that handle has the same device time. A replacement handle has identical bytes to the first frame. This produces three recordings from two byte strings.
- The last two receipts are exported rows. Counting them as observed transfers would invent history. The [Surface case](android-ble.md#physical-he1-transfer-on-windows) motivates the three-transfer example. This fixture contains no data from that handle.
- Robin on A and Sam on B refer to one person. Another Sam uses the same local profile ID on A as Sam on B. An observation suggesting this other Sam remains open for review. The first person's historical session survives a change of brush. A different session retains its original profile alongside a deliberate unassignment.

## Schema

The [shared envelope](../hum_local/shared_manifest.py) is UTF-8 JSON with `format` equal to `hum-local-collection`, integer `version` 1, `kind` equal to `family` and a `payload` object. Each table below is a required array in the payload. Every row has an `id` plus exactly the listed fields. A question mark here means the value may be JSON null. Keys cannot be omitted. The [validator](../hum_local/shared_history.py) rejects unknown fields, dangling references and duplicate IDs.

Allocate random lowercase hyphenated UUIDv4 IDs once, unique across the family. Preserve these IDs on retry, rename and export. The example fixes its IDs for reproducibility. References use those IDs. Source names, installations, local IDs, labels and reviewer IDs are nonblank strings. Keep opaque values and case intact. Host times include date, `T`, time to seconds, optional 1–6 fractional digits, and `Z` or a numeric offset such as `-08:00`. A review contains `by`, `at` and a nonblank `reason`.

| Array | Row fields besides id | Meaning |
| --- | --- | --- |
| people | name | A display label. Duplicate names are valid. |
| handles | label | One physical brush identity. A replacement gets a new ID. |
| aliases | source, installation, local_id, kind, label, observed_at, details?, target?, review? | The first four fields form a unique key. A person alias has null details. A handle alias has manufacturer, model, hardware, firmware and serial_sha256 in details, each nullable. The fingerprint is lowercase hex, 64 digits. |
| assignments | handle, person, start, end?, review | Local usage from start inclusive to end exclusive. Null end means open. Overlap allows sharing. Never use an interval to infer past attribution or firmware ownership. |
| receipts | handle_alias, person_alias?, local_id, kind, at, frame | One observed transfer (`transfer`) or exported source row (`export`). A frame reference has lowercase hex sha256 and byte size. Supply a separate map from each distinct digest to its original bytes. |
| recordings | handle?, receipts, device_seconds, uncertainty_ms? | A nonempty list of receipt IDs. Keep the original integer device timestamp from the frame, even when the clock may be wrong. Null means unknown uncertainty. |
| sessions | recording | One session per recording in this first version. |
| observations | handle_alias, person_alias?, local_id, at, candidate_session?, review? | A live event stays separate until a reviewer confirms the candidate on the same confirmed handle. |
| measurements | input, receipt?, frame_sha256?, metric, zone?, value?, unit, engine, version | Input is a recording or observation ID. For recordings require a member receipt ID and its digest. For observations both are null. Engine and version are nonblank text. |
| corrections | session, person?, replaces, review | Append an attribution decision. Null person explicitly unassigns. List the earlier correction IDs for this session that the decision supersedes. |

Use `prompt`, `motor`, `processed`, `surface` or `estimate` with nonnegative integer durations in `s`, `ms` or `us`. Only `surface` has a [zone](../hum_local/legacy_history.py). A `score` is an integer from 0 through 100 in `percent`. For any metric null is unknown and zero is a measurement. Preserve multiple engine results as distinct rows. Verification checks provenance and frame integrity. It does not reproduce model output.

## Matching and migration

1. A target requires an explicit review. Without one, leave both target and review null. Match a person alias to a person and a handle alias to a handle. Compare the [desktop fingerprint check](../hum_local/family.py) and [iPhone profile IDs](../ios/HumCoach/FamilyProfiles.swift). Neither a serial, name nor Bluetooth alias authorizes a merge. `fingerprint_warnings` flags missing serials, different serials on a confirmed handle and a serial associated with multiple confirmed handles. Investigate these before relying on a link. Retain conflicting observations with their own sources.
2. For receipts and observations, scope each source row ID to its table and handle alias. Profile evidence must come from the same source and installation. Reuse the ID for a retry. A second row with that same key fails validation. Group all receipts by confirmed handle and verified digest. An unresolved handle needs one recording per receipt with null handle. Verify the exact object inventory, byte lengths, SHA-256, [frame structure and CRC](../hum_local/stored_file.py) and successful frame status before accepting the collection.
3. `attribution` uses the explicit profile links on receipts and confirmed observations. No evidence gives `unknown`. Conflicting or unresolved profile links give `review`. Corrections take precedence, retaining the original evidence. Competing active assignments and unassignments give `review` until a new decision supersedes them. Never settle a conflict by timestamp or row order.
4. Keep old manifests and originals intact. Reject unsupported versions. A future migration must read the old version explicitly, preserve IDs, scopes, units, history and originals in a new copy, validate that copy and compare results before use. A legacy missing or null profile is unknown. Never convert it into a deliberate unassignment.

**Verification, December 25, 2026.** On macOS 27.3 arm64 with CPython 3.14.8, the changes based on `2f41ae2` passed all nine model tests and the example using synthetic files in memory. This checks a single snapshot. A manifest cannot prove a human reviewed the link or that a previous revision was preserved. Live identity testing remains separate under [#4](https://github.com/qayshp/hum-local/issues/4). The next check for [#13](https://github.com/qayshp/hum-local/issues/13) is the [two-export experiment](shared-history.md#first-offline-experiment) in both orders with retries. Verify the same three source receipts, two recordings, two sessions and retained score after export and restore.
