# Recover a correction after another reviewer changed the same session

Can a fresh client recover an edit that never reached the relay, even after the other reviewer synced a conflicting decision? This experiment combines the [offline review](sync-conflict.md) and [lost client](sync-recovery.md) drills. It uses only the invented household, two full-access clients and a disposable relay. A portable history ZIP by itself lacks the original queue and confirmation position.

## Run it

Use Python 3.11+ with the [recovery-drill extra](../CONTRIBUTING.md#component-checks). From the repository root, run the tests and the local two-process trial first. The optional third command opens Tk on both sides and simulates confirmation in the real review dialogs.

```sh
python -B -Werror -m unittest tests/test_sync_loss.py
python -B -m hum_local.sync_trial --loss-only
python -B -m hum_local.sync_trial --loss-only --gui
```

For two computers, prepare a [dedicated Windows workspace](sync-process.md#repeat-with-a-windows-peer) from the same revision. Start with an empty worker temporary directory. Substitute your existing trusted SSH alias and test workspace name in this example.

```sh
python -B -m hum_local.sync_trial --loss-only --gui --windows-ssh test-host hum-trial-01
```

The [driver](../hum_local/sync_loss.py) accepts no archive or journal path. Keep the private channel out of logs. Review the returned summary and check that the worker temporary directory is empty after the run. On interruption inspect that isolated directory before retiring it. The default command without `--loss-only` still runs the restricted reader and replacement drills.

## What must survive

A is the lost client on the coordinating computer. B is the other reviewer in a separate worker. The two fictional people share a name. The IDs distinguish them. Both start with one session. The first person's session lasted 500 ms. The second person's 16-second session has a single 8% estimate.

| Event | Confirmed revision | Pending | Effect on the 16-second session |
| --- | ---: | ---: | --- |
| Both start | 4 | 0 | Assigned to the second person |
| Sharing off | 4 | 1 each | A moves it to the first person. B independently clears it. |
| A lost, B syncs | 5 on B | 0 on B | Unassigned. The relay has never seen A's correction. |
| Replacement A opens offline | 4 on A | 1 on A | The first person has both sessions in A's restored view. |
| A uploads, reply withheld | 6 on relay | 1 on A | A still has its old confirmed position when reopened. |
| A retries and B pulls | 6 on both | 0 | Needs review. Neither person's count includes the disputed session. |
| Reviewer restores the original owner | 7 on both | 0 | One session each. Both earlier decisions remain in the log. |

1. A verifies its encrypted journal backup through a temporary restore. B saves the encrypted bytes and returns their SHA-256. A's recovery key stays on the coordinator. Only after the digest matches does the driver remove the disposable original client directory, including its local archive.
2. The relay revokes A. B confirms its own edit. A retrieves B's stored ciphertext and checks its original digest. The operator tests the old request and old provisioning key both before and after fresh enrollment. Neither may succeed. The [current full grant](sync-permissions.md) must authorize the replacement. Provisioning must leave revision five unchanged.
3. The replacement opens with sharing disabled. It must have the same ordered events, projected history, ZIP and dashboard as A just before loss. The [status footer](sync-status.md) must report one pending change and unknown last sync and backup. A new session lacks evidence of earlier successful operations.
4. The relay commits A's correction. A closes without accepting the reply, reopens, issues a new request and rejects the late reply. The retry must leave the exact revision-six log unchanged. Both competing edits must refer to revision four.
5. The reviewer checks the competing decisions and supersedes both explicitly. With `--gui`, the test also checks that the dialog contains both IDs and reasons. Both computers must agree on [all four hashes](../hum_local/sync_evidence.py) at the shared checkpoints. The final dashboard must match the initial one while the journal retains five decisions. The 8% estimate stays in the household totals throughout, including 14 measured zeros and the 2.50 and 3.50 second surface values.

The [negative tests](../tests/test_sync_loss.py) change the storage acknowledgement, corrupt returned bytes, narrow the replacement's grant and change the peer's dashboard digest at the dispute. Each must stop the trial.

## Limits

The directory loss is real within a disposable fixture. The coordinating process, relay, permission store, archive digest and separately held recovery key survive. B already has full synthetic access and never receives A's recovery key. A single operator controls both computers. Application sharing is disabled during the edits while the control channel stays open. The test does not cover loss of the entire Mac, independent key custody, permanent offsite storage, simultaneous server writes, an actual network failure or production enrollment.

For a separate test that removes the original relay, permission database and process, see [coordinator recovery](sync-coordinator.md).

## Independent Windows check

The Surface's [same-process regression](recovered-review-windows.md) landed independently at [`5c63585`](https://github.com/qayshp/hum-local/commit/5c63585b57c1b23df92848319896b9d34ce7acc7). There, B saves its review after the loss, using another receipt for the same recording. In the two-process trial B saves before the loss. Both start from revision four and B uploads first. The Windows regression also checks that a partial resolution fails, the replacement's backup becomes stale after confirmation and a new generation verifies after resolution.

## Verification

December 26, 2026, Mac changes based on `62d4867`. Python 3.11.18 and 3.14.11 each passed 15 tests covering the new driver, the earlier conflict trial and the replacement transfer. Both ran the two-process Tk trial with warnings treated as errors. After review, the trial checks the actual conflict text before confirming and accepts only the expected stale-reply error.

### Mac and Surface result

On December 26, 2026, [`8beb241`](https://github.com/qayshp/hum-local/commit/8beb241fca310c432f46c75b8db37fc1f4d58951) passed the two-computer trial with Tk and simulated confirmations. The Mac ran macOS 27.3 arm64, Python 3.14.11, Tk 9.0 and SQLite 3.55.0. The Surface ran Windows 11 ARM64, Python 3.12.10, Tk 8.6 and SQLite 3.49.1. Both used cryptography 51.0.1 and Bleak 3.1.0. The source transfer checked its digest before extraction. Both workers reported the same normalized Python module hash `532a87ca1d832d1e2fbf9a4991ff6945097fbd55a2b7647ccac093a3b1d95d79` and fixture hashes.

The Surface returned ciphertext with SHA-256 `3922b4cb5c8c3e762e1d585d8ac73e6db88da327be61168b74926ef1696c929d`. Before sharing, replacement A recovered one pending edit and counts of two and zero. At revision six both clients showed one session for the first person, zero for the second and one dispute. At seven each had one session. The final dashboard matched the original dashboard, while the journal included all five decisions. The Windows worker temporary directory was empty afterward.

| SHA-256 for this run | A before loss and after restore | Both clients after resolution |
| --- | --- | --- |
| Ordered journal | `5ea45c373e67a93dce5868ccccd7cb51fb4aa97c20be3131b5d5fe94b470808c` | `08e998291aa9b47348ed9deb2f093556e1be775f43cf5818498127e296621c1b` |
| Projected history | `3387b1c418881fd9e46c4ef2bc992bbb24ccca63b6ba670287b73d8be2ec655a` | `405e9cda00a95c48d5a5512d9dbc329fdfe014eae7bba17e440faddd00820ac3` |
| Portable ZIP | `7a9d75214cbceee3b72ded45a26fa70b6e1f5f365dcd7e2a09e2ec494db9cb1d` | `17663563b47f85ff04bdb486f7b01f9113e3ba8a7d949d81985503e77f888da3` |
| Dashboard rows and labels | `c51cc258cb71e12d0ffe1f3211221c6a7b9ce71665fa2b618684fa7f415ee3ef` | `0a3c25edd2b0380abe34a8b54ef4b51ada32319061860951c1f0cf1de4fdca54` |

New operations and keys are generated per run. Compare the hashes across corresponding checkpoints within the same run.

A clean Mac source archive passed all 628 tests. On Mac Python 3.11.18 and 3.14.11 the 90 sync tests, 10 scoped tests and the Surface's regression passed with warnings treated as errors. Both versions also completed the headless loss trial, the earlier conflict trial with Tk and the default restricted and replacement Tk trials.

The Surface passed 148 focused tests at the integrated revision. One existing test for replacing an open SQLite file skipped because Windows locks the file. The Windows run used `python -B -s -X utf8 -Werror -m unittest discover -s tests -p PATTERN` for each of `test_recovered_review.py`, `test_sync*.py`, `test_scoped*.py`, `test_assignment_review.py`, `test_dashboard*.py`, `test_consolidated*.py`, `test_consolidation.py` and `test_reported_duration.py`. Quote the pattern when invoking the command.
