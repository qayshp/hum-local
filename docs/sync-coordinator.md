# Recover after losing the coordinator

Can a new relay restore the history, block a revoked device and reconcile the surviving client's offline edit? This synthetic trial replaces the entire coordinator process and its disposable storage. The [earlier client-loss trial](sync-loss.md) kept the original relay and permissions running.

**History alone cannot establish current access.** Revoking A changes the permission database without adding a brushing event. The same revision-five history therefore matches two different access decisions. In the [independent Windows control](coordinator-windows.md), using the older matching files and original keys allowed A to read totals again. Recovery needs a separately retained record identifying the current permission snapshot.

## Run the trial

Use a clean checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks). The first two commands need no display. The third exercises the actual Tk assignment dialogs with simulated confirmations.

```sh
python -B -Werror -m unittest tests/test_sync_coordinator.py tests/test_sync_generation.py tests/test_coordinator_windows.py
python -B -m hum_local.sync_trial --coordinator-only
python -B -m hum_local.sync_trial --coordinator-only --gui
```

For a Surface peer, use the [Windows workspace procedure](sync-process.md#repeat-with-a-windows-peer) on an already trusted computer. Check that the source revision matches and the worker temporary directory is empty. Substitute the existing SSH alias and workspace basename.

```sh
python -B -m hum_local.sync_trial --coordinator-only --gui --windows-ssh test-host hum-trial-01
```

No personal file, service, brush or user key is needed. The trial has no input path option. Keep the worker streams private. Inspect the worker temporary directory for leftovers after an interrupted run. Normal completion removes the temporary test stores.

## What gets lost and what survives

| Role | Lifetime and responsibility |
| --- | --- |
| Original coordinator | A separate local process creates the synthetic relay, policy, client A and initial fixture. It exits and its temporary directory disappears before the replacement starts. |
| Surviving peer | Client B retains its own journal with one pending edit. A trusted test operator on the same peer stores encrypted history, the earlier and current permission snapshots, recovery material and a separate file with the accepted SHA-256 pair. |
| Replacement coordinator | A new Python process starts with a new empty directory. The peer returns the files and then the current digest record. The replacement checks them before allowing B to synchronize. |
| Test driver | Connects the workers over private pipes or authenticated SSH. It keeps pre-loss measurements for comparison. The replacement receives no original database path, inherited database connection or recovery input from those measurements. |

The [generation format](../hum_local/sync_generation.py) encrypts the ordered events, revision and collection binding using a disposable key. The archive contains no enrollment keys or grants. The separate permission snapshot uses SQLite's backup API, which includes committed changes still in the write-ahead log. The operator records the encrypted archive digest and the exact current permission snapshot digest when revocation has committed. The Surface verifies those inputs by rebuilding an isolated copy before acknowledging retention. It closes and removes that copy.

## Required sequence

1. The two clients see one session per fictional person at revision four. Sharing is off while A reassigns the scored 16-second session to the first person and B clears that assignment. Only A uploads. The relay reaches five with both sessions under the first person.
2. The operator stages the encrypted history and earlier permissions on the peer. A valid A request succeeds. A is revoked. The peer retains the current decision separately, still at revision five. Only after verifying the retained bytes does the original process exit.
3. The fresh process refuses the earlier permissions against the current digest pair. An isolated positive control deliberately uses the earlier decision to prove the retained request and key still work there. The active relay must reject both a totals query and full sync for A, even with both original keys available. It must accept B. No active client uses the control copy.
4. B uploads its pending edit from revision four. The relay commits at six and withholds its reply. B reopens and retries. The exact journal must stay unchanged, with one dispute, two recordings, three receipts and four decisions. The replacement and B compare the projected history, journal, portable ZIP and dashboard before proceeding.
5. B explicitly supersedes both decisions and returns the session to the original owner. The relay and B agree on one session each and five retained decisions at seven. The dashboard matches the initial view. The journal preserves the changes. A remains blocked.

The [driver](../hum_local/sync_coordinator.py) validates the reported counts, 500 and 16,000 ms durations, the 8% model estimate and all 16 surface measurements including 14 zeros. The [trial tests](../tests/test_sync_coordinator.py) change acknowledgements, current digests, historical control inputs and peer evidence. The [generation tests](../tests/test_sync_generation.py) exercise damaged data, mismatched collections and history, incomplete input, failed publication, wrong keys and committed changes in the SQLite log.

## Trust boundary

The [separate custody follow-up](sync-custody.md) moves the three inputs into different processes, checks disagreements and restores the Mac coordinator on Windows. The [Windows rollback test](custody-windows.md) shows how stale permissions can still look valid.

The trusted peer is the source of the current decision. The protocol assumes a single operator, no later authority changes during handoff, and a surviving current digest record. A digest supplied by an arbitrary archive cannot prove which snapshot is newest. Rolling back the trusted record together with the files is outside this guarantee. If no current authority survives, leave the relay isolated and establish access again before sharing any history.

The peer keeps the archive, permission files, test keys and digest record in one private temporary workspace. Only the history archive is encrypted at rest in this drill. Separate files under one operator do not establish independent key custody. The original Mac test driver and operating system stay up. No physical computer is erased, no server is deployed, and no permanent offsite storage or physical network outage is tested.

## Verification

December 26, 2026. The Surface implemented its [local Windows control](coordinator-windows.md) independently in [`2e00273`](https://github.com/qayshp/hum-local/commit/2e00273c6b74b98f3ed78e28e66334210b3cbd02). It used unencrypted, disposable SQLite copies and a separately retained permission digest. The Mac implementation adds an encrypted generation, a peer-held decision, independent coordinator lifetimes and a cross-computer exchange. Its first local run failed because the B enrollment file and the client journal differed only by case on Mac. The journal now uses a distinct filename.

On Mac CPython 3.11.18 and 3.14.11 the 15 combined checks above passed with warnings treated as errors. The local Tk run also passed on both. Review led to an explicit positive control for the older grant. Altering the retained historical key, request or permission file must now stop the trial before B can upload.

### Mac and Surface result

December 26, 2026, [`9260170`](https://github.com/qayshp/hum-local/commit/92601700ae2787b2fe0cca4a134023efd8d63740). The Mac ran macOS 27.3 arm64 with Python 3.14.11, Tk 9.0 and SQLite 3.55.0. The Surface ran Windows 11 ARM64 with Python 3.12.10, Tk 8.6 and SQLite 3.49.1. Both ran cryptography 51.0.1 and Bleak 3.1.0. The Surface checked the source archive digest before extraction. The normalized Python module SHA-256 on both hosts was `1093e554e541a4ef3c23e86ffac4c4429cfedc992cb486e82533b2cac9864cdd`.

The Surface staged the encrypted generation and verified the retained files before the Mac coordinator exited. The new Mac process rejected the obsolete permissions. Its isolated historical control accepted the same synthetic A key and request that the current policy denied. The Surface retried B's offline correction after a dropped reply. Both sides compared all four hashes at six before the Tk review cited the two competing decisions. At seven A was still blocked, B had no pending edits, and each person had one session. The Surface worker temporary directory was empty after exit.

The encrypted generation SHA-256 was `5d33bb98fc803504e614ed35c3d9d6f0e06d9cb123c5b4df64ccf010ed5e2a20`. These hashes are comparisons within one run. Each new trial uses fresh keys and IDs.

| SHA-256 | Before loss and after restore at five | Survivor and relay after review at seven |
| --- | --- | --- |
| Ordered journal | `c06b403da6bafa8a16d34e9b03630bb0ce845355d9fdb58af3821b363549227f` | `c96c5e68afdcf27dfc3b8c4ea038eb7db81aa26ea7a60d12ac9341059adc60bc` |
| Projected history | `80f6d8e061000ba29bf93d189e1fbda09175b9d39c8cac0ccf4bc7763ebe6ca6` | `7f927028fd3ec7b9709e6ffa5e95b3a6d6d317307af834869b844baf15b3362d` |
| Portable ZIP | `90c70b681fde16e7a88c6ffc19d35f5d1f91dbf84802462de579bb99f9f48a7d` | `c0b13cede5befdd235ed652cf8ae6d6b194a431915f844cfa77efba36c3fb564` |
| Dashboard rows and labels | `8c82c0895f53618c5c82d3673d648aacd29b5c66e7aa07a57e3f4832e5f71dcf` | `c4a0f24061be3be26389bd661ccf1c59f17dfb1b8f813bc4b978c1d877490409` |

A clean Mac source archive passed all 643 tests. With warnings treated as errors, Mac Python 3.11.18 and 3.14.11 each passed 104 sync tests, ten scoped tests and the two Windows regression files. Both ran the headless coordinator trial and the existing Tk client-loss, conflict, restricted and replacement trials.

Windows passed 163 checks with one existing skip because Windows locks an open SQLite file. Its focused run used `python -B -s -X utf8 -Werror -m unittest discover -s tests -p PATTERN` with each of `test_coordinator_windows.py`, `test_recovered_review.py`, `test_sync*.py`, `test_scoped*.py`, `test_assignment_review.py`, `test_dashboard*.py`, `test_consolidated*.py`, `test_consolidation.py` and `test_reported_duration.py`. Quote the pattern.
