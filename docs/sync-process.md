# Phase 4 across processes and computers

Use this [synthetic experiment](https://github.com/qayshp/hum-local/issues/15) after the [in-process lab](sync-lab.md). The sender runs fictional client A and coordinates the relay. B runs in a separate Python process. Start with both on one host. A second mode runs B on Windows over an existing authenticated SSH connection. Both modes use the same [two original exports](shared-history.md#first-offline-experiment), journal rules and [encrypted messages](sync-lab.md#exchange-version-1).

This is an operator-controlled test. It never reads family records or scans for a brush. It starts no listener. The operator controls enrollment and can see both disposable keys. Use only trusted hosts, interpreters and source checkouts.

## Local run first

From a clean source checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks) installed, run

```sh
python -B -m unittest discover -s tests -p 'test_sync*.py'
python -B -m hum_local.sync_process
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
2. The operator starts a new B process with the same disposable key and journal. B rejects the stale reply, verifies its pending capture and resends it. A half-length encrypted reply leaves B unchanged. A complete exchange succeeds. These are deliberate message cuts within valid transport frames. No power failure or network fault is required.
3. A confirms the synthetic aliases. With the relay closed, A and B independently assign and unassign the shared recording at the same base revision. A subsequent decision supersedes both edits. The original evidence and all decisions survive.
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
```

The driver starts [B](../hum_local/sync_peer.py) through two successive SSH sessions. It checks the Windows platform, a digest of the top-level Python modules in `hum_local` with CRLF normalized, and both generated fixture digests before delivering a disposable key. The SSH channel carries the operator commands, enrollment key, encrypted exchange tokens and aggregate checks. Only the relay and client interpret the encrypted history. Keep the streams private. The control protocol is for a trusted test operator only.

On success, verify that the dedicated Windows `tmp` directory is empty. A paused or interrupted run may leave a synthetic journal there. Inspect that directory after an error. Retire only the disposable workspace created for this trial. Start a new trial with new keys. Never reuse a family data directory.

## Verification

December 26, 2026, macOS 27.3 arm64, changes based on `022489f`. The local process drill and all 24 sync tests passed with warnings treated as errors on CPython 3.11.18 and 3.14.11 with Bleak 3.1.0 and cryptography 51.0.1. Both local trials reached the four checkpoints above. The [process tests](../tests/test_sync_process.py) exercise real worker exits, mismatched source, a missing journal, unexpected operations and invalid framing. Cross-computer results require a separate Windows run.

## Limits

This exercises process boundaries and a private transport. It has no automatic discovery, independently managed enrollment, restricted-profile views, real mobile coaching, deletion protocol or background service. The restore checks rely on a trusted operator with current keys. They do not resolve a change to permissions while retaining the same key. Restoring both obsolete keys and obsolete grants could restore access. The backup of a client's projected history preserves pending decisions without its queue cursor. [Recovery boundaries](sync-lab.md#service-loss-and-recovery)
