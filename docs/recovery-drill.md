# Rehearse an offline recovery

This [phase 6 prototype](https://github.com/qayshp/hum-local/issues/17) tests whether a generation captured **before a deletion** can supply the missing records and originals. The command generates fictional collections in memory. It accepts no backup paths, account details or keys. It leaves no usable backup of your data.

## Run on a Mac or Windows PC

Use Python 3.11 or later in an [isolated environment](../CONTRIBUTING.md#component-checks) from the repository root. The optional dependency is needed only for the encrypted rehearsal. Install once, then run offline.

```sh
python -m pip install '.[recovery-drill]'
python -B -m hum_local.recovery_drill
python -B -m unittest tests/test_recovery_drill.py
```

Use `--only family` or `--only research` on the rehearsal command to run either collection alone. A successful run prints the restored totals, the generation used and the outcome of the reader check. Treat an error, skipped dependency or missing result as an incomplete drill.

| Collection | First generation | Second generation | Expected recovery |
| --- | --- | --- | --- |
| [Family](shared-history-model.md) | Three sessions with receipt history, attribution, measurements and a pending observation | Empty history and one fewer reader | Three sessions, two original frames |
| [Research](artifact-catalog.md) | Seven provenance records, including objects held elsewhere or only documented | Empty catalog and one fewer reader | Seven entries, four local objects. Absent objects remain absent. |

### What the drill proves

1. The [rehearsal](../hum_local/recovery_drill.py) validates each manifest and its exact object inventory. It seals two generations with the optional `cryptography` library's Fernet API. Each collection gets a separate random key kept in memory for the run.
2. The second generation simulates a deletion that reached every live replica. The drill discards the original in-memory inputs and restores the first generation with the key. It checks the older reader list against a separate current list. Missing or malformed grants allow no access. The withdrawn reader stays excluded.
3. The drill writes the recovered manifest and digest-addressed objects to an isolated temporary directory. It rereads the files, compares the original manifest hash and lengths, verifies each object's digest and runs the appropriate collection validator. Matching complete manifest bytes retains the exact IDs, links, units and corrections.
4. The [tests](../tests/test_recovery_drill.py) also remove the manifests and objects of two disposable replicas. They exercise a wrong key, damaged token, incomplete inventory, unexpected fields, cross-collection restore and malformed permissions. Validation must fail before the caller receives a partial result.

**Limits.** This is a small same-host rehearsal. The entire snapshot fits in memory. A fresh process cannot recover these temporary keys. Reader IDs simulate a permission decision. No service enforces it. The prototype has no household enrollment, retention scheduler, live database snapshot, production key custody or offsite copy.

### Verification

December 25, 2026 on macOS 27.3 arm64, changes based on `2f41ae2`. Both collections passed together and separately. All eight recovery tests passed with CPython 3.14.8 and 3.11.18 using `cryptography` 51.0.1. In a separate same-Mac check, a controller supplied a disposable key over standard input to a writer, waited for it to exit, then supplied the same key to a fresh reader. For each kind, the writer called `seal` on the example and the receiver called `unseal` and `validate` on that generation. The manifest SHA-256 and object IDs matched in both directions between 3.14.11 and 3.11.18. That test retained the key only for the life of the controller.

## Plan for an independent restore

Before using real data, agree on the following operating choices. The cadence below is a starting proposal. Nothing here enables an automatic job.

| Decision | Proposed starting point |
| --- | --- |
| Backup set | Capture each collection separately with its manifest, referenced bytes, provenance, corrections, pending changes and historical permissions. Include unsynced device exports. Account separately for [iPhone omissions](iphone-coach.md#back-up-the-iphone-coachs-history) and [Android timed summaries](android-standalone-coach.md#move-a-recording-to-iphone-or-windows). Record exclusions and unavailable originals. |
| Custody | Keep three copies on at least two storage systems, including an encrypted copy offsite. Keep recovery keys separately available to authorized custodians. Exclude account credentials, signing keys, session material and raw logs. |
| Retention | Consider daily generations for a month and monthly generations for a year, plus a checkpoint after acquiring an irreplaceable artifact. Set separate retention policies for household records and restricted research. Keep the last verified recoverable generation until a replacement passes. |
| Failure handling | Report missed runs, unresolved references, failed verification and overdue restore checks privately. Record date, collection, generation and failure category. Keep the prior known-good copy and investigate before replacing it. |
| Restore | Rehearse quarterly and after format, storage or key changes. Keep the target isolated until verification and current permissions are settled. If permissions cannot be established, require fresh enrollment. |

**Next experiment.** Add a portable, synthetic transfer exercise. Store an encrypted generation and arrange separate test-key delivery. Shut down the source, restore on a clean second computer, verify the original manifest and every available byte, and compare reader decisions and output counts. Record source revision, platforms, evidence of independence and any failures. Running this command from scratch on both machines only proves that each can generate its own fixture.

Do not move family records, application packages, firmware or credentials for this test. Obtain separate authorization before any private recovery, storage enrollment or deployment. [Architecture and roadmap](shared-history.md#roadmap)
