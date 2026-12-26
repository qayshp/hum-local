# Two offline reviewers and one disputed session

This synthetic [sync](https://github.com/qayshp/hum-local/issues/15) and [review](https://github.com/qayshp/hum-local/issues/16) experiment uses two full-access clients and the [four-event household](sync-permissions.md#reproduce-the-test). Both people have the same name. Each starts with one recording on the same handle. The 500 ms session is unscored. The 16 s session has an 8% model estimate. The test changes only the assignment of the longer session.

## Try a correction in Family Coach

Use a source checkout with Python 3.11+, Tk and the [recovery-drill extra](../CONTRIBUTING.md#component-checks).

```sh
python -B -m hum_local.sync_coach
```

This demo creates two temporary clients and one relay on the same computer. It accepts no file paths. All identities, decisions and backups in this window are disposable. **Closing the window discards them.** The grants expire after ten minutes. Use only fictional reviewer information.

1. On **Client A**, open **Review 16 s session…**. Note the current person's ID. Choose the other person, enter a fictional reviewer and reason, check the queue permission box and confirm. The saved correction is pending on A. Do not sync yet.
2. Try **Back up A** while the edit is pending. Switch to **Client B**. Its view still shows the original assignment. Review the same 16-second recording and choose **Unassigned**. Both clients now have one pending edit.
3. Choose **Sync both**. The demo enables each client only for its exchanges, then disables sharing again. Open **Dashboard** if needed. Expect two sessions, one under **Needs review** and no pending changes on either client. A dispute and an unsent change are different states.
4. Review the longer session again. Check the original receipts and the two active decisions. Choose the original owner using the ID from step 1. Save and sync again. Both clients should show one session per person. The two competing decisions stay in the evidence as superseded.
5. Compare the current [backup status](sync-status.md#what-the-footer-means) with the earlier generation. Create a fresh backup if the journal has changed. A recent successful sync does not prove the current journal has been backed up.

**Which store changes?** The [review dialog](../hum_local/assignment_review.py) has exactly one destination. In this demo the [client](../hum_local/sync_lab.py) reads its local journal and commits one reviewed operation in a SQLite write transaction. Its ID identifies both the local decision and its pending upload. Saving compares the complete reviewed view and checks every active decision for the session, including decisions attached to another confirmed receipt. A stale or incomplete review fails. The confirmed cursor advances only on acceptance of a matching reply. A retry can encounter an already committed operation after a lost acknowledgement.

The [ordinary local database workflow](family-dashboard.md#review-one-session-in-family-coach) keeps its original destination. There is no automatic conversion of an imported database into a journal or upload of a previous decision. A standalone export lacks enrollment, operation order and the confirmed cursor. The [restricted viewer](scoped-dashboard.md) remains read-only. An incomplete sync can mean an upload committed but the reply never arrived. The UI warns about this possibility. Retry within the grant lifetime to confirm the outcome. The demo's temporary encryption key and archive share one operator and lifetime. They cannot protect a real collection.

To test losing one reviewer’s computer before its edit reaches the relay, use the [combined recovery trial](sync-loss.md). The original trial below keeps both journals.

## Reproduce the automated trial

Run the first two commands without a display. The third uses Tk on both ends and simulates confirmation for the fictional decisions.

```sh
python -B -Werror -m unittest tests/test_sync_conflict.py
python -B -m hum_local.sync_trial --conflict-only
python -B -m hum_local.sync_trial --conflict-only --gui
```

For a second computer, prepare the [dedicated Windows workspace](sync-process.md#repeat-with-a-windows-peer) on a trusted host at the same revision. Add `--windows-ssh test-host hum-trial-01` using the SSH alias and workspace basename for that trial. Use a clean source snapshot and empty worker directory. Keep the private streams out of logs. Check that the Windows temporary directory is empty after completion. No brush, private backup or personal account participates.

## What to check

The [driver](../hum_local/sync_conflict.py) closes its initial B fixture journal. The separate worker starts an empty B and receives the four events through the authenticated full-access exchange. Both clients disable sharing before saving independent decisions based on revision four. A moves the longer session to the first person. B explicitly clears its assignment. Both attempts to upload while disabled must fail.

| Checkpoint in the conflict report | Confirmed revision | First person | Second person | Needs review | Decisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| baseline | 4 | 1 | 1 | 0 | 2 |
| conflict | 6 | 1 | 0 | 1 | 4 |
| resolved | 7 | 1 | 1 | 0 | 5 |

Each offline client has one pending decision. B closes and reopens its journal in the same worker process, verifies its disabled state and opts in. The relay commits B's upload at revision five. The driver discards the reply. A opts in and synchronizes. B reopens with the same pending edit and retries. The relay must recognize the existing operation. Both clients now show the conflict with no duplicate decision. A restores the original owner and explicitly supersedes both decisions. B pulls the resolution.

At all three shared checkpoints, verify both clients agree on the complete report, including the [journal, projected history and ZIP hashes](../hum_local/sync_evidence.py), two sessions, three receipts and one score. The household keeps the disputed score while both personal counts exclude the disputed session. The final sessions and receipts match the initial values. All decisions remain in the ledger. Compare hashes within one run because IDs are generated afresh.

The control channel remains open while app sharing is off. This checks independent edits against a common revision, journal reopen, a dropped acknowledgement and retry. It does not measure concurrent server writes, a physical network outage or process failure. The [separate interruption drill](sync-process.md) exercises an actual worker exit.

## Verification

December 26, 2026, macOS arm64, changes based on `329fdf8`. The local two-process data check and all three [conflict tests](../tests/test_sync_conflict.py) passed on CPython 3.11.18 and 3.14.11 with warnings treated as errors. The tests also inject mismatched ZIP evidence and unexpected worker parameters. A mismatch must stop the run before resolution.

The first two-computer trial used an intermediate Mac snapshot based on `329fdf8`, before the status integration. Both sides reported normalized module digest `a273c1353ceb08bfb038e34887196ec2ddf81de2afd821dff1b8ac66156cdbf0`. The Mac and Windows Tk dialogs with simulated confirmation reached revisions 4, 6 and 7 as above. The data checks here and in the separate-process CLI compare reports explicitly even when the GUI flag is off.

The [Windows status work](sync-status.md) landed at [`3b95d00`](https://github.com/qayshp/hum-local/commit/3b95d000733e04209e1eb3444d7cbb2789aaa997). Mac checks integrated the footer with the journal editor and verified that a fresh edit replaces any prior “both clients match” message. A simulated lost reply preserved the queued decision at revision five and a retry added nothing. The [UI checks](../tests/test_sync_coach.py) also exercise declined confirmation, revoked access, stale review, a verified backup of pending work, a second client's independent status and both conflict decisions. The [journal checks](../tests/test_sync_review_save.py) cover a second pending edit while accepting a reply, SQLite rollback and invalid or incomplete reviews.

### Mac to Windows confirmation

On December 26, 2026, both computers ran [`3ecb8df`](https://github.com/qayshp/hum-local/commit/3ecb8df29b79cf2838103fa79fd98846d043ce54) from clean source archives. The Mac verified the source archive digest on the Surface before extraction. Both workers reported module digest `d9c94234fb41fe0e5eab9a3fcc9054542b4b8f614d111d7e23042f092e7a00f7`. Both used Bleak 3.1.0 and cryptography 51.0.1.

| Host | CPython / SQLite / Tk | Local checks |
| --- | --- | --- |
| macOS 27.3 arm64 | 3.14.11 / 3.55.0 / 9.0 | All 614 tests passed. |
| Windows 11 ARM64 | 3.12.10 / 3.49.1 / 8.6 | 134 passed. Windows locks the open SQLite file, so the replacement test was skipped. |

The Windows selection used unittest discovery with `test_sync*.py`, `test_scoped*.py`, `test_assignment_review.py`, `test_dashboard*.py`, `test_consolidated*.py` and `test_consolidation.py`. Mac Python 3.11.18 and 3.14.11 each passed all 85 sync and 10 scoped checks with warnings treated as errors. The existing restricted and replacement Tk trials also passed locally on both Python versions.

The cross-computer run used the conflict driver over private SSH. Both Tk editors showed one pending edit after simulated confirmation. The Surface reopened its journal and retried the missed reply at revision five. Both clients then matched at revision six with one disputed session. One explicit review brought both to seven with five retained decisions, no pending uploads and one session per person. The 8% estimate and all 16 surface values survived, including 14 recorded zeros. The Windows worker's temporary directory was empty afterward.

| Final evidence | SHA-256 on both clients in this run |
| --- | --- |
| Ordered journal | `c3d946099d04c3d5e36ebd8c12c4e7e7fd30df69f8320bbe5699c74e51d9c9ae` |
| Projected history | `54cbc5be251a496980d1af95358ac25c5aa0755257277512345102bc3019853a` |
| Portable ZIP | `aa8870f55e41d9e4abde102acc9e520aa0ea7e7656e36b8c7d45258e3db2fc9b` |

Separately, the interactive demo and UI tests exercised per-client backup and sync status locally. A verified backup of a pending edit became stale on confirmation. The second client's status stayed independent. In a separate Mac check with a temporary journal, closing and reopening a client preserved the same unsent decision and disabled sharing. A fresh status object showed **Pending 1**, **Last sync unknown** and **Backup unknown**. After opting in, one exchange cleared the queue and the other client received the same decision ID. The cross-computer test used one operator. It did not establish independent backup custody, automatic device enrollment or behavior during physical network loss.
