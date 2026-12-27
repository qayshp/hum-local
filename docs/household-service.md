# A permanent household sync service

**Implementation checkpoint, December 27, 2026.** The [in-process adapter](sync-service.md) exercises a separate decision store, resumable requests, revocation and coordinator takeover. A [temporary loopback HTTP trial](sync-http.md) exercises two fictional clients through four successive service processes on one computer. The [Windows queued-view control](fresh-view-windows.md) and [Windows retained-input recovery control](retained-windows.md) add independent evidence. The routes below describe a larger protocol than the implemented HTTP subset. Production identities and deployment remain proposals.

**Design proposal, December 26, 2026.** Keep brushing, coaching, local history and export available without an account or a reachable server. Let a household opt in to one private coordinator. Start with two desktop clients and invented data. The [current experiments](shared-history.md#try-the-prototypes) run without a permanent service. Full protocol, hosting and household policy remain open.

## Where the data lives

Each full client keeps its own committed history, originals and pending changes. Commit a local edit and its queue entry together. A restricted viewer receives only a temporary projection. Neither client needs a shared database file. Bluetooth and brush commands stay entirely local.

Try one Python service on a household-controlled host with local storage. Bind to loopback for development. A later private LAN or VPN installation would still authenticate both endpoints over TLS. The host administrator can read plaintext. Encrypt live volumes, restrict staging and temporary files to the service account and keep the [research archive](artifact-catalog.md) outside this service.

Use SQLite for one serialized writer per household. Keep the ordered operations, retry index, object references, identity mappings and rebuildable dashboard index together. Store immutable originals by digest within the collection. Start with a separate authority for grants and revocations. Consider PostgreSQL if concurrent writers or measured lock waits justify operating another database. Keep both the protocol and portable export independent of that choice.

The [Surface design](custody-windows.md#proposed-windows-household-service) calls for a low-privilege host identity separate from the desktop login. Test sleep and resume, locked files, disk pressure and interrupted upgrades. Windows user-scoped credential storage can protect local enrollment. A portable recovery key must remain usable after loss of that login and computer. Treat desktop installation and enabling a host as separate choices on both platforms.

## Who can do what

An administrator approves an expiring, single-use invitation for a household, collection, device and explicit capabilities. Verify the server identity during pairing. Bind redemption to proof of possession of a device key held in the platform keystore. Issue a renewable client certificate. Keep the logical writer ID separate so a replacement can resume a verified queue after the old credential is revoked.

| Capability | Boundary |
| --- | --- |
| View selected profiles | Use the [dashboard field list](scoped-dashboard.md#what-the-reader-receives). Derive filters and totals from currently assigned, unambiguous rows. Exclude unresolved matches, notes, originals, other profiles, household revision and queue status. Give missing and forbidden rows the same response. |
| Replicate | Requires full collection access, including originals and offline export. Pause replication until grants cover any new profiles. Permit captures. Require additional reviewer rights for handle links, assignments and resolutions. |
| Administer access | Approve devices, narrow profiles, rotate credentials and revoke access. Grant history access separately. Keep recovery material outside enrollment. |

Check the current grant, expiry, collection and capability on each request and again before commit or release. Include retries and every page or chunk. Serialize policy changes with publication. Invalidate active sessions and transfers on revocation. Clear restricted views on expiry, denial or failed refresh. Opting out locally stops exchange and ignores late replies. Revocation cannot retract delivered data. Preserve pending work for local export.

Bind a restricted response to both the permission revision and the history head. A reassignment or dispute during rendering can remove a row from the viewer's scope without changing the grant. Discard the old projection and recompute under the current pair before release.

## Proposed service API

Use a distinct protocol under `/v1`. The [loopback subset](sync-http.md#implemented-http-subset) implements enrollment, bounded uploads and downloads, changes and restricted dashboard reads with fictional identities. The [lab envelopes](sync-lab.md#exchange-version-1) remain test inputs. Require bounded, strictly validated JSON metadata, reject duplicate fields and unsupported versions, and correlate each reply with its request ID and enrollment. Derive household scope from the grant. Negotiate limits before upload in a future full protocol.

| Route | Contract |
| --- | --- |
| `POST /v1/enroll` | Redeem the invitation once. Return enrollment identity, capabilities and supported versions. Manage grants through a separate local administrator interface. |
| `POST /v1/uploads`, `PUT /v1/uploads/{id}` | Declare byte length and SHA-256. Return a device-bound staging ID and next offset. Accept bounded chunks, repeat identical ranges safely, reject conflicting data and enforce quotas and expiry. |
| `POST /v1/changes` | Submit a confirmed cursor and digest plus ordered pending operations. Return committed operation IDs and revisions only after durable publication. A failed batch exposes no partial revision. |
| `GET /v1/changes`, `GET /v1/checkpoint` | Page from a verified cursor to a fixed head. For expired pages, offer a full checkpoint with the revision, prefix digest and object inventory. |
| `GET /v1/objects/{id}` | Serve bytes only through authorized committed references. Resume by range and verify complete objects before advancing the local cursor. |
| `GET /v1/dashboard` | Project the latest permitted rows on the coordinator. Return no historical snapshots or household download links. Disable response caching. |

Validate staged bytes, format, available CRCs and all references. Durably publish complete immutable objects before committing their references. After a crash, retry the transaction or reclaim abandoned objects only when no transfer, committed generation or backup needs them. Enforce [portable export limits](consolidation.md#persistence-and-verification) before accepting a change.

## Reconcile offline work

1. Give each operation a random ID, writer ID, consecutive sequence, base revision, action and immutable evidence. Reference originals by digest so a new upload ID leaves the operation unchanged. Verify the writer and confirmed prefix. An exact retry returns its previous revision. Reject changed bytes under one ID, sequence gaps, unseen dependencies and forks.
2. Apply the [identity and measurement rules](shared-history.md#what-counts-as-one-brushing). Combine independent additions. Keep conflicting assignments, including explicit unassignment, visible for [review](sync-conflict.md). Reconstruct the writer's base plus earlier queued operations. Require a resolution to cite every active decision across matched receipts in that view. Preserve concurrent decisions the writer could not see. Reject deletion until retention and recovery rules are agreed.
3. On timeout, retry with bounded backoff. On denial, pause. Confirm only operations present in the verified response and keep edits made in flight. A client behind the oldest served page downloads a verified checkpoint into a new store, checks common ancestry and replays its pending queue before switching. Isolate divergent queues for review.
4. Compact transfer pages only after testing checkpoint restore. Retain original events, evidence, sequence and retry mappings, prefix digests and decision history. A lost reply followed by compaction must still result in one accepted edit.

An upload receipt for revision six can reach a client still missing revision five. Retain the operation until the client has verified the entire prefix and its objects. Advance the cursor and retire confirmed queue entries in the same local transaction.

## Recovery and current permissions

Revocation can leave the history digest unchanged, as the [Windows control](coordinator-windows.md) shows. Track a separate policy revision. Stage each change durably. Before publishing or acknowledging it, advance an independently controlled record from the expected previous pair to the new history head and policy revision with both digests. Reconcile interrupted changes against that record before serving. This adds an availability cost. If the authority cannot confirm current state, suspend sharing. Clients can continue offline.

The authority must serialize changes for each collection. Include the active coordinator identity and a monotonic writer generation in the same conditional update. A takeover advances that generation before access resumes. Check it on reads as well as writes, so an old coordinator returning from sleep cannot serve stale grants. Make the independent decision the commit point. Never expose a staged change early.

| Interruption | Required behavior after restart |
| --- | --- |
| Staged locally, authority still at the previous pair | Keep the old head visible only under current permissions. Recheck the grant and writer generation before retrying. Discard a losing proposal. |
| Authority advanced, local publication or reply lost | Finish the matching staged transaction and its retry index before serving. If bytes are missing, obtain a verified copy or stay offline. An exact retry returns the existing revision. |
| Permission change won the race, host replaced or decision uncertain | Stop the transfer. Consult the authority again. Reject an old writer, reauthorize a current one and never downgrade permissions to match available history. |

Give separate custodians the encrypted history with its originals, the recovery keys and the protected permission snapshots. For each generation, independently retain an immutable record binding the collection, generation ID, exact file digests and key version to the logical history and policy revisions and digests. Rekeying can change the files without changing the logical state. Advance the latest recoverable generation pointer only after verified readback. Follow the [copy plan](shared-history.md#independent-recovery). Keep encrypted increments of later events, original objects and permission changes with their respective custodians. Back up [client queues](sync-recovery.md) separately. Retain older keys while their generations are needed. Report any gap between accepted changes and recoverable generations.

Require an owner-approved recovery for a specific target and generation. Before key release the key holder must independently verify the target, the authorization and the latest recovery record with the authority. Stop if any custodian is missing or disagrees. Two stale receipts can outvote a current one. Even three matching receipts can be stale, as the [Surface rollback control](custody-windows.md) illustrates. Keeping this decision and its backups outside the coordinator's rollback domain is a prerequisite for a pilot.

Restore in isolation on a clean host. Verify all three inputs against the generation record. Replay verified later changes until both digests match the current independent record. Compare journal, projection, ZIP and dashboard. Test a revoked credential before opening access. If freshness cannot be established, keep that restore isolated. Starting over requires explicit review, a new authority and fresh enrollment. Agreement among copies that all rolled back cannot establish freshness. See the [custody trial](sync-custody.md).

For a replacement full client, require a verified nonempty common prefix and a current full grant without widening the previous scope. Dry-run the pending queue before activation. Revoke the lost enrollment, issue new credentials and leave sharing off until explicit opt-in. Keep an unverifiable queue isolated for review.

## What to build and prove next

| Work | Synthetic acceptance test |
| --- | --- |
| [#15 · Exchange](https://github.com/qayshp/hum-local/issues/15) | The [loopback trial](sync-http.md) separates originals from edit metadata, resumes interrupted transfers, checks complete authorized objects before advancing a cursor and reconciles offline edits after lost replies. Next expire a cursor, page a fixed history head and verify checkpoint recovery and queued edits. |
| [#16 · Status](https://github.com/qayshp/hum-local/issues/16) | [Local journal status](sync-status.md) persists and rechecks synthetic sync and backup evidence. [Windows controls](fresh-view-windows.md) reproduced and suppressed a stale queued reply. A Mac HTTP test now invokes that reader after a delivered HTTP reply becomes stale. Next test a delayed second HTTP response, overlapping refreshes and the actual window through the loopback adapter. Keep independent restore dates separate. |
| [#17 · Recovery](https://github.com/qayshp/hum-local/issues/17) | The [Windows retained-input control](retained-windows.md) removed the original coordinator store and rejected twelve missing or outdated input combinations before replacing it. It used one Windows login and a test-only adapter. Next repeat on an independent host across a schema upgrade with separately held custody, a pending upload and an obsolete writer returning. Verify current permissions, four hashes and one accepted correction after a lost reply. |

For migration, import copies of [portable exports](consolidation.md#what-each-input-means) into an empty local store. Review provenance and compare export and restore before explicit sharing. A ZIP cannot resume a journal. Never promote lab keys or enrollments. Keep mobile file exchange available until each client passes offline, permission and recovery checks.

Stage schema upgrades on a copy. Check replay and export, pause writes, catch up and verify both heads before switching. Retain the previous store for rollback and reconcile later writes and revocations before reuse. Monitor readiness, queue delay, storage pressure, denied requests and backup age locally. Keep identifiers, payloads, paths and secrets out of logs.

Before a private pilot, choose a host, operators and independent custodians. Agree on retention, acceptable data loss and downtime. Deployment, mobile permission changes and private imports need separate authorization.
