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
