# Phase 4 across processes and computers

Use this [synthetic experiment](https://github.com/qayshp/hum-local/issues/15) after the [in-process lab](sync-lab.md). The sender runs fictional client A and coordinates the relay. B runs in a separate Python process. Start with both on one host. A second mode runs B on Windows over an existing authenticated SSH connection. Both modes use the same [two original exports](shared-history.md#first-offline-experiment), journal rules and [encrypted messages](sync-lab.md#exchange-version-1).

This is an operator-controlled test. It never reads family records or scans for a brush. It starts no listener. The operator controls enrollment and can see both disposable keys. Use only trusted hosts, interpreters and source checkouts.

## Local run first

From a clean source checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks) installed, run

```sh
python -B -m unittest discover -s tests -p 'test_sync*.py'
python -B -m hum_local.sync_process
```

To also close the input stream partway through a reply, repeat the drill with `--cut-stream`. This selects an additional failure mode in place of the graceful pause.

```sh
python -B -m hum_local.sync_process --cut-stream
```

A successful run prints one JSON report with environment versions, input and source digests, counts and checkpoint hashes. Expect the following results. Compare hashes **within the same run**. Each run creates new random identities.

| Checkpoint | Confirmed events | Pending | Decisions | Scored session |
| --- | ---: | ---: | ---: | --- |
| Both confirm the match | 3 | 0 | 1 | Assigned to the historical person |
| Both see the conflict | 5 | 0 | 3 | Needs review |
| Both receive the resolution | 6 | 0 | 4 | Assigned again |
| B after revocation and a private edit | 6 | 1 | 5 | Needs review locally |

At the first three checkpoints A and B must agree on the complete report. Each [independent check](../hum_local/sync_evidence.py) hashes the ordered journal, the canonical projected view and the portable ZIP. It creates a fresh Phase 2 database, [encrypts and restores it](encrypted-history.md), reopens it read-only and requires the same view and byte-identical ZIP. Each side retains two sessions from three receipts, one 8% score and motor times of 500 and 16,000 ms. The model reports 15,500 ms for the longer session.

## What the experiment interrupts

1. Both clients capture while sharing is off. B opts in. A separate relay process rejects half of B's encrypted request, commits a complete retry once and exits. The [driver](../hum_local/sync_process.py) deliberately withholds the reply. B closes its journal and exits normally.
   With `--cut-stream`, the driver instead writes half of the framed reply and closes only B's standard input. The receiver must detect a partial line and exit with status 75. The driver rejects an ordinary exit or a generic SSH failure. B keeps its committed journal. This tests a real end of stream under operator control. It does not simulate loss of power or an unannounced system crash.
2. The operator starts a new B process with the same disposable key and journal. B rejects the stale reply, verifies its pending capture and resends it. A half-length encrypted reply leaves B unchanged. A complete exchange succeeds. These are deliberate message cuts within valid transport frames. No power failure or network fault is required.
3. A confirms the synthetic aliases. With the relay closed, A and B independently assign and unassign the shared recording at the same base revision. A subsequent decision supersedes both edits. The original evidence and all decisions survive. The edits run sequentially with a common base, so this does not measure simultaneous server writes.
4. A refuses to synchronize with a relay copy from revision 3. Separately the relay revokes B after taking a revision 6 snapshot. That pre-revocation snapshot is first isolated with no keys. With only A's current key supplied, A can still synchronize. Both the restored and live relay deny B's fetch and upload. B opts out and verifies an export including its pending edit. Its journal remains the only resumable copy.

## Repeat with a Windows peer

Use an already trusted SSH alias for a Windows account whose SSH command shell accepts PowerShell. The command uses batch mode and strict host-key checking. It disables agent forwarding, port forwarding and terminal allocation. No changes to SSH configuration, host trust, firewall or routing are part of the drill.

Prepare a **new private temporary workspace** on Windows. The example assumes Git, Python 3.12 and the Python launcher. Run from the Windows checkout after fetching and checking the same tested revision as the Mac. The example creates a source snapshot without changing branches. Supply a fresh single-component workspace name each time.

