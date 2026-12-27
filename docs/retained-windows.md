# Recover the synthetic service without its original Windows store

**The current writer decision must survive separately.** A backup made before
revocation had the same history as the latest one. Trusting that backup's
older permissions and matching obsolete decision together could restore
access to reviewers with their original enrollment keys.

The [Windows control](../tests/test_retained_windows.py) uses a **test-only
adapter**. The [service](sync-service.md) supports a planned takeover that
reads the active store. For this rehearsal the original directory moved out of
reach. A fresh process received only the retained input paths and an empty
destination. It used the service's SQLite decision lock, validated the restored
generation and current full grant, then conditionally advanced the writer and
epoch. There is no cold recovery command in Family Coach.

## Repeat the experiment

Use a source checkout with Python 3.11+ and the
[recovery-drill extra](../CONTRIBUTING.md#component-checks).

```powershell
python -B -s -X utf8 -Werror -m unittest tests/test_retained_windows.py -v
```

Expect three passes. The tests use invented records, disposable keys and local
temporary directories. They start no listener.

1. From revision four, A reassigns the 16-second recording and confirms at
   five. B clears the same assignment offline. Back up B's pending journal
   separately, discard both original clients, revoke both enrollments and
   issue B a new full grant. Retain backups before and after the grant changes.
2. Detach the coordinator. Omit each input and separately substitute its prior
   version. Check the encrypted history, recovery key, permission database,
   receipt binding the file digests to a service decision, B's enrollment key
   and the independent decision database. All twelve cases stopped before
   creating a replacement. An entire earlier set against the current decision
   also failed. Even an old grant database with matching backup digests and a
   relabeled receipt failed the service's logical policy check.
3. Recover from the current set. The writer epoch advanced from one to two.
   History stayed at five and permission revision stayed at five. Return the
   original directory with the **same generation**. The obsolete service could
   neither reopen nor read, exchange or take over. Repeating the first restore
   also failed because its receipt named the prior writer.
4. Check B's pending backup against the current grant and common prefix.
   Only the new enrollment could provision it. The replacement opened with
   sharing off and one pending edit. Enable sharing, submit that edit, drop the
   reply and reopen the service. Retry, then review both competing decisions.

| Checkpoint | Evidence |
| --- | --- |
| Five | A fresh observer under B's grant matched A's last confirmed journal, projected history, portable ZIP and dashboard hashes. |
| Six | The observer saw one dispute. B's retry matched all four hashes and cleared the queue without advancing the decision again. |
| Seven | Both views matched after one explicit resolution. Both sessions, three receipts, the single 8% score and all five assignment decisions survived. Both original credentials failed reads and sync at five and seven. |

## Verification and limits

December 27, 2026. On Windows 11 ARM64, CPython 3.12.10, SQLite 3.49.1 and
cryptography 51.0.1, the three tests passed against
[`b99d713`](https://github.com/qayshp/hum-local/commit/b99d7130b3df9b96e3749ad47c7172126376e3cc)
plus this control. All ten tests passed with warnings as errors when combined
with `test_publication_windows.py`, `test_custody_windows.py` and
`test_recovered_review.py`.

One Windows login controlled every directory. The observer was a second
local journal using B's grant. This leaves physical host loss, independent
operators, [joint rollback](custody-windows.md), and edits made after the last
client backup unproven. For [#17](https://github.com/qayshp/hum-local/issues/17)
repeat the [recovery checks](household-service.md#recovery-and-current-permissions)
on an isolated second host across a schema upgrade. Require all four hashes,
the same denials and exactly one accepted correction after retry.
