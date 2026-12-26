# Restore a lost client on a second computer

This [Phase 4](https://github.com/qayshp/hum-local/issues/15) and [Phase 6](https://github.com/qayshp/hum-local/issues/17) drill moves a [sealed client journal](sync-recovery.md) to a fresh worker with full household permission. It uses the [four-event synthetic household](sync-permissions.md#reproduce-the-test). The [restricted dashboard trial](scoped-dashboard.md) runs separately with a different worker and different keys. A restricted viewer must never receive this journal or its key.

## Run with invented data

From the source checkout, install Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks). First exercise the handoff in two processes on one computer.

```sh
python -B -Werror -m unittest tests/test_sync_transfer.py
python -B -m hum_local.sync_trial --recovery-only
```

For an actual Windows replacement, use the [private Windows test workspace](sync-process.md#repeat-with-a-windows-peer) with matching source and dependencies. From the operator's checkout, substitute the trusted SSH alias and dedicated workspace basename below. Verify the worker's temporary directory is empty at completion.

```sh
python -B -m hum_local.sync_trial --recovery-only --windows-ssh test-host hum-trial-01
```

Add `--gui` to exercise the actual read-only dashboard on the replacement computer. This requires Tk and a display. The worker materializes an isolated copy while sharing is still disabled, checks the displayed session count, measurement denominator, mean motor time, coverage and all 16 surface values, then opens **Needs review** and requires both decisions. It verifies unchanged database bytes. If this check fails, the operator withholds enrollment.

The [driver](../hum_local/sync_trial.py) checks the peer's module and fixture hashes before sending anything sensitive. These checks depend on a trusted peer and operator. No listener, sign-in, physical handle, display or existing database is required for the default data check. Keep the private stream out of logs.

## What the result establishes

1. B knows four confirmed events. The relay commits B's next edit but B misses the reply. B records another edit offline. The relay has five events and B has two pending.
2. B backs up the entire journal. The worker stages only the ciphertext and returns its SHA-256. The driver compares this against the original file before simulating the loss of B's directory. It revokes the original enrollment, issues a new one and checks that the old request fails.
3. The operator [checks full permission and journal compatibility](sync-permissions.md#when-a-client-is-lost) locally. The test discards its local validation copy and local archive, rechecks access, then sends the recovery key separately. The worker restores from its staged file to an empty location with sharing disabled. A failed comparison stops here, before the worker receives the new enrollment.
4. After another permission check, the worker receives its fresh enrollment, opts in and synchronizes twice. B must reach revision six with zero pending edits on the first exchange and stay there on the second. A synchronizes and must agree.

Compare `restored` and `confirmed` in the JSON report **within one run**. The cursor and pending count change. SHA-256 values for the journal, projected history, portable ZIP and dashboard must stay identical. The [comparison](../hum_local/sync_transfer.py) builds a new Phase 2 database at each checkpoint, reopens it read-only and compares the dashboard rows and labels. Both views retain two sessions, three receipts and four decisions. The disputed 16-second session remains under review with its 8% model estimate and 16 surface times, including 14 zeros. The default comparison covers the data supplied to the viewer. The optional window check runs once before the first exchange.

## Verification and limits

December 26, 2026, source based on `42ca0dd`, macOS 27.3 arm64. The local two-process drill and [six tests](../tests/test_sync_transfer.py) passed on CPython 3.11.18 and 3.14.11 with cryptography 51.0.1. Tests cover a mismatched archive acknowledgement, a grant narrowed just before key delivery, inconsistent dashboard evidence, conflicting permission writers and unexpected message order or paths.

Review found that key preparation could outlive a permission check. The driver now prepares each message first, reserves the attached grant database against other writers and checks current access under that reservation through dispatch and acknowledgement. The bounded wait can delay a competing permission update. The lab assumes one trusted operator. Review also found that killing a worker at a rejected checkpoint could strand a plaintext file. The driver now signals end of input and allows cleanup before terminating a stuck worker. A test uses an independently located temporary directory to check cleanup. After a timeout or crash, inspect the isolated test directory before retiring it.

The worker's copy survives the simulated client loss for this test only. Normal completion removes the temporary files. The same operator controls the relay, permissions and both keys. Keys travel in later messages over the same private connection. Permission checks cannot recall material already sent. Real offsite retention, independent key custody, recovery after losing the relay and operator, and use with personal records remain untested. For a stronger drill, retain the encrypted generation and key under [separate custody](recovery-drill.md#plan-for-an-independent-restore), restart from those copies and reconcile current permissions before releasing any restored history.

### First Mac to Windows transfer

December 26, 2026, [`cb9e6a0`](https://github.com/qayshp/hum-local/commit/cb9e6a07ec7e813c5a6c1659218ceb328b4cd223), [environment and companion trial](scoped-dashboard.md#first-mac-to-windows-trial). A separate Surface process staged the Mac ciphertext. After removal of B's original directory the Mac rejected the old request. After authorization the Surface restored B with sharing off, four confirmed events and two pending edits. The first exchange reached six confirmed and zero pending. The second exchange left those counts intact. A synchronized to the same state. One disputed assignment remained for human review.

| Evidence | SHA-256 in this run |
| --- | --- |
| Encrypted archive at staging | `be5000529ac218d45d3e409f5130475c985f70288c76fabb60dd42bbdf53c47c` |
| Journal | `d0f4deade3c4d51a7bd153bc98880c47f1481ce82b0171fe63964fc64724f937` |
| Projected history | `bbff411b4dc19d354700e0145f6217187073207691af8b2639058746bc00b7bc` |
| Portable ZIP | `b8fb1a0eac8e7f92e9aa7f0802ef32a68fe6f95115fe2cb30cfac4d013a2ae63` |
| Dashboard rows and labels | `e528807654ebf87dc6dc3b012e8e117af7c8a560d70053b52a8d2d6d2fa44c5b` |

The last four hashes matched on the Mac before the loss, on Windows after restore and both exchanges, and on the Mac after synchronization. New trials generate new IDs and keys. The archive and recovery key were temporary. This trial establishes recovery on another computer under the same operator.

### Windows window check before enrollment

Later on December 26, 2026 at [`1bcbe33`](https://github.com/qayshp/hum-local/commit/1bcbe3398bad431d9cd72a8853c7ff4e5f3061cf), a second combined run used the same computers and interpreter versions, a new source snapshot and fresh synthetic identities. The restricted reader repeated the one, zero, one and denied sequence. The replacement worker also opened a fresh offline database in the actual read-only dashboard in the Windows SSH session. It displayed two sessions, one of two with estimates, mean motor time 8.25 seconds and mean coverage 8.0%. Under **Needs review** the worker checked 14 zeros, 2.50 seconds and 3.50 seconds, then opened the single matching record with its two decisions. Database bytes stayed unchanged and sharing remained disabled until the check passed.

The restored journal again went from four confirmed plus two pending to six confirmed plus zero pending. Both exchanges matched all four pre-loss hashes. For this second run the dashboard SHA-256 was `d2319459008eac6c28929e75171b3434c2aa71a87cce4b25a2d6b5e1eec392d8`. The worker directory was empty after both roles exited. This run used the same-operator key delivery described above. No production system or private history participated.