```powershell
$ErrorActionPreference = 'Stop'
$w = Join-Path $env:TEMP 'hum-trial-01'
New-Item -ItemType Directory -Path $w | Out-Null
New-Item -ItemType Directory -Path "$w\src","$w\tmp" | Out-Null
git rev-parse HEAD
git archive --format=zip --output="$w\source.zip" HEAD
Expand-Archive -LiteralPath "$w\source.zip" -DestinationPath "$w\src"
py -3.12 -m venv "$w\venv"
Set-Location -LiteralPath "$w\src"
& "$w\venv\Scripts\python.exe" -m pip install '.[recovery-drill]'
& "$w\venv\Scripts\python.exe" -B -m unittest discover -s tests -p 'test_sync*.py'
```

Check each command's exit status before proceeding. Prepare dependencies from a cache for offline use. Both copies need the source fixture under `tests/fixtures`. From the Mac source root, substitute the SSH alias and the Windows workspace basename. Keep machine-specific names private.

```sh
git rev-parse HEAD
python -B -m hum_local.sync_process --windows-ssh test-host hum-trial-01
python -B -m hum_local.sync_process --cut-stream --windows-ssh test-host hum-trial-01
```

The driver starts [B](../hum_local/sync_peer.py) through two successive SSH sessions. It checks the Windows platform, a digest of the top-level Python modules in `hum_local` with CRLF normalized, and both generated fixture digests before delivering a disposable key. These checks detect mismatched lab code and inputs. They rely on the trusted host to report its environment truthfully. The SSH channel carries the operator commands, enrollment key, encrypted exchange tokens and aggregate checks. Only the relay and client interpret the encrypted history. Keep the streams private. The control protocol is for a trusted test operator only.

On success, verify that the dedicated Windows `tmp` directory is empty. A paused or interrupted run may leave a synthetic journal there. Inspect that directory after an error. Retire only the disposable workspace created for this trial. Start a new trial with new keys. Never reuse a family data directory.

## Verification

