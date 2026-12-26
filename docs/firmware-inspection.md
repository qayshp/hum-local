# Reading the recovered HE1 update packages

**December 13 findings, archive checks repeated December 25, 2026 on the Mac.** Both HE1 ZIPs open. We can read their descriptors and check the integrity of the distributed images. The HE1 firmware and bootloader remain unreadable. The [Connect M1 comparison](#connect-m1-and-he1) uses a different, readable application. No brush, live account, emulator or update service is needed for these checks.

Start with the [package provenance](firmware.md#verified-update-packages) and [file inventory](../evidence/firmware-packages.json). Keep the two original ZIPs and all derived bytes private ([licensing and hosting](licensing.md)). Use local copies and check their SHA-256 before and after analysis.

For the pending recording question, see the [M1 service map](#which-history-service-is-in-the-readable-firmware) and the [HE1 read experiments](android-ble.md#compare-read-orders-on-a-spare).

## Repeat the package checks

The [read-only verifier](../tools/verify_he1_packages.py) and [tests](../tests/test_he1_packages.py) run directly from the repository root on Python 3.11+. They need no branch switch, account or hardware. The verifier checks each whole ZIP against the committed inventory before reading its members into memory. It writes no files, rejects unfamiliar deliveries and leaves the images encrypted.

**Without vendor files**, run the following with the standard library. Expect six passes and one optional signature test skipped. The suite uses synthetic ZIPs and both public inventories. The [short digest exercise](firmware.md#descriptor-digest-byte-order) also works without the archives.

```sh
python -B -S -m unittest tests/test_he1_packages.py
```

**With private copies**, put the [two HE1 ZIPs](firmware.md#verified-update-packages) in the same private directory under their recorded names. Substitute that directory below. The standard check verifies file and member hashes, manifest roles, known descriptor layouts and embedded image digests. An unfamiliar file needs a separate inventory and review.

```sh
python -B -S tools/verify_he1_packages.py "/path/to/he1"
```

For the optional signature comparison use an isolated research environment. The tested combination on the Mac was Python 3.14, ecdsa 0.19.1 and cryptography 50.0.2. Run the following with that environment active. Only installing dependencies needs a package source.

```sh
python -m pip install ecdsa==0.19.1 cryptography==50.0.2
python -B tools/verify_he1_packages.py "/path/to/he1" --signatures
python -B -m unittest tests/test_he1_packages.py
```

To repeat the [Connect M1 comparison](#connect-m1-and-he1), ask the archive holder for the private M1 ZIP identified by the [separate inventory](../evidence/firmware-kltb003.json). Leave it outside the HE1 directory. With the optional dependencies installed, run

```sh
python -B tools/verify_he1_packages.py "/path/to/he1" --compare-m1 "/path/to/m1/pmm-kltb003-0.11.1-gru_data_pmm_20.0.2.zip" --signatures
```

Omit `--signatures` for a standard-library check of all three archives. The M1 check verifies the ZIP, members, manifest, descriptor layout, embedded digest and model label. The optional step determines the public point from HE1 alone and verifies M1 with it. The verifier uses known offsets for these exact files. We separately decoded the version, hardware and length fields for the table below.

### Verification history

- **December 13, 2026.** Codex added the original four tests at [`3e2a9bc`](https://github.com/qayshp/hum-local/commit/3e2a9bc1cbb5c56489da268dbe158b61aea25c40) and brought the suite to six at [`d126f68`](https://github.com/qayshp/hum-local/commit/d126f68fbb912c697698e8c62415501d74661735). The first synthesis used main at `c79ba48` and extracted just the verifier, tests and two inventories from [`87b720f`](https://github.com/qayshp/hum-local/tree/87b720f2df83c8e23c90bc071143c4ab7c724f7b). Five tests passed under `-S`, six with dependencies. All three ZIPs and signatures passed. The original catalog report omitted both manifest hashes, which the package analysis and independent inventory supply.
- **December 25, 2026, Pacific time.** Integration on `17f7e3c` retained the same verifier byte for byte, incorporated the [corrected measurements](#he1-package-measurements) and added a seventh test of the inventory's image types, roles and size fields. On macOS 27.3 with CPython 3.14.8, six tests passed with one optional skip under `-S` and all seven passed with the versions above. The two HE1 files and the separate M1 ZIP passed offline checks with and without signatures. No catalog or device was involved.

## HE1 package measurements

FreeBuff's [corrected package evidence](https://github.com/qayshp/hum-local/blob/1fde4a98670373c4b26d2d92624ffa6ea3c8905b/evidence/firmware-package-analysis.json) adds the storage method, six member CRC32 values, image types and size fields to the [HE1 inventory](../evidence/firmware-packages.json). Each source path there belongs to its accompanying Git revision. The December 15 report rechecked the same files. Its `signature_verified: false` means FreeBuff lacked an independent vendor key for that check. Codex separately checked [internal signature consistency](#what-the-signatures-establish). Neither establishes the publisher's identity.

| Signed initialization field | HE1 application | HE1 bootloader |
| --- | ---: | ---: |
| 1 · packed version | `0x02000012` | `0x03000009` |
| 4 · image type | 0 | 2 |
| 6 · `bl_size` in bytes | 0 | 24,116 |
| 7 · `app_size` in bytes | 155,412 | 0 |
| 8 · digest type and length | 3, 32 bytes | 3, 32 bytes |

Both 173-byte descriptors have a 100-byte command, a 96-byte initialization message at offsets 9–104 and a 64-byte signature at 109–172. Each single-component package fills exactly one size field. The digest header starts at offset 30 and bytes 36–67 match the [reversed payload digest](firmware.md#descriptor-digest-byte-order). These are zero-based, inclusive offsets in `encrypted.dat`.

On December 25 we separately compared the corrected records against the two private ZIPs. All six members were stored without ZIP compression or ZIP encryption and carried the time April 29, 2020 at 10:19. We checked their sizes, CRC32 and SHA-256, both manifests and the serialized fields above. The ZIP time has no time zone and cannot date a release. The automated inventory test checks the recorded size fields against the corresponding image lengths. The verifier checks the exact archive bytes by hash and uses fixed offsets for these known descriptors.

## What FreeBuff tested first

The [FreeBuff analysis at `03c883e`](https://github.com/qayshp/hum-local/blob/03c883ec545fb73f879180ae4b92e78f3ee918dd/docs/firmware-package-analysis.md#the-image) reports these results. We used them to avoid repeating low-information tests.

| Prior work | Limit |
| --- | --- |
| Both ZIPs stored their members without ZIP compression. The two payloads have high byte entropy. Standard zlib, gzip, raw DEFLATE, bzip2 and LZMA decoders failed. | A decoder failure or high entropy cannot identify a cipher. |
| Repeating XOR periods 1–64 showed little correlation. Treating a 16-byte descriptor field as an AES key in ECB and three CTR variants did not yield a recognizable initial vector table. | The field's purpose was unknown. A plausible first block alone would be weak evidence of successful decryption. |
| The first Android 2.17.0 trace found a custom writer that rejects HE1 and a Nordic path that takes a ZIP. | The original inference about HE1 has since been [checked in two builds](#he1-updater-selection). The custom writer restriction was checked only in 2.17.0. |
| Direct-order digest comparisons failed. | Both [reversed digest comparisons](firmware.md#descriptor-digest-byte-order) succeeded. The earlier suggestion that the descriptor hashes some other content is superseded. |

### HE1 updater selection

**December 13, 2026 · checked from `3e2a9bc`, recorded in `424ca18`.** The [updated FreeBuff analysis](https://github.com/qayshp/hum-local/blob/18bf7b70d250c4265e81eb1f39c38ff4aff948ca/docs/firmware-package-analysis.md#two-update-engines) traced the full Android model dispatch in `2bedba4` and qualified the custom writer claim in `18bf7b7`. In both builds the code selects the KLTB003 implementation for Hum Electric and hands the update ZIP to Nordic DFU. The report found no decryption call in the examined paths. It added no other package versions.

On the Mac we independently matched the two 2.17.0 deliveries and one 2.27.0 delivery and their base APKs to the [Android inventory](../evidence/android-archives.json). We matched all four 2.17.0 DEX hashes and the reported 2.27.0 DEX 3 and 4 hashes. With Android Build Tools 36.0.0 `dexdump -d` we checked the HE1 enum and case map, decoded the switch targets directly from `classes3.dex` and confirmed the ZIP calls and service references.

| Connect build | Model factory and switch payload offset in DEX | Nordic call site | Bundled library reported by FreeBuff |
| --- | --- | --- | --- |
| 2.17.0 (6825) | `em0.k.b` at `0x326f7c` | `bm0.n.o` calls `DfuServiceInitiator.setZip` | 2.1.0 |
| 2.27.0 (7002) | `iu0.k.b` at `0x34e17c` | `fu0.n.p` calls `DfuServiceInitiator.setZip` | 2.4.1 |

In both methods switch case 7 for `HUM_ELECTRIC` branches to code unit `0x4d`, which reaches the factory’s `d` method. Both updaters reference `KLTB003ToothbrushUpdaterService`. For older archives, look for the ZIP, its manifest and signed descriptor even when the filename changes. This evidence identifies the client path in code. No transfer or physical response was observed.

See [the reconciled trace](firmware-engine-trace-notes.md) for DEX fingerprints, the relative +34 jump, wrapper conditions and intervening callbacks. The same factory serves cases 1–10, including Connect M1 and HE1. The class name alone cannot identify the target brush. The [Nordic reader](firmware-engine-trace-notes.md#updater-calls) resolves the manifest filenames. No decryption call surfaced in those methods. Where the protected image becomes readable remains unknown.

The [download trace](firmware-engine-trace-notes.md#download-and-file-checks) separates a nonempty cache hit from a later whole-file CRC32 comparison in 2.17.0. The [recorded HE1 offer](firmware.md#verified-update-packages) has null firmware CRCs. We cannot tell whether that check ran for this pair. ZIP member CRCs and descriptor SHA-256 digests refer to different data and checks.

## Where the descriptors differ from stock Nordic DFU

In `1742eb5` we recorded a check of the original serialized fields in both 173-byte `encrypted.dat` files. The [Nordic v6.1.7 schema](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/dfu/dfu-cc.proto#L18-L89) accounts for the signed wrapper, image types, size slots and SHA-256 designation. Nordic's [hash implementation](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/dfu/package.py#L550-L566) reverses the bytes. The packages do not identify their build tool or its version.

| Inner initialization field | Observation in both packages | Interpretation |
| --- | --- | --- |
| 2 | Integer 49 | A DFU hardware field. Do not substitute this for the catalog hardware revision 3.2. |
| 3 | Packed integer 152 (`0x98`) | Nordic's [SoftDevice table](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/__main__.py#L556) names S132 nRF52 4.0.2. This is a declared compatibility value. The installed stack is unknown. |
| 10 | A nested message containing byte strings of 7 and 16 bytes in positions 1 and 2. Each string differs between the packages. | In the [v4 schema](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v4.0.0/nordicsemi/dfu/dfu-cc.proto) the initialization fields end at 9. In [v5](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v5.0.0/nordicsemi/dfu/dfu-cc.proto) and v6.1.7 field 10 holds boot validation, whose first subfield is an integer. That wire type differs here. |
| 11 | Integer 1 and an empty byte string in a nested message | Consistent with Nordic's generated-CRC boot validation structure shifted by one field. The vendor definition is unknown. |

The two lengths in field 10 fit a 7-byte nonce and a 16-byte authentication tag under [CCM](https://www.rfc-editor.org/rfc/rfc3610.html#section-2). This is a hypothesis. A [different Nordic community example](https://devzone.nordicsemi.com/f/nordic-q-a/37260/adding-encryption-to-secure-dfu-sdk-v15) uses a flat 12-byte nonce. Its format does not match these descriptors.

## What the signatures establish

**Both descriptors verify under one common public key.** We used the [Nordic signing convention](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/dfu/package.py#L481-L483) on the [serialized initialization message](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/dfu/init_packet_pb.py#L155-L162) with [each signature half in little-endian order](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/dfu/signing.py#L90-L101). On the private copies we used Python 3.14, ecdsa 0.19.1 and cryptography 50.0.2.

- For each signature we calculated candidate P-256 verification points using SHA-256. Exactly one point was common to both 96-byte initialization messages. The 100-byte enclosing commands and direct-order signature halves produced no common candidate in the comparison. One direct-order input had no candidate under the library's recovery method.
- A second library verified both signatures with the common point. Changing one bit at either end of each initialization message caused verification to fail in all four controls.
- The SHA-256 fingerprint of the candidate public key in DER SubjectPublicKeyInfo form is `1dc3d62ddcea3edd32b809c18cbae91d9c3a69d87033c811c1a9f017e7f944c6`. An independently published vendor verification key would let us check attribution.

The shared point comes from these two packages. Its fingerprint first appeared in the [technical note at `1742eb5`](https://github.com/qayshp/hum-local/blob/1742eb5f5c8b4ee95ec4402b0272d7a61f29a043/docs/firmware-inspection.md), then in the machine-readable inventory at `521cc04`. It establishes internal signature consistency without authenticating the publisher. A verification key does not decrypt either image. No signing material is needed to repeat this comparison.

### Connect M1 and HE1

**December 13, 2026 · Mac, based on `424ca18`, recorded in `f5c5f42`.** We compared the [separately downloaded Connect M1 package](firmware.md#older-comparison-package) with both HE1 ZIPs. All three manifest roles agree with the signed image type and size. All three descriptors contain the payload SHA-256 in reverse byte order. Offsets below are decimal, zero-based within the uncompressed descriptor. The field numbers follow the [Nordic schema](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/dfu/dfu-cc.proto#L44-L59).

| Measurement | M1 application 0.11.1 | HE1 application 2.0.18 | HE1 bootloader 3.0.9 |
| --- | ---: | ---: | ---: |
| ZIP member dates | 2018-02-05 | 2020-04-29 | 2020-04-29 |
| Image bytes | 282,992 | 155,412 | 24,116 |
| Descriptor bytes | 137 | 173 | 173 |
| Signed initialization bytes | 60 | 96 | 96 |
| Digest offset | 35 | 36 | 36 |
| DFU hardware integer | 52 | 49 | 49 |
| SoftDevice requirement | 152 | 152 | 152 |
| Initialization fields present | 1–9 | 1–11 | 1–11 |
| Byte entropy (bits per byte) | 7.20683 | 7.99857 | 7.99232 |

We used ZIP directory dates and the frequency of each byte value in each complete image. The dates support the relative chronology. They do not establish release dates, and entropy alone cannot establish encryption.

**An independent third signature verifies.** We derived the public point from the HE1 pair alone and checked its fingerprint against the previously committed value. Using this point unchanged, both cryptography 50.0.2 and OpenSSL 4.0.3 verified the M1 signature over `app_gru.dat[9:69]` with P-256 and SHA-256. Each rejected one-bit changes at the first and last bytes of that message. The 64-byte signature begins at offset 73. This supports a shared signing key across the three artifacts. The vendor's identity and hardware compatibility remain separate questions.

**The M1 image has readable content.** Its first two little-endian words are `0x2000ff80` and `0x0003bc6d`, consistent with a Cortex-M stack pointer and Thumb reset vector. It has a model label, GRU diagnostics and a bootloader version format string. We have no measured bootloader version from this file. We did not execute it. The readable image lacks the two additional descriptor fields found in both HE1 packages. That difference is consistent with a packaging change, but it cannot identify a cipher, date the change or supply the corresponding HE1 plaintext.

**No second recognizable image.** In `d126f68` we recorded a check of every byte offset for a four-byte-aligned initial stack pointer in the first MiB of SRAM, three odd handler addresses below 1 MiB and zero vector entries 7–10 and 13. The M1 image matched only at offset zero. Two copies of the first 64 bytes separated by three bytes matched at offsets 0 and 67. No ZIP local header, ZIP end record, known descriptor header or literal `bootloader.bin` or `bootloader.hex` was found inside the M1 image. These checks could miss compressed, encrypted or differently linked components.

### Which history service is in the readable firmware?

**December 25, 2026, Windows 11 ARM64, CPython 3.12.10, based on `83c8492`.** For [#11](https://github.com/qayshp/hum-local/issues/11), we compared private copies of all three preserved Mac ZIPs with the inventories using the standard verifier above. All ZIPs, members, roles and embedded digests matched. The Windows working copies remain private outside the checkout. This confirms a second copy of these three packages as of this test. The Mac and Windows files share a source. The HE1 2.0.18 and bootloader 3.0.9 packages supply opaque `encrypted.bin` images. Neither supplied a readable HE1 file-command handler. No image was decrypted, run or installed.

The readable M1 0.11.1 application has a static registration table for the **legacy Brushing service 05**. It contains no entry for **Files service 06**, which answered the [physical HE1 transfers](android-ble.md#physical-he1-transfer-on-windows). The [legacy packet index](legacy-history.md#transfer) selects fragments of a single record. It supplies no evidence for a session index on HE1. In particular, never try the legacy `04` packet request on the Files channel. The Files protocol uses a one-byte `04` to request erasure.

To reproduce the table, use Python 3.11+ from the repository root. The [reader](../tools/inspect_m1_services.py) checks the exact ZIP and member hashes before interpreting offsets. [Invented tables and malformed pointers](../tests/test_m1_services.py) exercise the reader without vendor files.

```sh
python -B -S -m tools.inspect_m1_services "/path/to/m1/pmm-kltb003-0.11.1-gru_data_pmm_20.0.2.zip"
python -B -S -m unittest discover -s tests -p "test_m1_services.py"
```

| Service ID (hex) | Characteristic IDs in registration order (hex) |
| --- | --- |
| 01 | 01, 03, 04, 07 |
| 02 | 02 |
| 04 | 01, 02 |
| 05 | 01, 02, 03 |

**How we identified the table.** We inspected Thumb instructions in `app_gru.bin` with Capstone 6.0.0a11. Offsets below are relative to the start of that image. The inferred load address `0x1F000` puts the reset vector at offset `0x1CC6C` after clearing the Thumb bit. It also resolves literal references to the vendor service UUID template at `0x20E04`.

1. The startup copy loop uses the three little-endian words at `0x1CC88` to initialize RAM in `[0x200027E0, 0x200039B0)` from image offset `0x216B4`. Two characteristic pointer arrays use this mapping.
2. The registration loop loads the table bounds from `0x3260` and `0x3268`. It walks four service pointers in `[0x20CD8, 0x20CE8)`. Each descriptor begins with a service ID, a characteristic count and, at offset four, a pointer to the characteristic pointer array.
3. At `0x30DE` the loop inserts the service ID into the UUID template. At `0x3116–0x3126` it inserts the characteristic ID, service ID and `55` byte for the [characteristic UUID](bluetooth.md#gatt). The respective registration calls are at `0x30E2` and `0x3140`. Searching for literal complete characteristic UUIDs alone would miss this construction.

This is evidence about one M1 registration path. The table cannot establish runtime availability in every mode, rule out other code paths or reveal the HE1 cursor policy.

### Check against the archived clients

On December 13 we checked all [141 deliveries](firmware.md#what-shipped-in-the-apps) against their inventory SHA-256 values. The search covered 88,353 earlier Android entries, 128,086 hum Android entries and 66,095 iOS entries. The Android counts include top-level non-APK members and files inside APKs. For iOS we used `Payload/` excluding `SC_Info/`.

We found no exact match for the candidate public point (raw X‖Y, individually reversed coordinates, compressed point, upper- or lowercase X‖Y hex or the first 64 base64 characters of the public key's DER encoding). We also found neither image's first 64 bytes nor the literal member names `encrypted.bin` or `encrypted.dat`. We checked uncompressed archive members without unwrapping arbitrary embedded formats or decrypting store executables. This limited cross-check cannot exclude keys in other representations or identify the decryption location.

## Can the package decrypt itself?

**December 13, 2026 · HE1 tests based on `1742eb5`, recorded in `521cc04`.** Neither HE1 application nor bootloader yielded authenticated plaintext. The two ZIPs, their manifests and the signed descriptors remain usable without decryption. The following tests used separate copies on the Mac. Both copies and both originals still matched their original hashes afterward.

FreeBuff recorded 9,713 distinct complete 16-byte blocks for the application and 1,507 for the bootloader, with four bytes left over in each. Each image uses all 256 byte values. The payload CRC32 values were `03f3ae51` and `0a87052f`. These are observations about the distributed bytes. They do not identify the encryption scheme or exclude a container with its own framing.

### Check for a published format

We compared the [Nordic reference repository](https://github.com/NordicSemiconductor/pc-nrfutil) with a sample of its public forks. The GitHub API listed 271 forks at review time. To prioritize modified copies we checked the 99 whose last push was later than their creation. On each default branch we looked for the same `nordicsemi/dfu/dfu-cc.proto` file. Three paths returned 404. Of the 96 readable schemas, 68 used stock boot validation at 10, 24 had no fields numbered 10–12 in `InitCommand`, two used integer extensions at 10, and two added a nonce at 11. See the [first nonce variant](https://github.com/hypoxic/pc-nrfutil/blob/bf70b566fa4ef145145bf835929f28ca41f3c347/nordicsemi/dfu/dfu-cc.proto) and [second nonce variant](https://github.com/homersoft/pc-nrfutil/blob/5f4c08d9ede77caeb8f1bc57a359580916971ca8/nordicsemi/dfu/dfu-cc.proto).

None of those definitions explains both nested fields 10 and 11. Searches for Colgate, Kolibree and Baracoda package documentation and encrypted Nordic DFU examples did not produce a matching public reader. This sample misses other branches, renamed files, unlisted forks and private formats. We inspected text only and ran no code from the forks.

### Test a self-contained CCM layout

The earlier ECB and CTR work treated the 16-byte value as a possible embedded key. We tested whether that same assumption could instead describe a complete [AES-CCM](https://cryptography.io/en/latest/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESCCM) container. We used each package's own 7-byte field as supplied, with no associated data, and treated the binary's tail as an authentication tag. We tested all seven CCM tag sizes from 4 through 16 bytes in even increments. We did not try account material or search for keys.

| Check | Firmware | Bootloader |
| --- | ---: | ---: |
| Independently generated synthetic messages of matching lengths authenticated | 7/7 | 7/7 |
| Synthetic messages with a one-bit tag change rejected | 7/7 | 7/7 |
| Actual package passed authentication under this layout | 0/7 | 0/7 |

These are tests of one proposed **layout**, not fourteen independent key attempts. The negative result rules out this exact set of assumptions for these files. It does not rule out CCM with a separate key and a detached tag, hidden associated data, a different encoding, or another algorithm. In particular, the 16-byte value could itself be a tag. No unauthenticated output was retained or classified as code.

### Evidence that would move this forward

1. A matching packaging specification, especially the meaning of fields 10 and 11, or a vendor-supported offline reader. The Nordic references alone leave those roles unresolved.
2. An authorized plaintext reference for either exact version or vendor-provided decryption material together with the algorithm, nonce, authentication tag and associated-data rules. Check integrity before interpreting any output. Keep all private inputs and outputs outside the repository.
3. An independently trusted **public** verification key for comparison with the fingerprint above. This would address attribution only. A private signing key is unnecessary.

A repeat download yielding the same ZIP digest would provide no new decryption inputs. A cache file with different bytes and matching update metadata would be worth preserving separately. Leave working handles and signed-in installations alone.
