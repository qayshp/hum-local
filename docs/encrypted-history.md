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

- For a database, the [writer](../hum_local/encrypted_history.py) uses the read-only interface added in `d994eb1` to capture one committed transaction. It can also check an existing [v1 ZIP](../hum_local/consolidation_bundle.py). It uses the optional `cryptography` library's AES-256-GCM. Each file contains a versioned collection header authenticated as associated data, a fresh random 12-byte nonce and the encrypted ZIP with a 16-byte tag. File size and format remain visible. Authentication does not establish which generation is newest.
- Readers authenticate before opening the ZIP, enforce the [archive limits](consolidation.md#persistence-and-verification), verify every object and [replay the inputs and decisions](../hum_local/history_projection.py). The collection and several copies must fit in memory. Use small, trusted stores.
- Only data committed to this collection is included. Preserve device exports, [sync queues](sync-recovery.md) and other stores separately. No reader grants, credentials or enrollment are restored. Keep output isolated until current access is established. These commands do not schedule backups, transfer them or activate sync.

## Verification

December 26, 2026, changes based on `d609b68`, macOS 27.3 arm64, CPython 3.11.18, 3.14.8 and 3.14.11 with `cryptography` 51.0.1. The synthetic demo and [ten tests](../tests/test_encrypted_history.py) passed on each. They cover an uncommitted concurrent change, a pending duplicate, a recovered measurement with a zero, exact source and ZIP bytes, failed writes, stale sidecars, incorrect keys, altered envelopes and invalid collections inside authenticated envelopes. No family data or devices were used.

In a separate same-Mac check, the commands above ran from source in fresh processes on the fictional phone pair before any reviews. Python 3.14.11 created the key, database backup and sealed ZIP. Python 3.11.18 verified, restored and unsealed them. The restored database reproduced all three provisional sessions and one pending match. The original ZIP, unsealed ZIP and database re-export were byte-identical.

**Integrated Mac verification, December 26, 2026 at [`8cbc19c`](https://github.com/qayshp/hum-local/commit/8cbc19c6bc386e7ab316300e2ad0e59f8edcb7fd).** The ten backup tests and 16 sync tests passed with warnings treated as errors on all three Python versions above. The [saved conflict](sync-lab.md#save-the-unresolved-example-for-family-coach) was encrypted from a read-only connection, restored and displayed in the Tk viewer on 3.14.11. Filtering for 8% showed both decisions and 15,500 ms of processed time. Viewing left the database bytes unchanged. A separate installed package on 3.14.8 restored and re-exported the same generation. A 3.11.18 source reader unsealed the installed writer's database backup and sealed ZIP. Both reproduced the original ZIP byte for byte.

## Mac to Windows recovery

To repeat the test, [save a synthetic conflict](sync-lab.md#save-the-unresolved-example-for-family-coach) from the checkout. A fresh example will have different IDs and hashes.

On December 26, 2026 Pacific time, the Mac used [the Phase 6 writer at `b40c965`](https://github.com/qayshp/hum-local/commit/b40c965430dae45344add6a5370157fb2fdf27e6) on macOS 27.3 arm64 with Python 3.14.11. A development version of the [two-client lab](sync-lab.md) supplied a synthetic database **before resolving the conflicting edits**. This test stops earlier than the lab demo. The sender closed the database and removed the temporary primary after recording the expected hashes.

The Mac transferred only the encrypted backup and a disposable key through separate sessions over the same private SSH connection, to different temporary directories. The Surface verified and restored that generation to a new SQLite database, unsealed the original ZIP and re-exported the database. Windows reported Windows 11 ARM64, Python 3.12.10 and SQLite 3.49.1. Both ends used `cryptography` 51.0.1.

The Mac compared the five sender hashes against the independent Windows report. **All five matched.** These identify this run only. Use the [canonical snapshot procedure](consolidation.md#mac-to-windows-round-trip) and compare the same transferred generation.

| Synthetic evidence | SHA-256 |
| --- | --- |
| Encrypted generation | `5bf1913a1e3dff29ec2df37ece24631e70ace28b054967f05122eb03dacdae2f` |
| Mac portable ZIP, Windows unsealed ZIP and Windows re-export | `486245ebbeecbab6b18740d47e60b7bfed1ee39b936367c23e2e21505736ad37` |
| Complete projected view | `ed0854f83530a1da581e7d013d331acbf9e4593f6d2cef86286eb6c23e8e5984` |
| Source A | `e5a3d2be8eb32a4c19e29a0e487e004f418d44716c7ee5b1e2da2c25697f2f09` |
| Source B | `95e351c75596a215b72b280e91f6c542d9659b2f8feced8e770be2f768c9ae30` |

The Surface tested the [Family Coach integration at `d994eb1`](https://github.com/qayshp/hum-local/commit/d994eb10296ea65fb2650aa4f067a5c9c0923727). The [viewer](windows-quickstart.md#view-a-consolidated-family-database) showed two sessions from three receipts. One needed review and retained the 8% score, 16,000 ms of motor time and 15,500 ms of processed time. The other was unknown and unscored. Windows reported unchanged database bytes after viewing and removal of its disposable files. The sender also discarded its files. This establishes cross-computer recovery with an available operator. The sender used the original writer before it adopted the Surface read-only option. It leaves independent key custody and offsite retention untested.
