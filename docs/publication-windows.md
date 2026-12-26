# Recovering an interrupted publication on Windows

**Keep a partial restore isolated and retry in a new, empty location.** The [generation reader](../hum_local/sync_generation.py) cleans up ordinary errors. An abrupt exit between publishing the two files left a history database without its permissions. The directory also held private material, so cleanup after a real interruption needs an explicit retention decision.

## Repeat the synthetic check

Use a source checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks).

```powershell
python -B -s -X utf8 -Werror -m unittest tests/test_publication_windows.py -v
```

Expect three passes. The [test](../tests/test_publication_windows.py) uses a separate temporary directory per case and stops only a child process it starts. A reassigns the 16-second recording and uploads at revision five. The operator revokes A. B independently clears the same assignment offline and retains one pending edit. Both original enrollment keys remain available for the check.

A separate SQLite file in the fixture records the current writer generation and the digests of the encrypted history and permission snapshot. A conditional update to that file marks publication. The test reopens the file for each decision and refuses to create a missing one. This exercises the [proposed recovery rule](household-service.md#recovery-and-current-permissions) around the existing relay and generation APIs. The extra check lives in the test.

| Child exits | Observed on restart |
| --- | --- |
| Between installing history and permissions | The relay refused the incomplete pair. Reusing the directory failed without changing the surviving history. A clean restore recovered revision five and denied A. |
| After staging B's edit, before advancing the decision | Revision five stayed current. The new archive was refused. A takeover changed only the writer generation. The test guard denied the old writer's restore, query and publication attempts. The replacement resumed from five and accepted B's edit at six. |
| After advancing the decision, before B receives a reply | The entire child host directory was removed. The previous backup was refused. Losing the decision, encrypted history, permissions or recovery key one at a time stopped recovery before creating a replacement. With all four restored, B retried and cleared its queue at six. A still failed both full sync and read access. |

The final journal, projected history, portable ZIP and dashboard hashes matched an isolated reader's evidence from before the last interruption. The two sessions, three receipts, one unresolved assignment and one 8% score survived. Each edit appeared once.

**Why check the writer on reads?** In the second case the returning relay's local files agreed at revision six. Without the extra guard it served B household totals while the independent decision still specified five. The experiment checks one serialized sequence. A service also needs to recheck authority before releasing any result if takeover can race a read.

## Verification and limits

December 26, 2026. A clean archive of [`57c0646`](https://github.com/qayshp/hum-local/commit/57c06468bf1d9f8259fe3cf0db4bea0cdddff220) with the new test passed all three cases and the 27 baseline checks on Windows 11 ARM64, CPython 3.12.10, SQLite 3.49.1 and cryptography 51.0.1. A combined Windows run covering these cases, generation, permissions, coordinator and custody tests passed 42 checks. One existing open-file replacement case skipped because Windows locks the SQLite file. Both runs treated warnings as errors.

This [#17](https://github.com/qayshp/hum-local/issues/17) control used invented data and disposable keys under one login. The parent and client stores survived. No independent operators, machine failure, power loss, concurrent network requests or service upgrade were exercised. A [joint rollback of all trusted material](custody-windows.md) remains outside the guarantee. Next, repeat the three interruptions across separate hosts with the service's own authority, including a takeover while a read is in progress. Require the old response to be discarded and the same four hashes after retry.

The [service follow-up](sync-service.md#integrated-restart-and-restricted-delivery) tested the takeover during a read with a Mac coordinator and a Windows viewer. The stale result was discarded. The independent storage and whole-host interruption cases above still need a separate two-host restore.