December 26, 2026, macOS 27.3 arm64, changes based on `022489f`. The local process drill and all 24 sync tests passed with warnings treated as errors on CPython 3.11.18 and 3.14.11 with Bleak 3.1.0 and cryptography 51.0.1. Both local trials reached the four checkpoints above. The [process tests](../tests/test_sync_process.py) exercise real worker exits, mismatched source, a missing journal, unexpected operations and invalid framing. A clean Git archive of [`863af4d`](https://github.com/qayshp/hum-local/commit/863af4df11656b605e9fa541754f0f61509b6904) passed all 523 Python tests on the Mac with CPython 3.14.11 and no skips. The Surface independently reported 24 sync tests and its local process drill passing on Windows 11 ARM64, CPython 3.12.10.

### First Mac to Windows exchange

December 26 at `863af4d`, before the stream-cut option. A ran from the clean Mac archive with CPython 3.14.11 and SQLite 3.55.0. B ran in a separate Windows workspace on the Surface with CPython 3.12.10 and SQLite 3.49.1. Both used Bleak 3.1.0 and cryptography 51.0.1. Two preliminary SSH checks timed out. A subsequent interactive test exchanged 40,000 and 52,000 byte lines successfully. The cause of the initial delays was undetermined.

The module digest and both original fixture digests matched before enrollment. After withholding the first committed reply, the driver closed the first SSH session and launched B again over a new one. B rejected the old reply, retained exactly one pending capture and retried. **All nine digest comparisons matched.** These are per-run SHA-256 values for the three shared revisions.

| Revision | Evidence | SHA-256 |
| --- | --- | --- |
| 3 | Ordered journal | `9591cede8e328ccde4d7f2198e3d09ccc3308ced3f8675a5204123802446b06b` |
| 3 | Projected view | `94f16f88611f9eca8482fbc1a2acf28b82d169d27eaead5ba433b7801ecc7f3d` |
| 3 | Portable ZIP | `b5a3b35f322e263b63110692884ce06ac93afb9e7ab9d034cadfa4200d4b78a6` |
| 5 | Ordered journal | `0df7570eaebc7a6a4f979ef84d8c02111f4e9789a7227c146596be0341988dc7` |
| 5 | Projected view | `bc30aeae1d5683e1988a52ce1f2a2971e134f3dc925a749b624380f28e782508` |
| 5 | Portable ZIP | `09429ebf23fa50123f32106c7a792d6f081eb1603cf51e664c43ab46a5da15b9` |
| 6 | Ordered journal | `43e9264bbcdfafc6b937eaffe56aa9913176ab4ce1b4ff40464c7b9d2e6fc447` |
| 6 | Projected view | `705a19697681739f32ded3f1e727e9cc80ef0a703f72b44fdbedae62486c0509` |
| 6 | Portable ZIP | `057141700d56fc9eb5de9d13ddac9283af580fa942d95aaa7164149523509e4b` |

When supplied with only A's current key, the pre-revocation relay copy denied B while A retained access. B's later local edit survived an encrypted export and restore without entering the relay. A still had revision 6 and no pending work. The Windows temporary journal directory was empty after completion.

### Mid-frame disconnect

The second Mac to Windows trial on December 26 used [`e373bbe`](https://github.com/qayshp/hum-local/commit/e373bbef19a300757af9815f1994a4337026c4b7) on both hosts with the versions above. All 25 focused tests passed with warnings treated as errors on both Mac interpreters. The Surface independently reported the same 25 tests and the standalone stream-cut drill passing. Its local checks with Windows PowerShell 5.1 and PowerShell 7 both propagated status 75. The Mac also ran the full 524-test suite from a clean archive without skips.

After the first commit, the Mac closed the Windows peer's input halfway through the reply. The SSH session returned the required partial-frame exit code 75. In a second SSH session B rejected the stale reply, verified its original journal with one pending capture, and retried. The same three checkpoints converged with new synthetic IDs. All nine SHA-256 comparisons matched again.

| Revision | Evidence | SHA-256 |
| --- | --- | --- |
| 3 | Ordered journal | `a6eb2d9bb740f219b1c400b5e9ed903bfb4360d865f4956d966c08d4bcd10754` |
| 3 | Projected view | `9500633240c40138a7a361a26a3783ea3a6cca71432b4640628fc854667d194f` |
| 3 | Portable ZIP | `016020478936de4c13dd3dc9cabbd1f4d4bf192d07308f930d3bb4204ebb7b3e` |
| 5 | Ordered journal | `ad600c0c5d6cd71fedafb90a8023856466f436ccf8a1faae518240710183a175` |
| 5 | Projected view | `c2425dc488cdfbb63fbb9e32e7f9cd2411fd4af96f8f181086e51b90e1f1f502` |
| 5 | Portable ZIP | `6b9dab0dcdb173e3da29ab400d6e9d920b57a16d604cdda054f1e3252c130afb` |
| 6 | Ordered journal | `4231d94fa0af2c08bbafb99b0200d9ec6108123185e8a124c12c21bbf071c5cb` |
| 6 | Projected view | `9788a825e020a5723447e5f77c88505ae74c9873d16bed2cce72ada5b6b76b73` |
| 6 | Portable ZIP | `3db828bec45a1a5c05271450b0bafdbd8cc338599d53a75bf0f58d2141865bf4` |

After revocation B preserved its extra unassignment in a local encrypted round trip. The prior resolution and new local edit remained visible for review. Both peers retained two sessions and three receipts. The Windows journal directory was empty after the trial. Neither run required a public service or a real toothbrush.

## Limits and next check

This exercises process boundaries and a private transport. It has no automatic discovery, independently managed enrollment, restricted-profile views, real mobile coaching, deletion protocol or background service. The restore checks rely on a trusted operator with current keys. They do not resolve a change to permissions while retaining the same key. Restoring both obsolete keys and obsolete grants could restore access. The backup of a client's projected history preserves pending decisions without its queue cursor. [Recovery boundaries](sync-lab.md#service-loss-and-recovery)

For the next synthetic trial, revoke access to one profile without changing the device key, then restore a pre-change snapshot. Withhold all access until the current permission set is available. A successful test must deny the restricted client both counts and originals, allow the retained client to resume and leave pending work exportable. Separately exercise recovery of the unsent journal before attempting a real rollout.
