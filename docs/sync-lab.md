# Two offline clients and a disposable relay

This is the first [Phase 4 experiment](https://github.com/qayshp/hum-local/issues/15). It uses two isolated SQLite journals, an in-process relay and the [Phase 2 synthetic exports](shared-history.md#first-offline-experiment). The program opens no listener, enrolls no real devices and accepts no input paths. Existing clients still work offline and exchange files manually.

For separate Python processes and a Windows peer, continue with [the process and SSH drill](sync-process.md). The original command below still runs in one process.

For the Family Coach review dialog, try [two offline edits](sync-conflict.md) and watch [sync and backup status](sync-status.md) for each client.

## Reproduce the experiment

From the repository root with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks) installed, run

```sh
python -B -m hum_local.sync_lab
python -B -Werror -m unittest tests/test_sync_lab.py
```

The [driver](../hum_local/sync_lab.py) uses the checked-in [processed fixture](../tests/fixtures/native-processed-v1.json) and temporary directories. A fresh run allocates different IDs and keys. Compare counts across runs and exact snapshots within one run.

1. Each client captures its own export offline. Both must opt in separately. The relay commits B's upload but its reply is dropped.
2. A sees three provisional sessions and a candidate match. Only A may confirm the synthetic brush aliases. Retrying B's upload leaves **three receipts, two sessions**. One session retains the historical person from A and the 8% coverage score from B. The other has the same timestamp, only 500 ms of motor time and no score.
3. Both clients edit the shared recording offline. An assignment and an explicit unassignment produce **one unresolved conflict**. A subsequent review references both edits. The clients must agree on every field, retain the entire decision history and have empty queues.
4. The relay revokes B. The old key can no longer fetch or upload changes. B opts out and exports a fresh [Phase 2 database](consolidation.md) with an identical view.

### Save the unresolved example for Family Coach

The optional output below keeps **one plaintext synthetic database** at step 3, before resolution. The demo still completes step 4 in its private working directory. From the source root, choose fresh private directories outside the checkout for the database and disposable key. In this example both sibling directories already exist.

```sh
python -B -m hum_local.sync_lab --save-conflict ../trial/history.sqlite
python -B -m hum_local.encrypted_history keygen ../keys/test.humkey
python -B -m hum_local.encrypted_history backup ../trial/history.sqlite ../trial/first.humbackup --key-file ../keys/test.humkey
python -B -m hum_local.encrypted_history verify ../trial/first.humbackup --key-file ../keys/test.humkey
python -B -m hum_local.encrypted_history restore ../trial/first.humbackup ../trial/check.sqlite --key-file ../keys/test.humkey
python -B -m hum_local.history_viewer --consolidated ../trial/check.sqlite
```

In the [read-only viewer](windows-quickstart.md#view-a-consolidated-family-database), expect two rows under Sessions. **Needs review** has two receipts and one 8% model score. **Unknown** has one receipt and no score. Close the window and remove only the disposable trial files when done. For another computer, verify and restore the same transferred generation with the corresponding separate key. See the [comparison record](encrypted-history.md#mac-to-windows-recovery).

## Exchange version 1

| Component | Rule in this experiment |
| --- | --- |
| Local journal | An ordered prefix of confirmed events followed by local pending work. Committing an event and its position is one transaction. The view derives from the journal, so a restart does not need a separate queue or cached view. Check the schema, role, sequence, IDs and log digest on read or replay. |
| Enrollment | Sharing starts disabled. A trusted test operator supplies a separate random Fernet key for each phone. The relay stores its fingerprint, household, profile set, expiry and revocation status. Keys stay outside the journals. Grant checks precede any history reply, including counts. The fixture includes a full roster, so a partial profile grant receives nothing. No research access exists. |
| Envelopes | Authenticated Fernet messages contain canonical JSON with direction, integer version 1, phone and synthetic household. Each request carries a random exchange ID, confirmed count, SHA-256 of that prefix and pending events. A reply returns the exchange ID and the entire ordered log. Only the latest outstanding request can be acknowledged with the same key. |
| Events | Each has a random UUID, origin, consecutive per-phone sequence number, base revision, action and body. A capture carries the assigned fixture bytes and its stable identity map. Match and assignment events carry [review evidence](consolidation.md#review-links-and-attribution). A correction names the edits it supersedes. Cross-receipt resolution requires a match visible to the author. |
| Retry and conflict | Identical operation IDs and bytes are idempotent. Changed evidence under a reused ID, a divergent confirmed prefix, a sequence gap, unknown versions and deletion requests fail. Independent edits survive arrival in either order. The relay and clients validate the entire batch and project it before commit. Local edits made while waiting stay pending. |
| Limits | Each phone has at most 128 events and 512 KiB of encoded event bytes including delimiters. Reserve space for both histories under a 2 MiB message limit. Reject an unexportable change before queuing it. Every transfer replays the entire small history, including originals. A truncated message must be retried in full. |

The lab trusts the local test operator, relay and test processes. Encryption here covers messages between functions. It does **not** protect the plaintext journals, hide sizes or timestamps, verify personal identities, or test a network connection. A key holder can construct messages for that phone. Keep the lab synthetic. Never use it as a household endpoint.

## Service loss and recovery

- Opting out stops new client exchanges and discards its pending reply. The journal and unsent edits remain available. Offboarding also requires revoking the grant at the relay and withdrawing its key. This blocks future exchanges. Prior exports and already delivered messages cannot be recalled.
- A relay restart requires the external keyring. An older database can contain obsolete grants. Open it isolated with an empty keyring. Reconcile access independently before supplying any keys. In the test a current keyring excludes the revoked phone. Restoring both obsolete grants and obsolete keys could restore access.
- `Client.materialize(new_path)` creates an ordinary plaintext database including local changes even without a relay. The [Phase 6 backup](encrypted-history.md) can protect that view. Restoring it preserves the evidence and decisions, without a queue cursor, device keys, grants or automatic reconnect. Resume from the original journal or a separate [encrypted journal generation](sync-recovery.md). The portable database alone cannot resume synchronization.

## Verification and next work

December 26, 2026, macOS 27.3 arm64, work begun at `b40c965` and integrated with the Surface viewer at `d994eb1` in [`8cbc19c`](https://github.com/qayshp/hum-local/commit/8cbc19c6bc386e7ab316300e2ad0e59f8edcb7fd). The demo and [16 lab tests](../tests/test_sync_lab.py) passed with CPython 3.11.18, 3.14.8 and 3.14.11 and `cryptography` 51.0.1. Tests include missed acknowledgements, restart, duplicate and out-of-order operations, interrupted messages, opt-out, changed scope, expired access, service loss and an encrypted restore with pending edits. An independent review reproduced mismatched keys after restart, a correction using a match the author had not seen, and unexportable or oversized edits. The lab now rejects each. A second review found two additional failure cases. The lab now rejects existing empty or incomplete journals and preserves orphan SQLite sidecars when asked to create a database. A missing path still starts a new lab. Keep the original journal if pending work matters.

The [process drill](sync-process.md) extends this baseline with a restart and an isolated relay restore. The [scoped relay](sync-permissions.md) and [recoverable journal](sync-recovery.md) add separate same-host experiments. Subsequent Mac to Windows trials verified [restricted views](scoped-dashboard.md#first-mac-to-windows-trial) and [recovery with pending edits](sync-transfer.md#first-mac-to-windows-transfer). Independent custody of grants and recovery keys remains open. Deletions, actual client enrollment and coaching during an outage remain open. A deployment or private-data pilot requires separate authorization.
