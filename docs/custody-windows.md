# Separate recovery inputs on Windows

**An old permission record and its matching witness can agree after access has changed.** The [Windows regression](../tests/test_custody_windows.py) retains a separate pointer to the latest accepted witness. It checks that pointer before calling the [generation reader](../hum_local/sync_generation.py). This check lives in the test. The reader relies on its caller to supply the current decision.

## Repeat the check

Use Python 3.11+ with the [recovery-drill extra](../CONTRIBUTING.md#component-checks) in a source checkout.

```powershell
python -B -s -X utf8 -Werror -m unittest tests/test_custody_windows.py -v
```

Expect three passes. The experiment starts at revision four, keeps an earlier generation and rotates the recovery key. A moves the 16-second recording to the first person and uploads. Revoking A changes the permissions at revision five without changing the encrypted history. The test removes the original coordinator directory before rebuilding.

Four temporary directories represent four retention roles. The witness records the SHA-256 digests of the encrypted archive and permission snapshot. A trusted operator retains the digest of that exact witness separately in memory.

| One input changed at a time | Missing | From another collection | Previously valid |
| --- | --- | --- | --- |
| Encrypted history | Refused | Refused | Revision four refused |
| Recovery key | Refused | Refused | Key for revision four refused |
| Permissions | Refused | Refused | Pre-revocation permissions refused |
| Witness | Refused | Refused | Pre-revocation witness refused |

None of those twelve attempts created a replacement directory. A complete revision-four control restored successfully under its own earlier decision.

- **Joint rollback.** With the same revision-five archive, recovery key and enrollment keys, trusting the old policy, witness **and pointer** returned household totals to A. With the current pointer, the same policy and witness were rejected before restore. Missing or stale pointers also blocked the current files.
- **Current inputs.** A could neither read totals nor sync. B synced to five and matched the original journal, projected history, portable ZIP and dashboard digests. B then cleared the assignment while citing A's decision. The replacement committed at six and the test discarded the reply. Retrying left the journal unchanged, cleared B's queue and still denied A.

This is one Windows account on one host. The experiment uses synthetic data, disposable keys, plaintext permission snapshots and a surviving test process. It does not establish independent custody, survival of the trusted pointer after computer loss or protection if every copy is rolled back together. The [cross-computer coordinator trial](sync-coordinator.md) covers process replacement separately.

## Proposed Windows household service

| Decision | Windows requirement and acceptance check |
| --- | --- |
| Offline operation | Keep capture and review in the local client. Make hosting opt-in. Use a separate low-privilege service identity for an always-on host. Keep working offline during sleep, network loss or service upgrades. Retry by stable event ID after resume. |
| Enrollment and permissions | Require an owner-approved, expiring invitation and a distinct device identity. Give each role explicit profile and operation grants. Check them at every read, upload and export. Restricted clients receive only their permitted projection. Revoke and retest with the old device credential. |
| Durable writes | Acknowledge only after a durable commit. Keep accepted event IDs and the applied history head consistent across crashes. Use the SQLite backup API for committed snapshots. Test power loss during publication, disk full and locked files. Reopen and verify the generation before advertising success. |
| Custody | Place encrypted history, portable recovery material and protected permissions under independent access controls. Use user-scoped [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) for local credentials. Retain a separately recoverable key because normal DPAPI access depends on the account and computer. |
| Freshness and restore | Advance an independently retained permission version and witness pointer for every grant change, even with no history change. Have a surviving owner confirm the latest decision. Keep sharing disabled if that record is unavailable or inconsistent. Restore into an empty directory, verify history and revocation, then explicitly resume. Test loss of the latest pointer and recovery through fresh enrollment. |
| Packaging | Offer a [signed MSIX](https://learn.microsoft.com/en-us/windows/msix/package/signing-package-overview) for the desktop client and a separately signed host installer with explicit administrator consent. Exercise ARM64 and x64 upgrades, uninstall, data retention and restore onto a clean PC. Keep diagnostics free of keys, names and brushing records. |

## Verification

December 26, 2026. A clean [`32bf09f`](https://github.com/qayshp/hum-local/commit/32bf09f423503618eb48874c42861346b317a463) archive with the new test on Windows ARM64 used CPython 3.12.10, SQLite 3.49.1 and cryptography 51.0.1. All three custody tests and all 27 baseline checks passed with warnings treated as errors. Of 26 related checks across coordinator recovery, generation, permissions and the two earlier Windows recovery tests, 25 passed and one skipped because Windows locks the open SQLite file. No service was installed or started.
