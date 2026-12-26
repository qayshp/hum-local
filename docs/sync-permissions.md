# Change profile access while a device keeps its key

[Phase 4](https://github.com/qayshp/hum-local/issues/15) needs an access decision that can change independently of a client's enrollment key and of the history being restored. This experiment uses two fictional people with the same name, two clients, a local relay and a separate current permissions database. It runs on one computer without a network service.

## Reproduce the test

From the source checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks), run

```sh
python -B -m hum_local.sync_permissions
python -B -Werror -m unittest tests/test_sync_permissions.py tests/test_sync_projection.py
```

The [driver](../hum_local/sync_permissions.py) uses the [two original exports](shared-history.md#first-offline-experiment). After the alias match, a fourth event assigns the previously unknown 500 ms recording to the first person. The 16,000 ms recording belongs to the second person and has one 8% model score. The brush default points to the first person. Names and defaults cannot settle the access decision.

Both clients start with both profiles. Save the relay history **before** narrowing B to the first person. Keep B's enrollment key unchanged. Repeat the reads on both the live relay and the restored copy, using the same independent permissions store.

| Request from B | Before narrowing | After narrowing, including after restore |
| --- | --- | --- |
| List and totals | Two sessions, one scored | One 500 ms session, none scored |
| Read the retained session's original frame | Allowed | Only the selected verified frame |
| Fetch the second session by known ID | Allowed | Denied, including with the allowed profile as a filter |
| Read the second session's surfaces | 16 estimated zone times | Denied |
| Fetch the second session's original sensor frame | Allowed | Denied |
| Request totals for the second person | One scored session | Denied |
| Export the whole history, including an earlier revision | Allowed | Denied |
| Exchange full journal events, including a previously prepared upload | Allowed | Denied |

A still has both profiles and can synchronize. A refused upload stays pending and exportable locally. A prior full copy at B is still readable. Changing a grant cannot erase earlier downloads, recall already delivered replies or make a complete archive safe to share.

## How each request is checked

- The [original lab](sync-lab.md#exchange-version-1) still uses a full-roster exchange. `ScopedRelay` binds a new history to a separate SQLite permissions file using a random collection ID. A history-only snapshot contains no grant table. The original relay cannot open that journal. The operator supplies disposable keys separately.
- The relay attaches the current file for each connection. Each exchange and query checks the current grant, expiry, household, key fingerprint and profile scope in a transaction. Committing changes updates the history digest in the attached store. A missing or replaced authority, a different collection or a stale history digest blocks access. This also prevents a historical assignment from becoming current by restoring old history. Use the main SQLite database backup API for the history copy. Keep the current permissions file outside that rollback.
- A request and its response use distinct authenticated message types and an exchange nonce. [Selection on the relay](../hum_local/sync_projection.py) follows the current assignment and installation-scoped profile ID. A restricted reader sees no unresolved, unassigned or possible duplicate records. An unavailable session and an inaccessible one produce the same denial. Totals count the visible set only. A scored session has an attached model report. It does not establish clinical accuracy.
- The full journal and ZIP can include both people. Partial grants support scoped reads only. The relay extracts just the authorized frame from its source and excludes the enclosing file. It does not send the household database for the UI to filter. Never give that database to a restricted reader.

If the current policy store is also lost, [recover the coordinator](sync-coordinator.md) from an independently identified current decision. A historical policy can still match the collection and history head after revocation.

## When a client is lost

A [journal backup](sync-recovery.md) may contain data from before a restriction. The custodian must keep the full archive and its key private. For a managed replacement use `ScopedRelay.provision` in the trusted lab. It checks the current full grant and device key, verifies the shared confirmed history and dry-runs pending edits before publishing a new client with sharing disabled. It rejects an unrelated collection, a fork using the same phone sequence or a client with no confirmed prefix. Leave such cases isolated for review.

Revoke the old enrollment before issuing a fresh key. Replacement cannot expand a previously narrowed grant. A restricted replacement receives no full journal, even when its encrypted archive is valid. Use a fresh empty client for permitted reads. The separate offline restore command exercises custodian recovery in isolation. It cannot decide who may receive the resulting plaintext.

The [fresh process check](sync-recovery.md#replacement-in-a-fresh-process) and [combined tests](../tests/test_sync_permissions.py) start from four confirmed events. One assignment commits without acknowledgement and a second remains unsent. After the client directory is removed, a fully authorized replacement resumes both operations at revision six with an empty queue. The [standalone recovery drill](sync-recovery.md#run-the-drill) starts one revision earlier because its short recording remains unknown.

## Verification and limits

December 26, 2026 on macOS 27.3 arm64, [`06af80d`](https://github.com/qayshp/hum-local/commit/06af80d5159170bb0f6f9b1c304e3672ccdedc17). The permissions and recovery drills and 51 sync tests passed on CPython 3.11.18 and 3.14.11 with warnings treated as errors. The [projection tests](../tests/test_sync_projection.py) include changed owners, ambiguous evidence, guessed IDs, invalid historical requests and exact original bytes. Review also reproduced a connection retaining an old permissions file, a conflicting queue on a replacement and SQLite sidecar filename collisions. Regression tests exercise all three fixes.

A second Mac check at the same revision updated permissions from a **separate process**. With the live relay and a restored copy already open on Python 3.14.11, a Python 3.11.18 operator opened the same history and policy files and called `restrict("B", {PERSON})` using the original key supplied over a private pipe. Both open connections and a freshly reopened copy blocked the five reads above and full sync. B could still see one unscored session. Its previous local journal, view and ZIP hashes were unchanged.

This is a trusted, same-host operator simulation. The history and permissions files are plaintext. No external identity provider, trusted clock, production grant administration or remote wipe exists. An operator restoring obsolete permissions together with matching obsolete history and keys can undo restrictions. Test independent custody and recovery of the current access decision before considering a private pilot. The [first process and SSH trials](sync-process.md) exercised the earlier full-roster protocol only. Subsequent tests carried [permitted dashboard rows](scoped-dashboard.md#first-mac-to-windows-trial) and, in a separate full-access process, [a replacement journal](sync-transfer.md#first-mac-to-windows-transfer) to Windows.
