# Rehearse an offline recovery

This [phase 6 prototype](https://github.com/qayshp/hum-local/issues/17) tests whether a generation captured **before a deletion** can supply the missing records and originals. The command generates fictional collections in memory. It accepts no backup paths, account details or keys. It leaves no usable backup of your data.

For a **Phase 2 database or ZIP**, use [encrypted history](encrypted-history.md). Its separate command can retain and verify a generation with a supplied key file. Run `python -B -m hum_local.encrypted_history demo` from the checkout to test the two-phone collection. The family and research examples below have their own in-memory format and disposable keys.

For a synthetic client with pending transfers, use the separate [lost-client drill](sync-recovery.md). It preserves the queue and confirmed position. [Current grants](sync-permissions.md) remain outside both backup formats.

## Run on a Mac or Windows PC

Use Python 3.11 or later in an [isolated environment](../CONTRIBUTING.md#component-checks) from the repository root. Install the same optional dependency for all three recovery examples. Install once, then run offline.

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

## Mac to Windows restore

**December 25, 2026 Pacific time, [`6f5ba69`](https://github.com/qayshp/hum-local/commit/6f5ba698cab56f8aee98707c3ea83764c9fcb5da).** Both synthetic collections were recovered on a different computer. The Mac writer used CPython 3.14.11 on macOS 27.3 arm64. The Surface reported Windows 11 ARM64 build 26300 and native CPython 3.12.10. Both used `cryptography` 51.0.1.

1. The Mac put a fresh random marker in one fictional family name and one research origin. It recorded the expected hashes below before delivery. An initial shell quoting error prevented the first transfer. The writer discarded that attempt and generated a fresh pair.
2. The Mac sent the two encrypted generations and then their two disposable keys in separate SSH sessions to different temporary directories on the Surface. Both used the same trusted transport. The writer exited. No source files or recovery service on the Mac were available to the reader. The Mac itself remained online.
3. The Surface operator disabled fixture generation and used only the delivered files. A second Windows process read back the two manifests and six objects from new directories. The Mac compared all ten independent SHA-256 results with the sender record. **All ten matched.**
4. The Surface reported that wrong keys, wrong collections, altered and truncated snapshots failed. Only the retained reader remained eligible. Missing or malformed grants enabled nobody. The receiver removed the disposable keys, snapshots and recovered files.

The family still had five receipts, three sessions, eight measurements, one correction and one pending observation. Zero and unknown values remained distinct. Research retained seven provenance entries, four local objects and five backup gaps. The two unavailable files stayed unavailable.

<details>
<summary>Matching synthetic SHA-256 values from both hosts</summary>

| Kind | Item | SHA-256 |
| --- | --- | --- |
| family | Encrypted generation | `d0f204ce48860d3cd62c1f033ec8860a69aafba0c2ca570f1a63b182258b4ddd` |
| family | Manifest | `222ded9d277fdfc3b56bd0a41364bd5cbb97137abccb3062b9939b50f1379ebf` |
| family | Object 1 | `1fcafec72a24d0a00c1937d63ce7bd1c2bde95f91d525405d47a004143f165aa` |
| family | Object 2 | `c5a011f0997120c1a6158b53af49347f22aae94f0231edeaffb5c9459815f022` |
| research | Encrypted generation | `2094bd0f7dabb304f0c4d4c5bf4062f61eda20c09d4e1bc5f86572286292f8dc` |
| research | Manifest | `635fc0058ae9b610e17532254f647d628d7f809a32a4b8ebfa11fa3225dd0c19` |
| research | Object 1 | `3bb94220e36669b65518177a154df91085520e21bca77393fd6be0d410b1eb3a` |
| research | Object 2 | `476536581c65e2fb2f99e176e68c4480e1fdf35fe4e140933a6c31c22078e58a` |
| research | Object 3 | `a65da50565dc993b5bc4edc5e62f75ebefd028d7ef2f118e408ce8965a916431` |
| research | Object 4 | `c05d8da908e47578a77c4a51f359ca62c2d6fd31f94fd47cf1d62ee222124f57` |

</details>

These hashes identify this run only. A new run uses different keys and markers. To repeat, agree on synthetic inputs, record the sender hashes before transfer, and deliver the key separately. Disable the receiver's fixture builder. Compare the exact received snapshot, recovered manifest and each original with the sender record, then remove the temporary material. Use independent key custody before considering real backups.

Two Windows findings informed follow-up changes. ZIP creator metadata now uses the same value on both platforms. The local deletion drill now checks that history and artifact metadata are gone as well as the original bytes. Only the research store definitions are intentionally retained.

## Plan for an independent restore

Before using real data, agree on the following operating choices. The cadence below is a starting proposal. Nothing here enables an automatic job.

| Decision | Proposed starting point |
| --- | --- |
| Backup set | Capture each collection separately with its manifest, referenced bytes, provenance, corrections, pending changes and historical permissions. Include unsynced device exports. Account separately for [iPhone omissions](iphone-coach.md#back-up-the-iphone-coachs-history) and [Android timed summaries](android-standalone-coach.md#move-a-recording-to-iphone-or-windows). Record exclusions and unavailable originals. |
| Custody | Keep three copies on at least two storage systems, including an encrypted copy offsite. Keep recovery keys separately available to authorized custodians. Exclude account credentials, signing keys, session material and raw logs. |
| Retention | Consider daily generations for a month and monthly generations for a year, plus a checkpoint after acquiring an irreplaceable artifact. Set separate retention policies for household records and restricted research. Keep the last verified recoverable generation until a replacement passes. |
| Failure handling | Report missed runs, unresolved references, failed verification and overdue restore checks privately. Record date, collection, generation and failure category. Keep the prior known-good copy and investigate before replacing it. |
| Restore | Rehearse quarterly and after format, storage or key changes. Keep the target isolated until verification and current permissions are settled. If permissions cannot be established, require fresh enrollment. |

**Next experiment.** Test recovery from separately retained storage with durable test-key custody and the primary computer powered off. Include an earlier [encrypted database generation](encrypted-history.md) and the original two collections. A fresh demo on each machine cannot establish this. The transfer above measured portability with temporary files and an available operator.

Do not move family records, application packages, firmware or credentials for this test. Obtain separate authorization before any private recovery, storage enrollment or deployment. [Architecture and roadmap](shared-history.md#roadmap)
