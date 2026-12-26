# Recover with separate backup, key and permission holders

**The same history can have two different access decisions.** A successful decryption says nothing about whether a revoked device should be readmitted. This synthetic [trial](../hum_local/sync_custody.py) checks the three holders' records before requesting a key. The [earlier trial](sync-coordinator.md) gave all the material to one peer. The [household service proposal](household-service.md#recovery-and-current-permissions) adds a requirement for an independent, durable record of the latest decision.

## Run the trial

Use Python 3.11+ with the [recovery-drill extra](../CONTRIBUTING.md#component-checks) in a clean source checkout. The last command uses Tk assignment dialogs with simulated confirmations.

```sh
python -B -Werror -m unittest tests/test_sync_custodian.py tests/test_sync_custody.py tests/test_custody_windows.py
python -B -m hum_local.sync_trial --custody-only
python -B -m hum_local.sync_trial --custody-only --gui
```

For two computers, follow the [Windows workspace instructions](sync-process.md#repeat-with-a-windows-peer) with matching source. Check the worker temporary directory is empty. Supply an existing trusted SSH alias and a private temporary workspace name.

```sh
python -B -m hum_local.sync_trial --custody-only --gui --windows-ssh test-host hum-trial-01
```

No personal files, permanent service, device or account enrollment are required. Keep the worker pipes private. The report contains environment details, hashes, counts and outcomes. Normal exit removes the temporary stores. Check for leftovers after interruption.

## Who keeps what

Each [custodian](../hum_local/sync_custodian.py) writes its own files, reads them back and acknowledges the digest of its deposit. Each also holds a witness containing the SHA-256 values of the exact encrypted archive and permission snapshot. Earlier copies support negative controls.

| Process in the two-computer run | Material retained |
| --- | --- |
| Archive holder on Windows | Encrypted histories from revisions four and five |
| Permission holder on Windows | Permission databases before and after A's revocation, both for revision five |
| Key holder on Mac | Rotated recovery keys, disposable A and B enrollment keys and a previously accepted A request for the control |
| Surviving client B on Windows | Its own local journal, pending edit and enrollment |

The original Mac coordinator and its directory disappear before a fresh Windows replacement opens. The key holder survives on the Mac. The driver and replacement compare the offered bytes against the three witnesses. The trusted driver requests key release only after agreement. The replacement checks the key against the archive and both enrollments against the grant database. Every refused attempt must leave its workspace empty.

| Input withheld or changed | Required outcome |
| --- | --- |
| Archive, permissions or key holder missing, one at a time | Three refusals before requesting a key |
| Earlier archive or pre-revocation permissions under current witnesses | Two digest mismatches before requesting a key |
| Old permissions with their matching witness, alone or with the archive holder also attesting to the old pair | Two refusals before requesting a key, even with a two-to-one majority |
| Earlier recovery key or A's enrollment substituted for B's | Decryption or enrollment check fails after release, before accepting client traffic |

## What a successful restore means

1. At revision four each person has one session. B queues an unassignment while offline. A moves the same recording to the first person and uploads. Revision five has two sessions for the first person. A is then revoked without another history change.
2. An isolated control must accept A's previously valid request and return totals under the old decision. The current restore must deny A both sync and totals with those same credentials. The saved and restored histories must match exactly.
3. B reopens with the same pending edit. The replacement accepts it at six and withholds the reply. Reopening and retrying must leave the same journal, projection, ZIP and dashboard. The disputed session needs review and counts for neither person.
4. B explicitly addresses both competing decisions at seven. Both sides must agree on all four digests, zero pending changes and one session per person. Five recorded decisions remain, and A stays blocked.

The independent [Surface experiment](custody-windows.md) in [`689fda9`](https://github.com/qayshp/hum-local/commit/689fda9d38b67095b64d81aa3faa8e023b149426) tests twelve substitutions, including unrelated collections. Its B sees revision five before editing, so six intentionally supersedes A. Here B edits at four and both decisions survive as a conflict. The Surface also demonstrated that rolling back the permissions, witness **and** trusted pointer together restored A's access. A current pointer prevented that.

## Limits

These processes use separate temporary directories under trusted accounts. The driver handles the material in memory and the replacement eventually receives it. The key worker checks a witness but cannot authenticate independent owner approval. Only the retained history archive is encrypted at rest in this experiment. The disposable permission files, test keys and live journals require private storage.

One dissenting holder stops recovery. Three matching stale records cannot prove freshness. This tests process loss on two running computers. It leaves separate administrators, independent access controls, host loss, offsite storage and recovery after a simultaneous rollback unproved.
