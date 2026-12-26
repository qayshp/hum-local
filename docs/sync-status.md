# Read the synthetic dashboard status

The [Family Coach dashboard](family-dashboard.md) can show pending changes, the last successful sync and backup status for one open [synthetic journal](sync-lab.md). This is a [Phase 5](https://github.com/qayshp/hum-local/issues/16) experiment for a fully authorized client. An ordinary history snapshot has no queue or record of these operations. Its footer stays unavailable or unknown.

Try [the interactive journal demo](sync-conflict.md#try-a-correction-in-family-coach) with fictional data. Verify a backup while an edit is pending, then sync. The new confirmed position makes that backup stale even if all pending edits have arrived.

## What the footer means

- **This session** covers one open client. This remains the demo default. Reopening a journal preserves its queue. Sync time and backup status start as unknown again.
- **Local journal** is an opt-in mode that retains evidence across restarts. A portable restore starts with its recovered queue and unknown status.
- **Pending** counts local events awaiting confirmation, including events whose replies were lost. A successful exchange can still leave an edit pending if someone made it during that exchange. Zero says nothing about changes on another client.
- **Last sync** shows the computer's UTC time (marked `Z`) when the client accepted a reply. A failed attempt leaves the last success visible. There is no time estimate from files or journal revisions.
- **Backup verified** means a [client recovery archive](sync-recovery.md) restored into a fresh temporary database with identical ordered events, confirmed position and sharing disabled. The check reopens that database and removes the temporary copy. It leaves the live client and its sharing preference alone.

The latest backup attempt determines the status. A refresh compares the current journal and both local recovery files with the verified generation.

| Backup status | Interpretation |
| --- | --- |
| Verified | Both files still match and the journal has the same events and confirmed position. |
| Stale | The journal changed. Even confirmation of an existing pending event moves the recovery position. |
| Missing | The archive or key is absent at the supplied location. A key moved to separate storage can cause this. |
| Changed | The archive or key now has different contents. |
| Check failed | A recovery file could not be checked, for example because access was denied. |
| Failed or interrupted | The latest attempt has no recorded success. A crash during verification can leave a usable but unverified file. Keep earlier verified generations. |
| Unknown | Evidence is unavailable, the journal is unreadable or no file locations were supplied after restart. |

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

## Recheck status after restarting

For a disposable full journal, use `ClientStatus(persistent=True)` in the controller above from the first sync or backup onward. When reopening that same journal, supply the archive and separate key locations from a trusted local selection. Omitting them keeps backup status unknown until evidence is available.

```python
from hum_local.sync_lab import Client
from hum_local.sync_status import ClientStatus

with Client(journal_path, "A") as reopened:
    status = ClientStatus(persistent=True, backup_files=(destination, key_file))
    print(status.describe(reopened))
```

Check that the journal exists first. The synthetic `Client` constructor creates an empty database if the path is missing.

The first persistent operation adds an optional `local_status` column to the client journal's `lab` row. Reading the status alone leaves the schema unchanged. The row records the synthetic household and client, attempt state, UTC success time, accepted cursor and confirmed history fingerprint. A successful backup adds the archive and key fingerprints, cursor and digest of the whole ordered log. Paths and keys stay out of this row. The shared log, service projections and portable recovery format exclude it. A raw copy of the SQLite file retains the row.

Each attempt is marked before the operation. An interrupted or superseded attempt cannot publish a new success. A prior sync time remains visible only while its confirmed position and history prefix still match. An interruption after accepting the reply can therefore leave a correct queue and an unknown time. Refresh recomputes the pending count, checks both supplied files, reopens the authenticated archive and compares its journal with the recorded evidence. Both new unsent edits and changed confirmation positions make the backup stale. This status describes one local client. It cannot establish the service's current writer, detect rollback of all copies together or prove an independent recovery date.

## Discard a stale restricted reply

The [integrated Mac and Surface trial](sync-service.md#integrated-restart-and-restricted-delivery) combines restart evidence with a Windows Tk viewer. It checks both an obsolete writer and a changed assignment before the service releases a response.

The [delivery tests](../tests/test_sync_delivery.py) use the [synthetic service](sync-service.md) and a [restricted reader](scoped-dashboard.md) in a separate local process. At revision four it sees the scored 16-second session. A full client moves that session to the other person after the service renders the next reply. The grant stays unchanged. The service refuses to return the stale reply. The reader receives an unavailable signal, then requests a fresh view at five and gets zero sessions, people and brushes.

Moving the session away and back brings the dashboard to its original contents at six. The earlier render still fails because the service checks the exact decision. Revocation without a history change and expiration during rendering also block release. These tests exercise the service's final check before returning from `query` and a headless reader using private process pipes. They leave delayed transport after that return untested. Before adding a network transport, change an assignment while delivery is queued and require the transport to discard the queued projection and request a fresh one. A previous delivery cannot be recalled.

## Repeat the checks

Use Python 3.11+ with the [recovery-drill extra](../CONTRIBUTING.md#component-checks) from the source checkout. The [status tests](../tests/test_sync_status.py) use only temporary files, disposable keys and the in-process relay.

```sh
python -B -Werror -m unittest tests/test_sync_status.py tests/test_sync_delivery.py tests/test_sync_lab.py tests/test_sync_recovery.py tests/test_scoped_dashboard.py tests/test_sync_permissions.py tests/test_sync_service.py
```

On December 26, 2026, Windows 11 ARM64 with CPython 3.12.10 and cryptography 51.0.1 ran these 82 synthetic tests on the changes based on `14d4ae1`. **81 passed** including all eight restart and four delivery tests. The existing open-file replacement test skips on Windows because SQLite holds the file open. A fresh Python process recovered the prior UTC time, one pending edit and verified status with the original archive and key. Confirming the edit changed pending to zero and made the backup stale. Replacing a file without changing its size or modification time was detected. The test used disposable journals and no external service.

On December 26, 2026, Windows 11 ARM64 with CPython 3.12.10 and cryptography 51.0.1 passed all 38 tests on the changes based on `329fdf8`. The 12 status checks include lost replies, revoked access, edits during sync, missing or replaced recovery files, a mismatched restore and uncommitted changes. These checks exercise the synthetic client and status text. They do not establish network availability or recovery of real records.
