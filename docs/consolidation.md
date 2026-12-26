# Consolidate local history offline

The [phase 2 prototype](https://github.com/qayshp/hum-local/issues/13) copies validated exports into a separate SQLite database. It can rebuild a collection after the source files disappear. The existing desktop viewer and mobile apps still use their own stores.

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

The commands print aggregate counts. `init` and `export` require new destinations. Restore requires an already initialized empty database. Keep SQLite files private, including any sidecars. A reported error leaves previously committed data intact. Each add is a separate transaction.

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

Use `store.assign(receipt_id, person_id, review=review)` for a reviewed attribution. Choose IDs from `snapshot()["receipts"]` and `snapshot()["people"]`. Pass `None` as the person to deliberately clear an assignment. An absent or null assignment in a phone export supplies no such correction. Each call returns a decision ID. Concurrent conflicting choices produce `review`. Use `replaces=[first_id, second_id]` on a subsequent call to record their resolution. The original rows remain available. The store never writes to a toothbrush.

## Persistence and verification

The [input validators](../hum_local/consolidation_inputs.py) run before publication. SQLite stores the original input bytes by SHA-256, source references, random UUIDs for scoped identities, the review log and the representative receipt for each merged group. A [rebuild](../hum_local/history_projection.py) derives the query index and checks it against stored rows. Fresh databases allocate independent UUIDs. Import orders should agree on the evidence and counts. Restoring a collection must reproduce its exact IDs.

The [portable bundle](../hum_local/consolidation_bundle.py) contains a version 1 `consolidated` manifest and one object per distinct input under `objects/sha256/<first-two>/<digest>`. Embedded frames travel inside the original phone backups. The manifest includes the source map, IDs, decisions and representatives. Restore validates the archive and replays every input. It needs neither the original directory nor a copy of the SQLite index. Only open trusted exports. Integrity checks cannot authenticate the sender.

The current implementation rechecks the whole small collection in memory. It limits the bundle to 10,000 objects, 128 MiB per object, 32 MiB of manifest and 256 MiB total member bytes. Recovered reports have a separate 32 MiB and 25,000-row limit. A change that would prevent export is rejected. The [encrypted rehearsal](recovery-drill.md) currently supports the family and research prototypes only.

**Verification, December 25, 2026, Mac arm64, based on `37f1f30`.** The synthetic experiment above passed in both orders. Tests also checked late scores, renamed inputs, conflicts, unsupported originals, damaged input and SQL rollback, and a byte-identical export after restoring without the source directory. See the [handoff](project-handoff.md#reproduce-the-software-checks) for the tested revision. No private collection or physical phone was used.
