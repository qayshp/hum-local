# Shared family history and private preservation

**Proposal with offline prototypes, updated December 27, 2026.** A family could brush offline, see the same history on a phone and a computer after reconnecting, and move the collection to a new computer if the service disappeared. Each client would still work without a Colgate account or a Hum Local server. Desktop source supports [full-database review](family-dashboard.md#review-one-session-in-family-coach). Synthetic Mac and Windows clients have exchanged changes, resolved a conflict, restricted dashboard access and recovered a lost client. A [temporary HTTP trial](sync-http.md) exercises two fictional clients through a local listener on each computer independently. Automatic synchronization and enrollment for real devices remain future work.

## Try the prototypes

Phases 1, 2, 3 and 6 share a [versioned manifest](../hum_local/shared_manifest.py). The family and research examples run independently from the repository root with Python 3.11 or later. They use only the standard library and synthetic inputs.

```sh
python -B -S -m hum_local.shared_history
python -B -S -m hum_local.artifact_catalog
python -B -S -m unittest tests/test_shared_manifest.py tests/test_shared_history.py tests/test_artifact_catalog.py
```

| Prototype | What to expect | Next check |
| --- | --- | --- |
| [Family model](shared-history-model.md) | Five receipts grouped into three recordings using two original files. One live observation awaits review. | Review aliases before relying on links between installations. |
| [Local database](consolidation.md) | With the base package installed, run `python -B -m hum_local.consolidation_demo` from the checkout. Three receipts become two sessions after confirmation. | [Windows reproduced the Mac ZIP](consolidation.md#mac-to-windows-round-trip). Try a [direct encrypted backup](encrypted-history.md) and verify the recovered history. |
| [Research catalog](artifact-catalog.md) | Seven provenance records, four local objects and five records without current evidence of independent recovery. | [Mac to Windows restore](recovery-drill.md#mac-to-windows-restore) passed for this synthetic inventory. Test separately retained storage next. |
| [Encrypted recovery drill](recovery-drill.md) | With the optional dependency, restore family and research separately from an earlier generation. | Test durable key custody and separate storage. |
| [Consolidated backup](encrypted-history.md) | Restore an older generation with the original bytes and a pending assignment conflict. [Mac to Windows recovery](encrypted-history.md#mac-to-windows-recovery) passed. | Repeat with independently retained storage and keys. |
| [Two-client sync lab](sync-lab.md) | Retry a dropped reply, review competing assignments and converge on identical history. | [Mac to Windows exchange](sync-process.md#first-mac-to-windows-exchange) passed. [Coordinator replacement](sync-coordinator.md#mac-and-surface-result) kept a revoked client blocked using the surviving peer's current permission record. |
| [In-process household service](sync-service.md) | Resume an interrupted capture, publish through a separate decision store and replace the active writer while a reviewer is offline. | [Mac and Surface clients](sync-service.md#mac-and-surface-result) converged after takeover. Independent authority hosting and automatic sync are open. |
| [Loopback HTTP service](sync-http.md) | Two fictional clients exchange originals and edits through four successive local service processes. Resume a transfer and reconcile conflicting offline corrections. | Mac and Windows loopback runs passed independently. The Mac checks include a fresh restricted view after a delivered reply becomes stale. Cross-computer HTTP, independent hosting and automatic sync remain open. |
| [Separate custody](sync-custody.md) | Replace the Mac coordinator on Windows using three processes. Reject nine combinations of missing or inconsistent inputs. | [Rolling back all evidence](custody-windows.md) can revive access. Independent operators and a durable source of current permissions remain open. |
| [Profile access](sync-permissions.md) | Narrow a grant without changing the key. Restore pre-change history under current restrictions. | Verify current permissions independently of the operator. |
| [Lost client](sync-recovery.md) | Resume an encrypted queue on a fresh installation after revoking the lost enrollment. | [Windows restored a queue](sync-transfer.md#first-mac-to-windows-transfer). [Mac recovered an unsent edit from the Surface](sync-loss.md#mac-and-surface-result) after a conflicting review. Test independent custody next. |
| [Family Coach dashboard](family-dashboard.md#try-it-without-family-data) | Trace totals to evidence and append a reviewed local correction. | [Scoped reads](scoped-dashboard.md#first-mac-to-windows-trial) and [two offline reviewers](sync-conflict.md#mac-to-windows-confirmation) passed on Mac and Windows. The [synthetic service trial](sync-service.md#restricted-reader-after-review) adds restart and delivery checks. |

The examples use invented data. The importer also accepts explicit local files and can create a persistent database. Capture formats have not changed. Only synthetic clients enroll in the lab. The [HTTP trial](sync-http.md) starts a temporary listener at `127.0.0.1` on the same computer and stops it when the trial ends.

Each collection consists of UTF-8 JSON and the exact set of included originals. The envelope requires `format` equal to `hum-local-collection`, integer `version` 1, an expected `kind` of `family`, `research` or `consolidated`, and a `payload` object. Each original has a lowercase `sha256` and byte length `size`. Repeated references can share bytes within the collection. Readers reject duplicate JSON fields, unsupported versions, mismatched collection kinds and missing, changed or extra objects. These checks establish internal consistency. Proof of origin and access control require separate evidence.

## Roadmap

Track progress and acceptance criteria in the linked issues. Some phases can proceed in parallel. The [existing project priorities](project-handoff.md#roadmap) still apply.

| Phase | Deliverable | When to start |
| --- | --- | --- |
| [1 · Unified data model · #12](https://github.com/qayshp/hum-local/issues/12) | Recognize the same person and handle across installations and retain the evidence for each link. | Start offline with [two synthetic exports](#first-offline-experiment). |
| [2 · Local consolidated database · #13](https://github.com/qayshp/hum-local/issues/13) | Import backups, recovered reports and originals in either order. Export a self-contained collection. | After the identity rules in phase 1. |
| [3 · Private archive catalog · #14](https://github.com/qayshp/hum-local/issues/14) | Locate and verify each copy of an artifact and identify missing backups. | In parallel with phase 2, sharing the manifest conventions. |
| [4 · Optional synchronization service · #15](https://github.com/qayshp/hum-local/issues/15) | Exchange offline changes between two enrolled clients and resolve conflicts. | Once the local import and export round trip works. |
| [5 · Family dashboard · #16](https://github.com/qayshp/hum-local/issues/16) | Show consistent counts, measurements, trends and assignments to authorized viewers. | Prototype on phase 2 data. Check access and convergence with phase 4. |
| [6 · Backup and disaster recovery · #17](https://github.com/qayshp/hum-local/issues/17) | Restore onto a clean host without the original Mac or service. | **Begin alongside phase 1.** Extend the recovery drill as each store becomes available. |

## Existing clients

| Starting point at [`2bb04b1`](https://github.com/qayshp/hum-local/commit/2bb04b1b91e36fa1575a502f4cc06e5944ebdc82) | Gap to address |
| --- | --- |
| The [desktop timeline](../README.md#keep-a-family-timeline) combines local sources. [Family Coach](brush-setup.md#add-a-brush-to-family-coach) can register or replace a brush locally. | [Source lists](../hum_local/history_collection.py) refer to files. A timeline CSV cannot restore the originals. The [desktop serial check](../hum_local/family.py) adds evidence for a local match. Cross-platform matching remains open in [#4](https://github.com/qayshp/hum-local/issues/4). |
| [iPhone backup](iphone-coach.md#back-up-the-iphone-coachs-history) includes all people even when filtered. [Restore](iphone-coach.md#restore-coach-history-on-an-iphone) can add missing scores while retaining local assignments. | Recovered Colgate reports, the latest motion capture and personal models are outside this backup. Document separate inputs and omissions. A whole-family file is unsuitable for sharing one person's history. |
| [Android recording exports](android-standalone-coach.md#move-a-recording-to-iphone-or-windows) use the same version 1 JSON format. They arrive unassigned on iPhone. | Timed summaries travel separately. The Android preview has no internet permission. The file exchange does not establish a shared device identity or automatic sync. |

## Responsibilities

```text
Brush -- Bluetooth --> Hum Coach clients (iPhone, Android, Mac, Windows)
                        local history + pending changes + portable export
                                    |
                          optional private sync
                                    |
                            Hum Local service
                        family database + dashboard
                                    |
                          permitted recordings
                                    |
                            Hum Local archive
                 family originals  |  restricted research catalog

      Independent encrypted backups cover each authorized collection.
```

- **Hum Coach** covers the existing coaching apps and desktop tools. Bluetooth, timers, observations and local recording stay on the client. An unavailable server must never block brushing or export.
- **Hum Local service** would reconcile family records and serve the household's permitted views. Account-free local use remains the default. Sharing requires explicit enrollment.
- **Hum Local archive** would keep original bytes and verification history. Keep family recordings and research collections in separate access and retention scopes, even when they share storage software. Research can operate without a family server. Account credentials and signing material belong outside both collections.

### What counts as one brushing

Use permanent random IDs for people, physical handles and sessions. Retain each source's own identifiers within its source and installation. Keep links reviewable so an incorrect match can be undone.

| Record | Proposed rule |
| --- | --- |
| Person | Map historical Colgate profile IDs and aliases to a household person. Names can change or coincide. |
| Handle | Keep model, manufacturer, hardware revision, dated firmware observations, private serial fingerprint where available and device-specific Bluetooth aliases. Missing or conflicting identifiers require review. A serial alone cannot settle a match. |
| Assignment | Record who used a handle and when, including shared use, replacement and retirement. A new default applies to future sessions. Preserve historical attribution, explicit unassignment and corrections. These edits have no effect on [firmware ownership](https://github.com/qayshp/hum-local/issues/7). |
| Recording and receipt | Keep a receipt for each observed transfer. A retry of the same import adds none. Within a confirmed handle, link receipts with identical verified frames to one recording. Keep equal bytes from unrelated handles logically separate. Preserve only the receipt history the source actually supplies. |
| Session | Link a brushing to its recording, live observations, recovered database rows, health intervals and later corrections where supported. Keep uncertain matches separate for review. A timestamp or file digest alone cannot identify a session. |
| Measurement | Preserve original values, source time, offset or clock uncertainty, units and input references. Separate prompt time, motor time, processed duration and estimates. Keep recorded surface values alongside each derived score with its engine and version. Missing differs from measured zero. |

The [December 25 Surface test](android-ble.md#physical-he1-transfer-on-windows) produced **three CRC-verified receipts for one recording** across two connections. The handle still reported four pending files. A history view should count the recovered recording once and leave the other contents unknown. [#11](https://github.com/qayshp/hum-local/issues/11) tracks safe access to successive files separately.

### First offline experiment

Use synthetic inputs only. The [portable fixture](../tests/fixtures/portable-iphone-history.json) already illustrates a historical person different from the current assignment. For a scored pair, take two copies of the first return value of [`scored_backup()`](../tests/test_iphone_coach_history.py). In each, keep only the first recording and set `observations` and `warnings` to empty arrays.

1. **A** removes `checkup` and sets `person_id` on the recording to `SECOND_PERSON`. Keep the roster and default brush assignment.
2. **B** sets `people` and `brush_assignments` to empty arrays. On the recording, use `SECOND_BRUSH` for `brush_id` and 6 for `brush_model_code`. Retain the [scored frame](../tests/test_timeline_archive.py). Append a copy of this row with `checkup` removed and both frame fields replaced using `original(CLASSIC)`. Omit `person_id` on both rows.
3. Save each JSON file and call [`read_history`](../hum_local/iphone_coach_history.py) separately. Its v1 receipt ID combines a local brush UUID and the frame digest. These rows tell us what each source exported. They cannot establish how many Bluetooth transfers occurred.

**Verified baseline, December 25, 2026, macOS, CPython 3.14.8, Bleak 3.1.0 at `2bb04b1`.** The reader accepted both temporary files individually. They yielded three source receipt IDs, two frame hashes and one score. Changing B's last digest caused the reader to reject B.

**[Database result](consolidation.md#try-the-synthetic-experiment), December 25.** A then B, B then A and renamed retries all retained **three source receipts, two recordings and two sessions** after confirming the common handle. Both recordings have the same device timestamp. Only the shared frame received the score and A's person. A restore in an empty store reproduced the evidence without the input directories.

The v1 reader treats both missing and null `person_id` as unknown. The [local review log](consolidation.md#review-links-and-attribution) preserves explicit unassignment, competing corrections and their resolution.

With the [base package dependencies](../CONTRIBUTING.md#component-checks), these 23 existing tests passed from the repository root. They cover the reader, archive and timeline. The paired import now has separate [integration tests](../tests/test_consolidation.py).

```sh
python -B -m unittest discover -s tests -p 'test_iphone_coach_history.py'
python -B -m unittest discover -s tests -p 'test_archive_scores.py'
python -B -m unittest discover -s tests -p 'test_timeline_archive.py'
```

### Private archive

For each application package, firmware or bootloader, game bundle and related artifact, record source, acquisition date, original filename, component and version, length, SHA-256, restrictions and [research evidence](preservation-handoff.md#which-archives-to-use). Link derivatives to their inputs. Store bytes within each permission scope at `objects/sha256/<first-two-hex-digits>/<full-digest>`. Verify length and digest on transfer, plus available format, CRC or signature checks. Record each method and result separately.

Track copies by private storage ID. Show the last observed presence, last successful integrity check and last successful independent restore separately. An offline computer has unknown current status. A checksum can identify a missing file without supplying the bytes.

For example, the [Linux ZIP](game-asset-search.md#reproducing-the-linux-zip) was reconstructed twice from the same Mac inputs. The [clean repack](game-asset-search.md#clean-linux-layout-copy) has its own identity and verified members. Neither result establishes a surviving Linux copy or recovery after losing the Mac. Keep sanitized findings in Git. Keep private paths, family data, binaries, raw logs and expiring links out of Git and issues. [Licensing and hosting](licensing.md)

### How changes travel

These are design goals. The [lab protocol](sync-lab.md#exchange-version-1) implements a bounded subset using a complete log. The [process drill](sync-process.md) runs it over local pipes or an existing private SSH connection. It rejects deletion requests and partial household access. It retries the complete transfer. A separate [scoped read experiment](sync-permissions.md) can serve one profile without releasing the full collection. Queue recovery requires a [client journal generation](sync-recovery.md) in addition to the ordinary database export.

1. Commit a local change and its pending operation together. Give it a stable operation ID and the revision the edit was based on. Retain pending work across app restarts and outages.
2. On reconnect, check enrollment and household, profile and collection permissions. Exchange changes over an encrypted connection. Verify referenced bytes before acknowledging a complete revision. Retrying an acknowledged operation must be harmless.
3. Combine independent additions, such as a score and a person assignment. Preserve competing edits and deletions for review. Record the resolution and distribute it to authorized clients. Keep prior versions recoverable.
4. Support device revocation and local export. Revocation stops future access. Copies already exported require their own handling. A lost service must leave clients able to use their local data.

### Family dashboard

The [desktop dashboard](family-dashboard.md) filters a complete local collection by person, handle and period. It shows dates, counts, trends and per-surface denominators. Undated, unassigned and disputed records stay visible. Saved report measurements and model estimates have separate views. The [two-client comparison](family-dashboard.md#compare-two-synchronized-clients) checks full-access snapshots at the same revisions before, during and after an assignment conflict.

Do not give this file to a reader who may see only one profile. Filters only affect the display. The [restricted prototype](scoped-dashboard.md) receives only permitted sessions and builds its filters and details from them. It has no export or correction controls. The [full local review flow](family-dashboard.md#review-one-session-in-family-coach) preserves earlier decisions in the selected database. There is no automatic upload of that file.

The [journal demo](sync-conflict.md) binds the review dialog to a synthetic full client instead. A single transaction appends a decision and queues it for explicit sync. Competing decisions remain visible until a reviewer supersedes both. The pending queue survives a journal reopen. The demo shows sync and backup evidence for the current session by default. Synthetic full clients can opt into [rechecking that evidence after restart](sync-status.md#recheck-status-after-restarting). See [#16](https://github.com/qayshp/hum-local/issues/16).

### Independent recovery

Sync can propagate an accidental deletion to every connected device. Preservation retains originals and prior interpretations. Backup must recover an earlier state even when all synchronized copies are lost.

Aim for **three copies across at least two storage systems**, including an encrypted copy kept separately offsite. Start with a synthetic recovery drill. Automate versioned snapshots of the database, referenced objects, permissions and manifests. Account for unsynced client records and separate exports. Keep recovery keys independently accessible.

Restore onto an empty host with the primary stores disconnected. Compare hashes, people, counts, attribution history, score provenance, unresolved changes and access restrictions. Confirm portable export still works. A missing object, wrong key or failed integrity check must prevent activation. Date the result and distinguish a same-computer rehearsal from an independent restore.

An older snapshot may predate a device revocation. Keep the restored service isolated until current permissions are reconciled. Require fresh enrollment if the current grants cannot be established. Test that a client revoked after the snapshot still cannot reconnect.

## Implementation choices still open

The [household service proposal](household-service.md) starts with a single Python writer and SQLite on local storage. The [adapter](sync-service.md) exercises bounded synthetic messages in process. A [bounded HTTP subset](sync-http.md) runs on loopback with fictional clients. A complete network API and permanent hosting remain open. Consider PostgreSQL for measured concurrency needs. Neither laptop is guaranteed to stay online.

An always-on home server or NAS could host the service later. A private LAN or optional Tailscale connection, local browser dashboard and optional Docker Compose packaging would keep hosting portable. A private hosted server adds cost and custody decisions. A managed backend adds provider dependence. No provider, stack or hosting purchase is required to start phase 1.

Before a real pilot, decide who can link identities, resolve conflicts, access each profile and recover keys. Agree on retention, deletion and restore schedules and review mobile permissions. Use fictional records and placeholder files until separately authorized for private data, deployment or device work. [Contributor boundaries](../CONTRIBUTING.md)
