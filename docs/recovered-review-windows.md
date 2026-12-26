# Recover an unsent review after losing a computer

The [Windows regression test](../tests/test_recovered_review.py) combines [offline review](sync-conflict.md) and [replacement authorization](sync-permissions.md) with a [verified journal backup](sync-status.md). It uses two full clients, a relay and invented records in temporary directories on one computer.

From a source checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks), run the following in PowerShell.

```powershell
python -B -Werror -m unittest tests/test_recovered_review.py -v
```

Expect one pass. A dependency skip leaves the recovery untested.

| Relay revision | What the test verifies |
| --- | --- |
| 4 | Sharing is off. A moves the 16-second session to the first person and backs up the one pending edit. The test closes A and removes its temporary directory. |
| 5 | B independently clears the same session and syncs. The relay rejects A's revoked request and old authorization. A fresh full grant permits recovery. The replacement opens offline at revision 4 with the original pending edit, matching evidence and unknown sync and backup status. |
| 6 | The replacement makes a verified backup, enables sharing and uploads. The relay commits but the reply is lost. A still reports one pending edit. Retry confirms it without changing the relay journal. Both clients show one dispute and zero pending edits. The replacement's backup is now stale. |
| 7 | A review citing just one competing decision fails. A review citing both restores the second person's assignment. Both clients retain five decisions. A new backup verifies. |

At revisions 4, 6 and 7 both clients must agree on the ordered journal, projected history and portable ZIP digests. The two recordings, three receipts and 8% estimate survive, including 14 measured zeros among 16 surface times.

**December 26, 2026.** On Windows ARM64 with CPython 3.12.10, SQLite 3.49.1 and cryptography 51.0.1, the new test passed against [`62d4867`](https://github.com/qayshp/hum-local/commit/62d48679d6a158f7874df801c45dbb0c172b71ba). The 27 baseline tests passed. Of 85 existing `test_sync*.py` tests, 84 passed and one skipped because Windows locks the open SQLite file. This same-process test simulates a missed reply after commit. It does not establish independent key custody, physical device loss or network behavior.
