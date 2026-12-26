# Consolidate local history offline

The [phase 2 prototype](https://github.com/qayshp/hum-local/issues/13) copies validated exports into a separate SQLite database. It can rebuild a collection after the source files disappear. [Viewing and filtering](windows-quickstart.md#view-a-consolidated-family-database) are read-only. Family Coach also offers [confirmed local corrections](family-dashboard.md#review-one-session-in-family-coach). New desktop captures and mobile records still use their original stores.

## Try the synthetic experiment

From the repository root with Python 3.11 or later and the [base dependencies](../CONTRIBUTING.md#component-checks), run

```sh
python -B -m hum_local.consolidation_demo
python -B -m unittest discover -s tests -p 'test_consolidation*.py'
```

The [demo](../hum_local/consolidation_demo.py) uses a processed fixture from the source checkout. It creates temporary databases, runs both import orders, repeats an input, exports, restores into an empty store and compares every projected row. No handle, account, network or family records are needed.

| Step | Expected result |
| --- | --- |
| Add [A and B](shared-history.md#first-offline-experiment) | Two people with the same display name, two brush aliases, three source receipts and three provisional sessions. One possible duplicate needs review. |
| Confirm both aliases identify the same handle | Three receipts, two logical recordings and two sessions. Both have the same device timestamp. |
| Inspect the shared recording | A supplies the historical person. B supplies one verified 8% score. Keep 16,000 ms of motor time distinct from 15,500 ms of processed time. |
| Inspect the other recording | 500 ms of motor time, no person and no score. |
| Add competing edits in the [tests](../tests/test_consolidation.py) | An assignment and an explicit unassignment stay in review after restore. A later decision can supersede both without erasing either. |

## Create a collection

**The database and its ZIP are unencrypted and may contain all family members, original sensor bytes and private identifiers.** Use an access-controlled, unsynced directory outside the checkout. Keep the source exports unchanged. Test with fictional files first. Obtain separate approval before private recovery or moving personal records between computers.

The examples assume a new private working directory containing copies of the indicated inputs and an installed package. Choose a stable local alias for each installation. Keep using it across exports from that installation, even if a filename changes. Separate installations need different aliases. Never put a real serial number or name on the command line.

```sh
python -m hum_local.consolidation init history.sqlite
python -m hum_local.consolidation add history.sqlite coach a.json --installation phone-a
python -m hum_local.consolidation add history.sqlite coach b.json --installation phone-b
python -m hum_local.consolidation add history.sqlite recovered report.json --installation recovery-a
python -m hum_local.consolidation add history.sqlite frame original.brush --installation desk --handle blue
python -m hum_local.consolidation summary history.sqlite
python -m hum_local.consolidation export history.sqlite collection.zip
python -m hum_local.consolidation init restored.sqlite
python -m hum_local.consolidation restore restored.sqlite collection.zip
```

The commands print aggregate counts. `init` and `export` require new destinations. Database creation also refuses a name with a leftover SQLite journal, WAL or shared-memory file. Keep those files together with their original database and choose another name. Restore requires an already initialized empty database. Keep SQLite files private, including any sidecars. A reported error leaves previously committed data intact. Each add is a separate transaction.

### What each input means

- **coach** reads [iPhone](iphone-coach.md#back-up-the-iphone-coachs-history) and [Android](android-standalone-coach.md#move-a-recording-to-iphone-or-windows) recording backups in the shared v1 format. The source alias, local brush UUID and frame digest identify a receipt. A later export can supply a score for the same receipt. An export row cannot establish how many physical transfers occurred. Warnings and roster defaults remain source evidence. Android timed summaries use a different format.
- **recovered** reads a [recovered Colgate report](iphone-coach.md#view-recovered-colgate-history). The installation, declared upstream digest and Realm row scope each record. Multiple reports for that row retain their own values, including profile type, timestamps, fractional duration, measured zeros and missing surfaces. The original upstream JSON Lines file is needed to verify its declared digest. A new upstream digest can describe overlapping history.
- **frame** takes one complete CRC-bearing original and a local handle alias. Unknown layouts and unsuccessful native statuses retain their exact bytes and a warning. They do not generate sessions. Invalid checksums, lengths, known layouts, references or scores abort the input.

`sessions` counts recognized recordings only. Recovered rows and live observations have separate counts. Adding those counts could double count a brushing. No automatic match uses timestamps, display names, roster defaults or matching bytes across unconfirmed brushes.

## Review links and attribution

Use the [Python interface](../hum_local/consolidation.py) for local decisions. The demo's aliases below are fictional. Use the private snapshot to inspect source evidence and choose the right IDs. Each decision requires reviewer, time with offset and reason. This program records those claims without authenticating the reviewer.

```python
from pathlib import Path
from hum_local.consolidation import HistoryStore

review = dict(by="fixture operator", at="2026-12-25T12:00:00-08:00",
              reason="Both synthetic aliases refer to the same handle")
with HistoryStore(Path("history.sqlite")) as store:
    before = store.snapshot()
    def single_alias(installation):
        alias, = (key for key, row in before["brushes"].items()
                  if row["installation"] == installation)
        return alias

    store.confirm_handle(single_alias("phone-b"), single_alias("phone-a"), review=review)
    after = store.snapshot()
```

Confirm only after independent evidence identifies the brush. Conflict in the observed model codes blocks a merge. Every verified HE1 score also requires a compatible model. Keep a pre-review export. To undo a mistaken handle match, restore that earlier generation separately and replay later valid changes. The prototype has no interactive undo.

Use `store.assign(receipt_id, person_id, review=review)` for a reviewed attribution. Choose IDs from `snapshot()["receipts"]` and `snapshot()["people"]`. Pass `None` as the person to deliberately clear an assignment. An absent or null assignment in a phone export supplies no such correction. Each call returns a decision ID. Concurrent conflicting choices produce `review`. Use `replaces=[first_id, second_id]` on a subsequent call to record their resolution. The original rows remain available. When acting on a previously displayed view, pass `expected_revision=HistoryStore.revision(reviewed_snapshot)` to `assign`. A stale revision fails inside the write transaction. Refresh the view and repeat the review. The store never writes to a toothbrush.

## Persistence and verification

The [input validators](../hum_local/consolidation_inputs.py) run before publication. SQLite stores the original input bytes by SHA-256, source references, random UUIDs for scoped identities, the review log and the representative receipt for each merged group. A [rebuild](../hum_local/history_projection.py) derives the query index and checks it against stored rows. Fresh databases allocate independent UUIDs. Import orders should agree on the evidence and counts. Restoring a collection must reproduce its exact IDs.

The [portable bundle](../hum_local/consolidation_bundle.py) contains a version 1 `consolidated` manifest and one object per distinct input under `objects/sha256/<first-two>/<digest>`. Embedded frames travel inside the original phone backups. The manifest includes the source map, IDs, decisions and representatives. Restore validates the archive and replays every input. It needs neither the original directory nor a copy of the SQLite index. Only open trusted exports. Integrity checks cannot authenticate the sender.

The current implementation rechecks the whole small collection in memory. It limits the bundle to 10,000 objects, 128 MiB per object, 32 MiB of manifest and 256 MiB total member bytes. Recovered reports have a separate 32 MiB and 25,000-row limit. A change that would prevent export is rejected. For an encrypted generation, use [Phase 6 backup and restore](encrypted-history.md). It can capture the database without first writing a plaintext ZIP or seal an existing export.

## Verification

**December 25, 2026, [`52208f0`](https://github.com/qayshp/hum-local/commit/52208f0600e93354bf39e79cf4b222573f4921e6), macOS 27.3 arm64.** Both import orders passed. The 29 consolidation tests passed on CPython 3.11.18, 3.14.8 and 3.14.11. They cover late scores, renamed inputs, conflicting reviews and models, unknown originals, damaged input, SQL rollback and preserving session IDs when a later export adds a receipt. The [full suite](project-handoff.md#reproduce-the-software-checks) passed on 3.14.11.

An additional 25,000-row synthetic report survived export and reload with equal projected rows and byte-identical ZIPs. Attempting a 25,001-row report failed without changing that store. These checks used small synthetic rows. Size limits can apply before the row limit.

The separate four-input exercise ran the installed commands and the Python example above. The additional recovered report had one measured zero and a fractional duration. The standalone original was a different frame from the [family example](shared-history-model.md). Confirming the two phone aliases left **four sources, four receipts, three recording sessions and one separate recovered row**. This is a different dataset from the two-phone demo. No private collection or physical phone was used.

### Mac to Windows round trip

On December 25–26, 2026 Pacific time at `52208f0`, the Mac sent that exact four-input ZIP through a private connection. The Surface restored it into an empty database, exported it again and restored the Windows export into a second empty database. Both databases passed SQLite integrity and foreign-key checks. The Windows re-export was byte-for-byte identical. A separate Mac check restored the same ZIP using Python 3.11.18 and also reproduced it exactly.

All three device timestamps were equal. Only the 16,000 ms session had a person and an 8% check-up. Both 500 ms sessions retained unknown attribution and no score. The recovered row preserved 123.5 ms duration, 0 ms effective surface time and zero passes. No installation of Colgate Connect or access to the original input directories was required on Windows.

| Synthetic evidence from this transfer | SHA-256 |
| --- | --- |
| Mac ZIP and Windows re-export, 9,172 bytes | `854a3a683fa74e688d3b890f52a48d0e2ed5554c27e7b9ab2fb5e3dae2ab8a3a` |
| Complete projected view | `1ba5dd1d95963fb4cf7a4dadce6b8a8760223cdda24dcba09e40d4bf0f099d66` |
| Manifest | `4502231883637f0cfe4ea146aeb1ac63420ebd15853f68e4898f1f540c6985a5` |
| Phone A, 1,034 bytes | `e5a3d2be8eb32a4c19e29a0e487e004f418d44716c7ee5b1e2da2c25697f2f09` |
| Phone B, 2,714 bytes | `95e351c75596a215b72b280e91f6c542d9659b2f8feced8e770be2f768c9ae30` |
| Recovered report, 393 bytes | `25f875e5a4deabe8611e7c26ae080025ea3feb19ab2ff7de83bcc62fbd61ba30` |
| Standalone frame, 28 bytes | `c5a011f0997120c1a6158b53af49347f22aae94f0231edeaffb5c9459815f022` |

To compare views, hash the UTF-8 bytes of `json.dumps(store.snapshot(), sort_keys=True, separators=(",", ":"))`. Compare with the sender for that specific collection. A fresh import allocates new IDs. This ZIP test is separate from the earlier [encrypted family and research transfer](recovery-drill.md#mac-to-windows-restore). Independent retention and long-term key custody remain open.
