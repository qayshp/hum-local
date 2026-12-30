# Preserve and restore research files

For an authorized custodian of the [original research collection](preservation-handoff.md#which-archives-to-use). Ordinary development needs only the synthetic checks below. The [catalog demo](artifact-catalog.md) and [household recovery drills](recovery-drill.md) use fictional data. Their formats and keys are separate.

**Protect the working key.** A second encrypted copy helps after loss of a file or disk only if the corresponding identity survives. Replacing a computer, reinstalling software or enrolling a new identity cannot unlock an old generation. Never erase the originals based on a copy count.

## First checks without private data

Use Python 3.11+ as [described here](../CONTRIBUTING.md#establish-a-baseline). Install [age and age-keygen](https://github.com/FiloSottile/age#installation) from a trusted source for the encryption tests. Both must be on the path. Use the same or a compatible release for recovery. The Mac trial used age 1.4.0.

```sh
age --version
python -B -S -Werror -m unittest tests/test_research_inventory.py tests/test_research_backup.py
```

The tests generate temporary data. Check the skip count. Without the two age programs, the encrypted round trip, independent selection and failure cases skip. A valid run rejects changed or truncated ciphertext, a different identity, a mismatched source list, links, altered file content and existing destinations. It leaves no published restore after a failed check.

## Recover an existing generation

1. Ask the custodian for the generation, format, approved encrypted copy, matching local key reference and separately recorded checksum or selection. Keep private paths, selections, receipts, keys and contents off GitHub. Use a private, unsynced, writable local work area outside the checkout. Budget space for the full plaintext and any local copy of the ciphertext. Use physical paths without symlinks or Windows junctions. Avoid shared accounts and automatic indexing or uploads.
2. Compare the encrypted file's length and SHA-256 to the trusted receipt **before** using the key. Stop on a mismatch or partial transfer. The Mac format below is an [age](https://github.com/FiloSottile/age) stream containing an uncompressed tar with a versioned file list. The Windows collection has its own recovery procedure. Identify the format before choosing a tool.
3. For the Mac format, use the **existing** Keychain label from the private instructions. Replace every uppercase placeholder with a private local value. The scratch directory must already exist. The restore destination must be new. The optional selection checks names, lengths and hashes without opening any originals.

```sh
python -B -S tools/research_backup.py verify --keychain LABEL --archive FILE.tar.age --selection LIST.json --scratch LOCAL_SCRATCH
python -B -S tools/research_backup.py restore --keychain LABEL --archive FILE.tar.age --selection LIST.json --destination NEW_FOLDER
python -B -S tools/research_inventory.py NEW_FOLDER
```

`verify` performs a full temporary restore and removes its working folder on normal exit. `restore` retains the verified files. Both read back the bytes, require the decryptor to finish successfully, and check the encrypted inventory before publishing. Never execute restored scripts, install restored applications or apply firmware as part of recovery. Inspect leftover staging space privately after a crash.

If the original selection is unavailable, omit `--selection LIST.json`. Check the restored primary collection against the published evidence at the original revision. Require all groups present, zero extras and zero duplicates for an exact primary restore. The inventory command returns 0 for complete coverage even when additional files exist, 1 for missing items and 2 for a failed check. It compares whole-file sizes and SHA-256 values without unpacking ZIPs. For helper collections use their separate private selection. The encrypted list alone cannot establish that the right generation or complete source set was chosen.

## Make a new generation

Choose reviewed source directories containing static files. Exclude personal brushing records, account outputs, signed-in guests, passwords, key material and unrelated files. Licensed deliveries can contain purchase metadata. Keep even the encrypted copies under the owner's control. The [inventory tool](../tools/research_inventory.py) selects only the first exact match for each published record, searching directories in argument order. Use the release-specific evidence, and review changes to the catalog and expected counts together. An incomplete match produces no selection.

```sh
python -B -S tools/research_inventory.py --selection NEW_LIST.json FIRST_SOURCE SECOND_SOURCE
python -B -S tools/research_backup.py create --keychain LABEL --selection NEW_LIST.json --archive NEW_FILE.tar.age
```

For a first Mac generation only, choose a new label and run `python -B -S tools/research_backup.py enroll --keychain LABEL` before creation. This stores a generated identity as a generic password in the user's default Keychain and checks retrieval. Enrollment refuses an existing item. Future generations can use the same identity. For another authorized environment with its own separately retained native identity, substitute `--identity IDENTITY_FILE` for `--keychain LABEL` on create, verify or restore. Do not put identities in the collection or pass their contents on the command line.

The selection is private JSON with one object per file in an array. Each object has a portable relative `name`, absolute local `source`, lowercase `sha256` and integer `bytes`. Use a separate, reviewed allowlist in this format for helpers outside the public catalog. The [backup tool](../tools/research_backup.py) streams selected regular files into age, checking source size and hash during the read. Only the portable names, hashes, lengths and file bytes go inside. It preserves file contents, omitting permissions, timestamps and extended attributes. Use a local filesystem supporting hard links to publish a new file without replacing an old one.

**After every creation**, perform the restore above and compare against the independent source list. Retain the previous verified generation. Copy only finished ciphertext to an authorized second location. Recompute the entire ciphertext digest there, keep the receipt privately and distinguish this check from decryption on that host. If a transfer stalls, keep the partial file separate until a complete comparison passes. Never sync a deletion across copies.

## Evidence and limits

**December 29, 2026 local time, Mac.** Based on [`cb0aece`](https://github.com/qayshp/hum-local/commit/cb0aece9a978df0f0f53a96d212a2ba3b5881c1d), macOS 27.3 arm64, CPython 3.14.8 and age 1.4.0. A new Keychain identity opened two actual encrypted collections. Both restored in isolated directories and matched the independent source lists, including every length and digest. The primary restore also matched the public inventories with zero missing, extra or duplicate files.

| Primary collection | Files | Bytes |
| --- | ---: | ---: |
| [Android hum](../evidence/android-archives.json) | 38 | 3,655,143,347 |
| [Earlier Android](../evidence/legacy-android-games.tsv) | 32 | 2,402,077,000 |
| [iPhone deliveries](../evidence/ios-release-history.tsv) | 71 | 13,148,558,041 |
| [HE1](../evidence/firmware-packages.json) and [M1](../evidence/firmware-kltb003.json) packages | 3 | 464,403 |
| [Android and iOS Unity bundles](../evidence/game-asset-evidence.json) | 12 | 149,727,442 |
| [Preservation ZIPs](game-asset-search.md#clean-linux-layout-copy) | 3 | 1,529,370,096 |
| **Total** | **159** | **20,885,340,329** |

The ZIPs preserve additional packaging evidence. Some payloads also appear individually. The clean Linux layout is included. The historical Linux ZIP was reconstructed in memory and is excluded. Running the new selector on the six restored groups reproduced all 159 hashes and sizes. Three iPhone filenames differ because the selector names deliveries by their published external version IDs. Retain the original private list for strict path checks on that first generation.

The second collection held **607 files totaling 32,773,773 bytes**. The [Mac index](experiment-inventory.md#what-stayed-local) still matched all 648 helper files before selection. The backup includes 589 of those files, plus 18 reference files such as catalogs, checksums, published documentation and a firmware wrapper. Another 59 stayed with the owner for privacy review. Name and content filters can exclude harmless code and cannot prove the absence of sensitive information. This inventory covers only selected directories and file types.

Keep this evidence separate from [issue 17](https://github.com/qayshp/hum-local/issues/17). Real research file recovery does not verify current household permissions, a scheduled job, independent key custody or recovery after losing the only working identity.
