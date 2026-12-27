# Run the synthetic household service

The [service adapter](../hum_local/sync_service.py) implements the first local part of the [household design](household-service.md). Two full reviewers can sync invented records and a restricted viewer can request a current dashboard. The service keeps its state across calls and process exits. The rehearsal owns temporary stores and removes them when finished. It starts no listener and accepts no household data paths.

For the separate temporary listener and two clients exchanging the same synthetic history over HTTP on one computer, see the [loopback trial](sync-http.md).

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

### Restricted reader after review

The same command now continues after seven with a fresh Windows or local B process. It receives only a dashboard for the second person. A fresh full client A pulls the confirmed journal, disables sharing and queues an unassignment. It verifies a backup while that correction is pending. Reopen A and require the same [local status](sync-status.md#recheck-status-after-restarting) with one pending edit, a known sync time and a verified backup.

The [independent Windows control](publication-windows.md) could still read from an obsolete host if it trusted only its local files. To check the actual service during a read, the driver changes the active writer after rendering B's next dashboard. Authorization must fail before release, and the viewer must clear even though history and grants did not change. Fetching again from the new coordinator should show the same scored session.

During the next refresh, A submits the unassignment. The viewer must clear again, then show zero sessions on a fresh request. A reaches revision eight with no pending work and a stale backup. The full reviewers' matched evidence at seven belongs to the earlier stage. B has no full journal in this last process.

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

## Mac and Surface result

December 26, 2026 · [`14d4ae1`](https://github.com/qayshp/hum-local/commit/14d4ae18d2154d72dd529b7a33f5974b00597e36). A clean Mac source archive ran the service on macOS 27.3 arm64 with CPython 3.14.11, SQLite 3.55.0 and Tk 9.0. The Windows 11 ARM64 peer ran CPython 3.12.10, SQLite 3.49.1 and Tk 8.6. Both used cryptography 51.0.1 and Bleak 3.1.0. Windows verified the SHA-256 of the transferred source archive before extraction. Both workers reported normalized module digest `2c497f2113c80ffc45a5fe77ed75f466b7a3e14ef9fd7e274b5d1a072e984848`.

The driver used the Tk option and a trusted SSH channel to the staged Windows worker. The first encrypted capture resumed after reopening the service on the Mac. Both reviewer dialogs ran with synthetic confirmations. The replacement used a new directory on that same Mac, with writer epoch two and permission revision two. The previous writer failed both a request and a reopen. B never received its first reply at five, retried against the successor and converged with A. The Windows worker workspace was empty after the run.

| Confirmed state | Revision | Sessions per person | Open disputes | Decisions | Pending per client |
| --- | ---: | --- | ---: | ---: | ---: |
| Before offline edits | 4 | 1 and 1 | 0 | 2 | 0 |
| Retry after takeover | 6 | 1 and 0 | 1 | 4 | 0 |
| Reviewed by A | 7 | 1 and 1 | 0 | 5 | 0 |

The final two sessions retained three receipts and the single 8% score. Both clients and the service agreed on the ordered history. Both clients matched the following SHA-256 values. New identities can change hashes between runs.

| Evidence at seven | SHA-256 |
| --- | --- |
| Ordered journal | `c5beb394e74ca4ba1e9cf90ea47e7075c3304704ae02d693fddd7dc42b62c7c0` |
| Projected history | `61c1192e36be48025ed9fc023b4720cd186d8f70b57fee7be1e6dd86ce7322c6` |
| Portable ZIP | `4c5488f162d2547bbdb802c9424277faf400c39fd207f82ddde1c95ebd80bbac` |
| Dashboard rows and labels | `99a5f02b621c778bb087cb0555e2c1f84636256aa1fddde1e780988b6df290d6` |

### Regression checks

At `14d4ae1`, a clean Mac archive passed 697 tests without skips on CPython 3.14.11. The 33 focused checks then present and the Tk run passed on Mac 3.11.18 and 3.14.11 with warnings treated as errors. All four abrupt worker exits preserved the expected side of the commit. The upload and its retry produced one accepted operation. A committed revocation still prevented sync and reads with the old key.

Review reproduced a takeover that could retire the working host after the successor lost its writer file or staging database. The replacement must now verify both before publication. A separate test advanced the clock after assembly. An expired upload could publish while its grant was still valid. The final decision now requires the same unexpired token. The [service tests](../tests/test_sync_service.py) also cover a permission change during staging, a competing writer, revocation after commit, a reassignment during dashboard rendering and incomplete conflict review.

Mac 3.11.18 and 3.14.11 each passed 146 sync, ten scoped and five earlier Windows regression checks with warnings treated as errors. The headless trial passed on both. These checks overlap the full suite. Windows passed 215 of 216 focused checks, including the service crash tests. Windows locks the open SQLite file, so the existing [live file replacement test](../tests/test_sync_permissions.py) skipped there. The Windows run used `python -B -s -X utf8 -Werror -m unittest discover -s tests -p PATTERN` with each of `test_custody_windows.py`, `test_coordinator_windows.py`, `test_recovered_review.py`, `test_sync*.py`, `test_scoped*.py`, `test_assignment_review.py`, `test_dashboard*.py`, `test_consolidated*.py`, `test_consolidation.py`, `test_reported_duration.py`, `test_activities.py`.

## Integrated restart and restricted delivery

December 26, 2026 · [`f900027`](https://github.com/qayshp/hum-local/commit/f90002707a2d32b9177c45b4401b39a361c9f753) incorporates the Surface's [`ecd5160`](https://github.com/qayshp/hum-local/commit/ecd51606c7b20177859cddc3491a784292291235). We repeated the trial on the same Mac and Surface environments above. The verified source had normalized module SHA-256 `3b4f3eff288db105cb602825304f653c49e6a5d4745ab3faa6bcd957fd992c52` on both machines. After two full reviewers converged at seven, the Windows worker exited. A new Windows process opened the restricted Tk dashboard.

| What changed on the Mac during rendering | Windows result |
| --- | --- |
| The active writer advanced from epoch two to three. History and grants stayed identical. | The stale refresh failed and the window cleared. A new request showed the one authorized measured session again. |
| A's pending unassignment committed at eight. Permissions stayed identical. | The window cleared again. A new request returned zero sessions. |

Before the second refresh, A reopened with the same local sync time, one pending correction and a verified backup. Confirming the edit reduced pending work to zero and changed that backup to stale. This is the expected result even when the ordered events are unchanged. The saved confirmation position is now behind.

The two interruptions occur inside the Mac service before it releases the reply. SSH connects the test driver to the Windows reader. There was no test of withholding a message already released into a network queue. The earlier Windows [interrupted publication control](publication-windows.md) used its own writer check and removed a temporary host directory. Here both takeovers used the service's actual decision file on a running Mac.

A clean archive passed all 714 Mac tests without skips on CPython 3.14.11. The same 62 focused tests passed with warnings treated as errors on Mac 3.11.18, Mac 3.14.11 and Windows 3.12.10. On Windows we ran discovery separately for each filename. The worker temporary directory was empty after verification.

```sh
python -B -Werror -m unittest tests/test_sync_status.py tests/test_sync_delivery.py tests/test_publication_windows.py tests/test_sync_service.py tests/test_sync_service_crash.py tests/test_sync_upload.py tests/test_sync_conflict.py
```
