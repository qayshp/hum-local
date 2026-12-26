# Run the synthetic household service

The [service adapter](../hum_local/sync_service.py) implements the first local part of the [household design](household-service.md). Two full reviewers can sync invented records and a restricted viewer can request a current dashboard. The service keeps its state across calls and process exits. The rehearsal owns temporary stores and removes them when finished. It starts no listener and accepts no household data paths.

## Repeat the checks

From a clean source checkout use Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks). Only the last two examples require Tk and a display. Keep the worker pipes private.

```sh
python -B -Werror -m unittest tests/test_sync_service.py tests/test_sync_service_crash.py tests/test_sync_upload.py tests/test_sync_conflict.py
python -B -m hum_local.sync_trial --service-only
python -B -m hum_local.sync_trial --service-only --gui
```

For a second computer, follow the [Windows workspace instructions](sync-process.md#repeat-with-a-windows-peer) with an existing trusted SSH alias and the same source on both hosts. Use a new workspace. The host runs the service and client A. Windows runs reviewer B over the existing private worker channel.

```sh
python -B -m hum_local.sync_trial --service-only --gui --windows-ssh test-host hum-trial-01
```

The [driver](../hum_local/sync_service_trial.py) interrupts the first capture upload, reopens the service, checks the offset, repeats a chunk and completes twice. No partial history should appear. The [two reviewers](sync-conflict.md) then edit offline from revision four. B's upload commits at five, the reply is lost and a successor takes over. The old service must be denied live and on reopen. A uploads and B retries. Require one dispute at six, an explicit review citing both decisions at seven, equal journal, projection, portable ZIP and dashboard hashes, and no pending edits. The final dashboard must match the starting dashboard.

## Which changes survive

Each service root holds a writer ID, upload staging database and private generation directories. A generation contains a history journal and permission database. A separate SQLite file outside that root selects **one** active generation. Its decision binds collection, writer, writer generation (epoch), history revision and digest, and permission revision and digest. A grant can change without a single history event. Disposable enrollment keys stay with the operator outside these stores.

1. Verify the active writer, the selected files, the complete event sequence and the grants against that decision. A missing input stops the operation. Never pick the newest folder or initialize an empty replacement automatically.
2. Make a private SQLite backup of the committed pair. Apply the [lab protocol](sync-lab.md#exchange-version-1) to that copy. Validate the resulting evidence before making a candidate available. An unchanged retry keeps the same decision.
3. Under a SQLite write lock, compare the entire previous decision, recheck authorization and verify the candidate. A competing edit, revocation or takeover invalidates the proposal. The service can refuse a raced request. The client keeps its pending work and may retry with current access.
4. The commit in the separate decision database publishes the change. An interruption before it leaves the old generation active. An interruption afterward leaves the new one active even if no reply arrived. Revalidate before returning an exchange or rendered dashboard. If the head changed during rendering, discard the response and require a fresh request.

A planned takeover copies the current committed pair to an empty root and advances the writer identity and epoch under the same decision lock. Both roots need access to the same authority. An old process waking up cannot use that authority again. Incomplete transfers must restart after takeover. [Loss of the coordinator and its files](sync-custody.md) is a different experiment.

The service independently reconstructs each new assignment's base revision plus that writer's earlier queued changes. It checks all active decisions across the matched recording's receipts. This closes a gap found in review where a lower-level client could omit a visible decision and make a dispute disappear. A genuine concurrent edit outside the writer's view remains a separate decision.

## Transfer and access boundaries

The [upload store](../hum_local/sync_upload.py) stages a complete encrypted lab request, including any original bytes. Declare its size and SHA-256. Every chunk rechecks the collection, device key and full grant. Resume from the stored offset and repeat only identical bytes. A gap, overlapping extension, expired upload or mismatched digest cannot publish. Finishing submits the verified token through ordinary exchange. Retry a completed upload while it remains available, or send the same pending operations under a fresh nonce.

The store permits 64 reservations totaling 16 MiB, at most 2 MiB per request and 64 KiB per chunk. Each expires one hour after creation. Expired rows are reclaimed on the next successful reservation. These limits cover staged tokens. Changes still use the lab's bounded complete history.

A narrowed grant allows only the [dashboard projection](scoped-dashboard.md#what-the-reader-receives). The older scoped lab has additional read operations. This service denies those to restricted viewers, even for visible rows. Previously delivered full copies cannot be withdrawn.

## What remains experimental

- [Crash tests](../tests/test_sync_service_crash.py) abruptly stop a spawned process on either side of the commit for both uploads and revocations. They do not simulate power loss, lost directory writes or a failing disk.
- The authority is a separate local file under the same operator. Restoring that file and its matching historic stores together can still revive an old decision. Independent custody and a surviving current pointer remain essential.
- Generation files contain plaintext synthetic history. Old generations and candidates whose publication is uncertain are retained. The test workspace bounds their lifetime. Storage reclamation, encrypted offsite copies and operating limits need separate design and tests.
- The lab fixes two client identities and a synthetic collection. Local calls and trusted administration stand in for pairing and a network API. There is no background sync, installer, production enrollment, independent object download or automatic failover. Keep real records and device credentials out of this trial.
