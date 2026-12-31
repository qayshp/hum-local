# Preserve and restore research files

For an authorized custodian of the [original research collection](preservation-handoff.md#which-archives-to-use). Ordinary development needs only the synthetic checks below. The [catalog demo](artifact-catalog.md) and [household recovery drills](recovery-drill.md) use fictional data. Their formats and keys are separate.

**Protect the working key.** A second encrypted copy helps after loss of a file or disk only if the corresponding identity survives. Replacing a computer, reinstalling software or enrolling a new identity cannot unlock an old generation. Never erase the originals based on a copy count.

## First checks without private data

Use Python 3.11+ as [described here](../CONTRIBUTING.md#establish-a-baseline). Install [age and age-keygen](https://github.com/FiloSottile/age#installation) from a trusted source for the encryption tests. Both must be on the path. Use the same or a compatible release for recovery. The Mac trial used age 1.4.0.

```sh
age --version
python -B -S -Werror -m unittest discover -s tests -p "test_research*.py"
```

The tests generate temporary data. Check the skip count. Without the two age programs, the encrypted round trip, independent selection and failure cases skip. A valid run rejects changed or truncated ciphertext, a different identity, a mismatched source list, links, altered file content and existing destinations. It leaves no published restore after a failed check.

## Recover an existing generation

1. Ask the custodian for the generation, format, approved encrypted copy, matching local key reference and separately recorded checksum or selection. Keep private paths, selections, receipts, keys and contents off GitHub. Use a private, unsynced, writable local work area outside the checkout. Budget space for the full plaintext and any local copy of the ciphertext. Use physical paths without symlinks or Windows junctions. Avoid shared accounts and automatic indexing or uploads.
2. Compare the encrypted file's length and SHA-256 to the trusted receipt **before** using the key. Stop on a mismatch or partial transfer. The Mac format below is an [age](https://github.com/FiloSottile/age) stream containing an uncompressed tar with a versioned file list. The [Windows collection](#windows-collections) has its own recovery procedure. Both use the same filename suffix. Identify the producer before choosing a tool.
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

## Independent custody and off-site copies

One failure to plan for is losing both the key and the computer used to make an archive. Another is losing access to the storage account. A useful recovery test must describe which of these failures it covered.

### Prepare a recovery recipient

Use a separate owner-controlled environment. Agree on the destination, recovery custodian and access method before using private material. Preserve the current working keys. The [age identity instructions](https://github.com/FiloSottile/age#usage) describe generating a new identity and deriving a public recipient. Store the recovery identity outside the archive account and the original computer. For example, an owner can keep it in a separate encrypted vault with a tested offline recovery method. A passphrase for a locked identity must also survive loss of the computer. Keep all these inputs out of chat, shell arguments, logs and public repositories.

Supply **only the public recipient** to the archive producer. Compare it with the custodian's copy over a separately trusted channel. A passphrase can protect the new **identity file**. It cannot unlock existing archives addressed to a different key. Keep both the locked identity and its separately saved passphrase accessible after the loss of either computer. Keep both out of the archive account.

### Test the independent copy first

Use age and Python 3.11+ as above. Replace the placeholders with private paths outside the checkout. Work in an unsynced directory. The [trial](../tools/research_recipient.py) generates a disposable original key and sample, renews that sample for the supplied public recipient, then discards the original. It needs no existing archive, Keychain entry or owner identity.

```sh
python -B -S tools/research_recipient.py --trial --recipient RECOVERY_PUBLIC.txt --destination NEW_TRIAL
```

On the recovery host use the resulting ciphertext, the separate trial receipt and the independently held identity. Leave the originating computer and its keys unavailable. Use an existing private scratch directory.

```sh
python -B -S tools/research_copies.py --receipt NEW_TRIAL/receipt.json --source NEW_TRIAL/ciphertext
python -B -S tools/research_backup.py verify --identity RECOVERY_IDENTITY.age --archive NEW_TRIAL/ciphertext/trial.tar.age --scratch LOCAL_SCRATCH
```

Expect **one file and 256 bytes**. With an [age passphrase-encrypted identity](https://github.com/FiloSottile/age#usage), use a private interactive terminal for the hidden prompt. Stop if the prompt is unavailable. Never put the passphrase on the command line. The Mac terminal check below exercised this path. A generated test proves only that this reader and key work together. Repeat with the intended archive format before relying on recovery.

### Renew one collection

Only after the recipient check passes, run on the origin with the **original** key and approved archives.

```sh
python -B -S tools/research_recipient.py --source ORIGINAL_FOLDER --receipt ORIGINAL_RECEIPT.json --keychain LABEL --recipient RECOVERY_PUBLIC.txt --destination NEW_GENERATION
```

For an existing native age identity file, substitute `--identity IDENTITY_FILE` for the Keychain option. The [renewal tool](../tools/research_recipient.py) verifies the original encrypted files, streams plaintext between two local age processes and creates a new generation for a single independent public recipient. It checks both processes, the source receipts again and the new encrypted bytes. The original files and keys remain unchanged. The inner format and manifest are unchanged, so a Windows-format collection still needs the Windows reader. A successful encryption does not prove the recipient holds the right key.

### Copy and retrieve

The [copy checker](../tools/research_copies.py) accepts a trusted private JSON array with one object per encrypted file. Each object contains a portable `name` ending in `.tar.age`, integer `bytes` and lowercase `sha256`. The renewal tool creates this list as `NEW_GENERATION/receipt.json`. Keep a trusted copy outside the archive location. The original Mac receipts use the same shape. The Windows kit's full restore receipt also contains per-collection counts. Preserve it privately for the Windows reader.

```sh
python -B -S tools/research_copies.py --receipt NEW_GENERATION/receipt.json --source NEW_GENERATION/ciphertext --copy NEW_PRIVATE_DESTINATION
python -B -S tools/research_copies.py --receipt TRUSTED_RECEIPT.json --source RETRIEVED_FOLDER
```

The first command prechecks the listed files, copies only those files into a new directory and reads them back. It skips unlisted items and refuses links and existing destinations. Inspect the receipt before use. A header and hash alone cannot decide what belongs in a backup. Use an explicitly approved private destination, check available space and avoid shared folders. Leave keys, recovery instructions with private locations, source lists and recovery receipts outside the upload folder.

For a sync provider, check that upload completed on the provider. A local cache, placeholder or successful copy into a sync folder alone is insufficient. Retrieve into a new directory on a clean host and run the second command against a receipt obtained independently. Then follow [recovery](#recover-an-existing-generation) with the matching identity and the trusted selection. A portable selection can replace each original `source` with a dummy string for recovery only. It still contains private names.

Record the host, generation, counts, byte comparisons and which inputs were unavailable. Distinguish a temporary recipient from a durable recovery key, and an encrypted peer copy from an off-site copy. Retain older verified generations until a replacement has passed retrieval and recovery. Keep any recurring schedule or deletion policy a separate owner decision.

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

Both Mac sets passed repeat checks with a private offline copy of the [restore tools at `784ad67`](https://github.com/qayshp/hum-local/commit/784ad67a6ecd8d4a3e55dc9253bcfe23f9633e2e). A separate clean export of the same source passed 828 Python tests on CPython 3.14.11 with age available and warnings treated as errors. Those tests use generated inputs.

### Windows collections

The December 29 Surface investigation reported two isolated restores with matching source lengths and SHA-256 values, including a repeat with its standalone `Restore.py`. Use the custodian's Windows kit, its private instructions, original key reference and a new private destination. Retain the kit with the recovery instructions. The Mac selection checker expects a different internal manifest. A Windows restore of the five shared archives should recover the following sets.

| Surface collection | Files |
| --- | ---: |
| Android hum packages | 38 |
| Firmware packages | 3 |
| Public benchmark data and source inventory | 134 |
| Synthetic inputs, expected results and historical source snapshots | 131 |
| Research helpers and inventories | 183 |
| **Total copied between computers** | **489** |

The Surface also restored one household-specific script from a separate local-only encrypted file. All 102 originally unmatched Surface helpers were represented across the sets. The Android and firmware groups overlap with the Mac collection. Adding the file counts would overstate unique coverage.

**Windows format after renewal.** Preserve the original private kit and its full `Receipts.json`. Work on a separate copy. For the renewal input, select only `android`, `artifacts`, `benchmark`, `fixtures` and `sources`. Map each entry's `file` to `name` and copy its `bytes` and `sha256` into the three-field list above. Exclude the local-only collection.

1. Put the renewed archives under `encrypted/` beside the private `Restore.py`. Retain the matching age executable or specify `--age` with its path.
2. Make a separate `Receipts.json` keyed by the original collection titles. Match the original `file` to exactly one new `name` and substitute the renewed encrypted `bytes` and `sha256`. Retain `file`, `verified` and `input_bytes`. Stop on omissions, extra names or duplicates.
3. Run the following from the new kit, once per approved group. Substitute a group name without the `hum-` prefix. Choose a fresh destination each time. Check each restored payload against independently retained lengths and hashes. Exclude the reader's top-level `MANIFEST.json` from payload counts.

```sh
python -I -B Restore.py check GROUP --identity RECOVERY_IDENTITY
python -I -B Restore.py restore GROUP --identity RECOVERY_IDENTITY --destination NEW_FOLDER
```

Test the actual key storage method on the recovery host. An interactive unlock of a protected identity in this Windows reader remains unverified. Retain a tested copy of the reader and independent checks outside the originating computer.

### Recovery reader checks

On December 31, 2026, the Mac and Surface ran the 34 focused research tests with age 1.4.0 on CPython 3.14.8 and 3.12.10 respectively. The Windows run also verified a 70,000-byte generated sample after removing the Mac source. In a separate test the private Windows reader checked and restored a renewed synthetic archive with an independent native identity and rejected an incorrect payload count. The disposable origin key and archive were gone before the restore.

On macOS 27.3.1 a disposable passphrase-protected age identity opened the 256-byte trial through the Python reader in a private terminal. The wrong test passphrase failed. The local preparation helper's file creation and refusal to overwrite were checked with generated inputs. No owner passphrase was used. The [trial option at `7e65c45`](https://github.com/qayshp/hum-local/commit/7e65c45fd860cf5d8081f126f831e8a5f7403d02) also passed from a separate offline copy of the tools.

### Copy and key custody

On December 29, 2026 local time, both computers retained the seven approved encrypted files. Each destination checked the complete length and SHA-256 against the sender. Both transfers used the existing private connection. The transfers carried encrypted archives and verification metadata. Plaintext contents and keys stayed on their original computers.

| Origin | Copied to | Encrypted files | Encrypted bytes | Verification |
| --- | --- | ---: | ---: | --- |
| Mac | Surface | 2 | 20,923,986,614 | Both restored on the Mac. Both copies matched on Windows. |
| Surface | Mac | 5 | 3,858,859,895 | The Surface reported two restores. Mac hashes matched the Windows files measured before and after transfer. |

The Mac helper archive also made a round trip through the Surface. After retrieving the second copy, the Mac restored all 607 entries again and matched the independent private selection. The large primary archive received a full destination hash check. In that trial each origin alone decrypted its own archives. One additional encrypted household-specific file remains exclusively on the Surface.

### Off-site retrieval and independent restore trials

**December 31, 2026 local time.** The [copy and renewal tools at `a91f58d`](https://github.com/qayshp/hum-local/commit/a91f58d71d868be5108618e20a6ccec6eb022336) ran on the original research sets with age 1.4.0. The two checks answer different questions.

**Can we retrieve the originals?** All seven previously mirrored ciphertext files, **24,782,846,509 bytes**, were copied to a private iCloud Drive folder on macOS 27.3.1. Initial local checks passed while the provider still reported upload errors. After each upload was confirmed, the Mac [released only the cached cloud copy](https://developer.apple.com/documentation/foundation/filemanager/evictubiquitousitem%28at%3A%29), observed the item as unavailable locally and requested a new download. Every retrieved length and SHA-256 matched its separate receipt. Final checks found only the seven expected files, all uploaded, unshared and free of reported conflicts or upload errors. Keys, selections, receipts and the household-only archive were excluded. This tested retrieval using the same Mac and storage account. No automatic schedule or independent retention policy was configured.

**Can the other computer restore the contents?** Each receiving host generated a disposable identity and supplied only its public recipient. The origin used its own working key to prepare a new encrypted copy. After input closed, the receiver checked the encrypted bytes and recovered the contents locally. Each restored relative path, length and SHA-256 had to match the source list. The following counts describe payloads in the temporary generations.

- **Surface to Mac.** The private Windows reader first restored the five approved collections on Windows. After checking the payloads against their manifests, Windows repackaged them in one temporary portable archive. The Mac restored **489 files, 3,857,396,706 bytes**, after the transfer process exited. An initial count included a generated `MANIFEST.json`. Excluding this metadata while still validating its contents reconciled the counts. This exercised a conversion, so recovery of the five original Windows-format archives still needs the Windows kit.
- **Mac to Surface.** The Mac streamed each approved set to a new recipient without changing the inner format. Windows restored the supplemental **607 files, 32,773,773 bytes** and the primary **159 files, 20,885,340,329 bytes**. Both matched their private selections. The primary also matched all six published evidence groups with no missing, extra or duplicate entries. The input streams closed before each restore. The return channel remained open for the result. Both hosts removed temporary recovery data after comparison.

**What is still at risk?** Both machines stayed powered on. The tests separated preparation from recovery and used disposable recipients. No working identity crossed between computers. **Loss of either origin could still make its original archives unusable, including the off-site copies.** The owner deferred passphrase entry. The next step is to [test a separately retained identity](#test-the-independent-copy-first), renew the approved sets, preserve the matching readers and receipts independently, then retrieve and restore the new generation without the originating computer. Require every expected file, length and digest before treating key custody as verified.

Keep this evidence separate from [issue 17](https://github.com/qayshp/hum-local/issues/17). Real research file recovery does not verify current household permissions, a scheduled job, independent key custody or recovery after losing the only working identity.
