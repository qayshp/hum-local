# View only permitted brush sessions

For [#15](https://github.com/qayshp/hum-local/issues/15) and [#16](https://github.com/qayshp/hum-local/issues/16) the synthetic relay checks a current grant **before sending dashboard data**. The [ordinary Family Coach dashboard](family-dashboard.md) still opens an entire local database. Only people with permission for every record should have that file. Run this experiment with fictional data only.

## Try the controls

Use Python 3.11+, Tk with a display, the source checkout and the [recovery-drill extra](../CONTRIBUTING.md#component-checks).

```sh
python -B -m hum_local.sync_reader
```

The same-process demo starts with two people who share a name, a handle and a brushing date. Generic labels keep distinct identities separate. The bottom buttons simulate an operator changing the grant. These buttons exist only in the demo.

1. **View records** opens permitted details. Return with **Dashboard**.
2. **Keep 16 s only** retains one session, 8% estimated coverage and 16 surface estimates, including 14 recorded zeros. The person and brush filters each have one choice besides All.
3. **Revoke access** clears the view. Refresh fails while the grant remains withdrawn.
4. Close and restart to try **Keep 0.5 s only**. The retained session has no estimate. It contributes motor time and no score.

The demo combines an operator and a reader. Use separate processes below to test what actually travels to a restricted reader.

## Repeat across processes and computers

```sh
python -B -Werror -m unittest tests/test_scoped_dashboard.py tests/test_scoped_view.py tests/test_sync_reader.py
python -B -m hum_local.sync_trial --restricted-only --gui
```

For a Windows peer prepare the [dedicated PowerShell workspace](sync-process.md#repeat-with-a-windows-peer) from the same revision. Substitute your own private SSH alias and workspace basename. Run from the operator's source checkout.

```sh
python -B -m hum_local.sync_trial --restricted-only --gui --windows-ssh test-host hum-trial-01
```

Omit `--gui` for data checks without a display. With the flag, the reader exercises Tk controls, filters, metrics, detail text and clearing the old view. A remote SSH session may have its own desktop. Successful controls do not establish that someone saw a window on the interactive desktop. Confirm that the dedicated Windows temporary directory is empty after a successful run.

Omit `--restricted-only` to **also** run the [full-access recovery trial](sync-transfer.md) in a second process, with a fresh household and keys. Only do that on a trusted operator host. With current source, `--gui` also checks the restored full dashboard before enrollment. In the combined run the same computer plays both roles. Process separation tests the messages delivered to each role. It provides no isolation from an administrator of that computer.

## Expected results

| Operator action | Full reader | Restricted reader |
| --- | --- | --- |
| Narrow B's key to the second person before opening the remote view | Two sessions | Only the 16 s session |
| A assigns the longer session to the other person and syncs | Two sessions | No rows, people, brushes or dated choices |
| A restores the original owner, citing its prior decision | Two sessions | Only the 16 s session |
| Revoke B and request another snapshot | A retains its grant | Access denied and prior controls removed |

The [driver](../hum_local/sync_trial.py) checks module and fixture digests before sending a disposable key. The [reader](../hum_local/sync_reader.py) originates a fresh authenticated request on each refresh. The host compares a digest of the entire received projection and visible counts against A's authorized single-person filter. It also checks the expected session and measurements. No household journal or backup is sent to this worker.

## What the reader receives

The [relay](sync-permissions.md) selects authorized sessions, suppressing disputed, unassigned and possible duplicate records for a partial grant. The v1 [dashboard reply](../hum_local/scoped_dashboard.py) carries only session and attribution identifiers, date, motor time, a temporary brush number, available estimates and flags. Source names, brush aliases, receipt lists, notes, history revision and roster stay at the relay. Brush numbers apply to a single reply. All filter choices and totals derive from the returned rows. The [window](../hum_local/scoped_view.py) has no file picker, exports, corrections or full History view.

**Refresh is explicit.** The window discards the previous controls before requesting the next snapshot. An already open snapshot can remain visible until refresh or close. Withdrawal cannot erase earlier copies. This lab uses the existing trusted SSH channel and a disposable operator. It does not provide a background service, production enrollment, automatic revocation notifications or protection from a compromised endpoint.

## Verification

On December 26, 2026, macOS 27.3 arm64, changes based on `42ca0dd`, the combined local trial with Tk passed on CPython 3.11.18 and 3.14.11. All 61 sync and ten scoped tests passed on each interpreter with warnings treated as errors. The checks include two people with identical names, stale replies, disputed records, another household, expired grants, missing scores and inconsistent surface estimates. The reader checks completeness and recomputes the default coverage from all 16 estimated times without receiving the sensor data.

At 760 × 520, the operator panel could hide the first table row. A separate Tk 9.0 check at the new minimum of 760 × 600 verified that the first row was visible on each tab, opened details after each narrowing choice in separate runs and confirmed that revocation removed the tables and details.

### First Mac to Windows trial

December 26, 2026, [`cb9e6a0`](https://github.com/qayshp/hum-local/commit/cb9e6a07ec7e813c5a6c1659218ceb328b4cd223). A Mac arm64 operator (Python 3.14.11, SQLite 3.55.0) ran the combined trial with `--gui` over the existing private SSH connection to a Windows 11 ARM64 Surface (Python 3.12.10, SQLite 3.49.1, Tk 8.6). Both used Bleak 3.1.0 and cryptography 51.0.1. The normalized module and two fixture digests matched.

The Surface worker ran the Tk controls in its SSH session. The full Mac view retained two sessions at each assignment checkpoint. The Surface saw **one, zero, then one**, with matching permitted payload digests at all three checkpoints. The 16-second session showed 8% estimated coverage. Revocation failed the next query and cleared the window. A different process handled [recovery](sync-transfer.md#first-mac-to-windows-transfer) with fresh keys. The dedicated Windows temporary directory was empty after both trials.

The Mac ran all 583 tests without a skip from a clean archive. On Windows the operator separately ran `test_sync*.py` and `test_scoped*.py` with warnings treated as errors. Sixty sync tests and all ten scoped tests passed. Windows skipped the open-file replacement case because it locks that SQLite file.
