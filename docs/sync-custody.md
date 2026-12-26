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

## Mac and Surface result

December 26, 2026. Tested [`c484e9d`](https://github.com/qayshp/hum-local/commit/c484e9d1c8385489065e57cfa77d6f803c3c7f94) from a Mac source archive and a verified copy of the Python source and tests on the Surface. The Mac used macOS 27.3 arm64, CPython 3.14.11, SQLite 3.55.0 and Tk 9.0. The Surface used Windows 11 ARM64, CPython 3.12.10, SQLite 3.49.1 and Tk 8.6. Both had cryptography 51.0.1, Bleak 3.1.0 and the same normalized module digest `a9b463bc3cc6fa3ea227cac5ff3a4ab6ba945fa0f837994f9e46e50a3c00b7e8`.

The run used the trial driver with Tk enabled and four SSH worker channels to the verified source directory. All nine negative cases stopped as expected. The active replacement refused A and recovered the same revision-five evidence the Mac had saved. The retry kept one conflict at six. After review at seven both Windows processes agreed on the four hashes below. The final dashboard matched the original at four, with two sessions, three receipts and one recorded score of 8%. The Windows worker directory was empty afterward.

| SHA-256 | Saved and restored at five | Client and replacement at seven |
| --- | --- | --- |
| Ordered journal | `325bb8feae16ce3a1b2c31e58841b4cba0a4f6717870bf99c02a45e742922d6f` | `a1b43a8d4d37e923e2217990ecbdd74ba4e0b4cccd405baf2f6816fe60e69618` |
| Projected history | `af96f61e873164e03480db498a70840b67d0a910c8d7424dd1a65d20c7a42c8d` | `759db86921f339e5a9567ca0dfade37ddf3d2578a424f4f5a9307f9f6bd25431` |
| Portable ZIP | `dc54bc74790122d230c19a5daf94285bdbe596bac72def02d4eff89482da04af` | `27564888c335b129daedc3516a9e29972767eb203322bce9138e7e638ee88722` |
| Dashboard rows and labels | `f7989086916cf498f14b842957a24cd737e8b66fa4515fc26c3214860781426e` | `6ad6403740cee1c23062669dfcf010d26799216c0482d8249cc968057036bade` |

The accepted encrypted archive's SHA-256 was `c179b765d76a7830dd96e5bb07d9c4f5296c70079d49bc2de05c2ea7b4e3ec0c`. Compare checkpoints **within** a run. Encryption uses fresh keys and the fixture can generate new identifiers. Dashboard rows include the [activity fields](https://github.com/qayshp/hum-local/commit/fa8989c9f42038904b150fadd10e9afabcb3f8d0) added during this work, so earlier dashboard digests are version-specific.

### Regression checks

- A clean Mac archive passed all 667 Python tests on 3.14.11. The 15 custody checks above passed with warnings treated as errors. On Mac 3.11.18 and 3.14.11, each focused run passed 116 sync, ten scoped and five Windows regression checks. Both versions ran the headless and Tk custody trials plus the existing Tk coordinator, lost-client, conflict, restricted and replacement trials. These counts overlap.
- Windows passed 185 of 186 focused tests. The existing [live file replacement test](../tests/test_sync_permissions.py) skips on Windows because the open SQLite file is locked. Run `python -B -s -X utf8 -Werror -m unittest discover -s tests -p PATTERN` once per pattern. This run covered `test_custody_windows.py`, `test_coordinator_windows.py`, `test_recovered_review.py`, `test_sync*.py`, `test_scoped*.py`, `test_assignment_review.py`, `test_dashboard*.py`, `test_consolidated*.py`, `test_consolidation.py`, `test_reported_duration.py`, `test_activities.py`.
- Review tightened two checks. The surviving client compares its complete pending proof from before loss on both reopens. The driver verifies the replacement's digest pair before asking for the key and reports the archive used in that exchange. A changed receipt now has its own regression test.
