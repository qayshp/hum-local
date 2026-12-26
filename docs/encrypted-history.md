# Encrypt and restore a Phase 2 collection

This [Phase 6 prototype](https://github.com/qayshp/hum-local/issues/17) protects one [consolidated history](consolidation.md) at a time. Each backup holds a complete portable ZIP, including the original inputs, stable IDs, source references, representative receipts and review log. Restore rebuilds the query index and unresolved reviews from that evidence.

## Try a disposable recovery

From a source checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks), run offline.

```sh
python -B -m hum_local.encrypted_history demo
python -B -m unittest tests/test_encrypted_history.py
```

The [demo](../hum_local/encrypted_history.py) imports [two fictional phone backups](../hum_local/consolidation_demo.py), confirms one brush match and records competing assignments. It captures a generation, discards the live database and captures an empty replacement. It checks both restores. The older generation must reproduce **two sessions, three receipts, one pending review** and a byte-identical portable ZIP. The demo uses a fixture in the checkout and discards its temporary files and key.

## Keep a backup and test it

Use synthetic data first. For private recovery obtain separate authorization. Work in a private, unsynced directory outside the checkout with the package and optional dependency installed. The examples assume a trusted Phase 2 database, an existing separate key directory and a fresh restore directory. Use neutral filenames. Restrict access to all three directories, including their Windows permissions.

```sh
python -m hum_local.encrypted_history keygen ../keys/collection.humkey
python -m hum_local.encrypted_history backup history.sqlite first.humbackup --key-file ../keys/collection.humkey
python -m hum_local.encrypted_history verify first.humbackup --key-file ../keys/collection.humkey
python -m hum_local.encrypted_history restore first.humbackup restore/check.sqlite --key-file ../keys/collection.humkey
python -m hum_local.consolidation summary restore/check.sqlite
```

Generate the key once. Keep the entire binary key file independently recoverable and separate from the encrypted backups. Anyone with both files can read and replace the collection. Losing the key makes its backups unrecoverable. Only the key path goes on the command line. Use a new filename for each generation and retain older verified copies in case a deletion propagates. See the [independent recovery plan](recovery-drill.md#plan-for-an-independent-restore).

If you already have a trusted Phase 2 portable ZIP, seal it directly. To recover the precise ZIP bytes, including member order and metadata, use `unseal`.

```sh
python -m hum_local.encrypted_history seal collection.zip second.humbackup --key-file ../keys/collection.humkey
python -m hum_local.encrypted_history unseal second.humbackup restore/copy.zip --key-file ../keys/collection.humkey
```

**SQLite files, sidecars and ZIPs remain plaintext.** The commands preserve existing files. `restore` requires a new database path with no SQLite sidecars. It checks a staged database after reopening it before publishing it. `verify` and direct database backup keep the portable ZIP in memory. A successful verification alone does not test database creation or independent recovery.

## Scope and limits

- The [writer](../hum_local/encrypted_history.py) reads one committed SQLite transaction or checks an existing [v1 ZIP](../hum_local/consolidation_bundle.py). It uses the optional `cryptography` library's AES-256-GCM. Each file contains a versioned collection header authenticated as associated data, a fresh random 12-byte nonce and the encrypted ZIP with a 16-byte tag. File size and format remain visible. Authentication does not establish which generation is newest.
- Readers authenticate before opening the ZIP, enforce the [archive limits](consolidation.md#persistence-and-verification), verify every object and [replay the inputs and decisions](../hum_local/history_projection.py). The collection and several copies must fit in memory. Use small, trusted stores.
- Only data committed to this collection is included. Preserve device exports, sync queues and other stores separately. No reader grants, credentials or enrollment are restored. Keep output isolated until current access is established. These commands do not schedule backups, transfer them or activate sync.

## Verification

December 26, 2026, changes based on `d609b68`, macOS 27.3 arm64, CPython 3.11.18, 3.14.8 and 3.14.11 with `cryptography` 51.0.1. The synthetic demo and [ten tests](../tests/test_encrypted_history.py) passed on each. They cover an uncommitted concurrent change, a pending duplicate, a recovered measurement with a zero, exact source and ZIP bytes, failed writes, stale sidecars, incorrect keys, altered envelopes and invalid collections inside authenticated envelopes. No family data or devices were used.

In a separate same-Mac check, the commands above ran from source in fresh processes on the fictional phone pair before any reviews. Python 3.14.11 created the key, database backup and sealed ZIP. Python 3.11.18 verified, restored and unsealed them. The restored database reproduced all three provisional sessions and one pending match. The original ZIP, unsealed ZIP and database re-export were byte-identical.
