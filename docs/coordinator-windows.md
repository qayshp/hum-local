# Check permissions after losing the coordinator

**A matching history can carry outdated permissions.** Revoking A leaves the ordered journal at revision 5. In the Windows control, a [scoped relay](sync-permissions.md) given that journal, the earlier policy and both original synthetic keys still returned totals to A. Both policy snapshots name the same collection and history head.

The [Windows test](../tests/test_coordinator_windows.py) starts the original coordinator in a separate Python process. It saves the history and two permission snapshots with SQLite's backup API. The parent keeps the SHA-256 of the exact post-revocation policy snapshot separately from those files. After the worker exits, the test removes the entire disposable coordinator directory. Both client journals survive.

| Revision | Result |
| --- | --- |
| 4 | While offline, A assigns the 16-second session to the first person and B clears the same assignment. |
| 5 | Only A uploads. The test saves the history and policy, revokes A and retains the current policy. After loss, the independent check refuses the earlier policy before creating the replacement. With the checked bytes and the same keys, the replacement denies A both totals and full sync. |
| 6 | B still has one pending edit. The replacement commits it and the test drops the reply. Retrying leaves the journal unchanged. One dispute appears. |
| 7 | A review citing only one decision fails. B cites both and restores the second person's assignment. Repeating sync leaves all five decisions intact. The journal, projected view, ZIP and dashboard digests match across that retry. A remains blocked. |

The extra check lives in this test. It assumes the operator already knows which exact policy snapshot is current. A fingerprint bundled with an older snapshot cannot establish freshness. This exercise covers one computer with disposable, unencrypted SQLite copies and synthetic keys passed between processes. Independent custody and loss of the computer itself remain untested here. The [lost-client trial](sync-loss.md) covers a different failure.

From a source checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks), expect one passing test.

```powershell
python -B -s -X utf8 -Werror -m unittest tests/test_coordinator_windows.py -v
```

**December 26, 2026.** On Windows 11 ARM64, CPython 3.12.10, SQLite 3.49.1 and cryptography 51.0.1, the new test passed directly and through discovery against [`744ae75`](https://github.com/qayshp/hum-local/commit/744ae753d243457cc49b74501432a51d6181827f). All 27 baseline tests and the [pending-review recovery test](recovered-review-windows.md) passed. Of the 90 existing `test_sync*.py` checks, 89 passed and one skipped because Windows locks an open SQLite file.
