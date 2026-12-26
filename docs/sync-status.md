# Read the synthetic dashboard status

The [Family Coach dashboard](family-dashboard.md) can show pending changes, the last successful sync and backup status for one open [synthetic journal](sync-lab.md). This is a [Phase 5](https://github.com/qayshp/hum-local/issues/16) experiment for a fully authorized client. An ordinary history snapshot has no queue or record of these operations. Its footer stays unavailable or unknown.

Try [the interactive journal demo](sync-conflict.md#try-a-correction-in-family-coach) with fictional data. Verify a backup while an edit is pending, then sync. The new confirmed position makes that backup stale even if all pending edits have arrived.

## What the footer means

- **This session** covers one open client. Reopening a journal preserves its queue. Sync time and backup status start as unknown again.
- **Pending** counts local events awaiting confirmation, including events whose replies were lost. A successful exchange can still leave an edit pending if someone made it during that exchange. Zero says nothing about changes on another client.
- **Last sync** shows the computer's UTC time (marked `Z`) when the client accepted a reply. A failed attempt leaves the last success visible. There is no time estimate from files or journal revisions.
- **Backup verified** means a [client recovery archive](sync-recovery.md) restored into a fresh temporary database with identical ordered events, confirmed position and sharing disabled. The check reopens that database and removes the temporary copy. It leaves the live client and its sharing preference alone.

The latest backup attempt determines the status. A refresh compares the current journal and both local recovery files with the verified generation.

| Backup status | Interpretation |
| --- | --- |
| Verified | Both files still match and the journal has the same events and confirmed position. |
| Stale | The journal changed. Even confirmation of an existing pending event moves the recovery position. |
| Missing | The archive or key is absent at its original location. A key moved to separate storage can cause this. |
| Changed | The archive or key now has different contents. |
| Check failed | A recovery file could not be checked, for example because access was denied. |
| Failed | The latest backup attempt failed during creation or verification. Keep earlier verified generations. A file left by a failed check is unverified. |
| Unknown | No backup attempt has been observed in this session, or the journal cannot be read consistently. |

These checks say nothing about independent custody, offsite copies, permissions to release the archive or recovery after loss of this computer.

## Connect one live client

Create one [`ClientStatus`](../hum_local/sync_status.py) per open `sync_lab.Client`. Use an explicitly enrolled, opted-in synthetic client and a separate disposable key from `sync_recovery.keygen`. The following calls belong in the controller for that client's dashboard.

```python
from hum_local.sync_status import ClientStatus

status = ClientStatus()
pane.set_status(status.describe(client))

# On an explicit sync request
try:
    status.sync(client, relay, enrollment_key)
finally:
    pane.set_status(status.describe(client))

# On an explicit backup request with a fresh destination
try:
    status.backup(client, destination, key_file)
finally:
    pane.set_status(status.describe(client))
```

Refresh the footer after a local edit as well. Both operations propagate exceptions to the caller. Display a generic failure message and the refreshed status. Raw errors can include file paths. The status object keeps local paths and fingerprints in memory for comparison. It retains no key bytes. Refresh reads the committed journal and checks the files locally, without contacting a relay. Use a fresh status object after closing or replacing a client. Never attach a full client's queue to a restricted view.

## Repeat the checks

Use Python 3.11+ with the [recovery-drill extra](../CONTRIBUTING.md#component-checks) from the source checkout. The [status tests](../tests/test_sync_status.py) use only temporary files, disposable keys and the in-process relay.

```sh
python -B -Werror -m unittest tests/test_sync_status.py tests/test_sync_lab.py tests/test_sync_recovery.py
```

On December 26, 2026, Windows 11 ARM64 with CPython 3.12.10 and cryptography 51.0.1 passed all 38 tests on the changes based on `329fdf8`. The 12 status checks include lost replies, revoked access, edits during sync, missing or replaced recovery files, a mismatched restore and uncommitted changes. These checks exercise the synthetic client and status text. They do not establish network availability or recovery of real records.
