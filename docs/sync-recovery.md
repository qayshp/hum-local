# Recover a lost sync client

This disposable [Phase 4](https://github.com/qayshp/hum-local/issues/15) drill tests the client queue for [Phase 6](https://github.com/qayshp/hum-local/issues/17). The [portable history backup](encrypted-history.md) preserves a local view with decisions. **Resuming a queue also requires its original operation IDs, order and confirmed position.** Use only [synthetic clients](sync-lab.md) here.

If a second reviewer changed the same session, see [recovery with a conflicting correction](sync-loss.md). That trial keeps the encrypted generation on the peer while the recovery key stays with the operator.

## Run the drill

From the source checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks), run offline.

```sh
python -B -m hum_local.sync_recovery
python -B -Werror -m unittest tests/test_sync_recovery.py
```

The [driver](../hum_local/sync_recovery.py) accepts no input files. It uses temporary directories and disposable keys.

1. Both clients confirm the two fixture exports and one alias match. The relay commits B's first assignment but B misses the reply. B then records a second assignment offline. **B has three confirmed and two pending events. The relay has four confirmed events.**
2. Back up B, discard its entire client directory and revoke its enrollment at the relay. Recover to a fresh path. Compare the ordered journal, projected view and portable ZIP with the pre-loss checkpoint, including both conflicting decisions. The replacement starts with sharing disabled.
3. Opt in explicitly. The old reply and revoked key must fail. The operator authorizes a replacement with a new key for the same synthetic phone and full roster. The old key must still fail. Retry twice and synchronize A.
4. Require both clients at **revision five with empty queues**, three receipts, two sessions and one unresolved review. The three [checkpoint hashes](../hum_local/sync_evidence.py) must still match the pre-loss values. This checks that retry adds the unsent operation exactly once and retains the first decision without duplicating it.

## Recovery boundary

Recovery into an operator's isolated directory and releasing the result to a replacement client require separate decisions. The [combined permissions drill](sync-permissions.md#when-a-client-is-lost) rejects a release under a reduced grant or a conflicting phone history. A complete backup may expose people the current reader can no longer access. Withhold it from restricted devices.

- `keygen(key_file)` creates a new random 256-bit recovery key. `backup(client, destination, key_file)` reads one committed SQLite transaction. It validates the journal and seals canonical JSON with AES-GCM, an authenticated versioned header, a random 12-byte nonce and a 16-byte tag. The lab limits each archive to 2 MiB. The recovery key format is distinct from enrollment and consolidated history keys.
- The v1 archive includes phone, synthetic household, full profile set, cursor, confirmed prefix digest, whole log digest and all ordered events with original fixture bytes. It excludes credentials, grants, exchange nonces and opt-in state. `restore(archive, destination, key_file, phone=...)` checks the expected identity, digests, dependencies, pending origin and original evidence. It stages a private plaintext database, reopens it and verifies the exact events, cursor and disabled state before publishing. Existing destinations and SQLite sidecars block restoration.
- Recovery works offline. It neither revokes the lost device nor authorizes a replacement. The operator must separately withdraw the lost device's grant, verify the current access decision and issue a new enrollment key. Use the original logical phone ID so retries have the right origin. Never let two writers continue the same queue independently.
- The trusted operator controls the test journals and keys. Anyone holding the recovery key and archive can read or replace that snapshot. The format exposes file size and version and cannot identify the newest generation. Changes after capture may be absent. Keep previous verified generations and [retain recovery keys independently](recovery-drill.md#plan-for-an-independent-restore).

## Verification

December 26, 2026, [`06af80d`](https://github.com/qayshp/hum-local/commit/06af80d5159170bb0f6f9b1c304e3672ccdedc17), macOS 27.3 arm64, CPython 3.11.18 and 3.14.11 with cryptography 51.0.1. Both ran the drill and passed [ten focused tests](../tests/test_sync_recovery.py). They cover an in-flight edit, uncommitted work, damaged evidence, incorrect keys and scope, reordered or truncated events, stale sidecars and failed writes or reopen checks. In a separate same-Mac run, Python 3.14.11 wrote one confirmed capture and one pending decision. With both original client and relay directories gone, a fresh Python 3.11.18 process restored them offline with matching journal, view and ZIP hashes and sharing disabled.

### Replacement in a fresh process

A further same-Mac check used the [four-event household](sync-permissions.md#when-a-client-is-lost) in a clean Git archive. Python 3.14.11 backed up B at confirmed revision four with two pending edits. The first had reached the relay and lost its reply. The second had never been sent. The operator removed the original client directory, revoked B, issued a new key and closed the relay. A fresh Python 3.11.18 process reopened the relay with current permissions and provisioned a replacement into a new directory. The replacement started with sharing disabled. After opt-in it retried twice. A then synchronized on 3.14.11.

The journal, view and ZIP hashes matched before loss, after recovery and after both clients reached revision six. The two pending edits became confirmed. One attribution conflict remained for human review. These run-specific SHA-256 values record that comparison.

| Evidence | SHA-256 |
| --- | --- |
| Ordered journal | `8a5ae9de97445ce6b6c31f9d924ff0d4d2fde4e9a63d2e1423925ff510c7b652` |
| Projected view | `eea1556b97d00155ffeb8bf4fbd1c1fcb69fc63bf0e11aa515a4ea714b1f04bf` |
| Portable ZIP | `ce35c2dce3bc2f4404f5d3f1350eef93825ab07363a9c3bd3e81105355f2bbe3` |

To repeat the logical sequence in one interpreter use `python -B -m unittest tests.test_sync_permissions.ScopedTests.test_replacement_resumes_lost_ack_and_unsent_edit_after_explicit_authorization`. To repeat the process boundary, start a second interpreter for provisioning and B's two exchanges, using its fresh enrollment key through a private pipe. Keep A, the history, the current permissions file, recovery archive and recovery key available separately. Do not transfer an old client directory or pass key bytes as arguments.

This tests synthetic recovery on one host. The [subsequent Windows replacement](sync-transfer.md#first-mac-to-windows-transfer) repeated the checks on a second computer under the same operator. Actual offsite retention, independent key custody and a real device replacement remain untested.
