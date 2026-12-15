# What is inside the recovered HE1 firmware packages

**December 13, 2026 · Read-only static analysis of two private ZIPs and Android 2.17.0 (6825) and 2.27.0 (7002).** No brush was connected and nothing was flashed.

Both ZIPs open. Their entries extract. The 173-byte `encrypted.dat` decodes to a signed descriptor with the version, image size, digest and a 64-byte signature. The `encrypted.bin` image does not decode. It has maximum entropy, no known compression header and no repeating XOR key. The package and the app contain no key that opens it. The traced 2.17.0 and 2.27.0 code does not decrypt either entry; it passes the file to an update engine, and the brush bootloader must do the rest. The same code selects the Nordic DFU engine for HE1.

## Answer at a glance

| Question | Answer | Confidence |
| --- | --- | --- |
| Do the ZIPs open? | Yes. Each is a standard ZIP with three stored entries. | Observed |
| Does the app look for the names `encrypted.bin` and `encrypted.dat`? | No. The manifest maps `bin_file` and `dat_file`; the Nordic DFU reader follows the manifest. | Observed in code |
| Does `encrypted.dat` decode? | Yes. It is a 173-byte protobuf-like descriptor: packed version, image type, image size, 32-byte digest and 64-byte signature. | Observed |
| Is `encrypted.bin` a readable image? | No. Entropy is 7.9986 bits per byte (firmware) and 7.9923 (bootloader); every 16-byte block is unique. | Observed |
| Does the app decrypt it? | No cipher call appears in the download or update path traced in 2.17.0 or 2.27.0. | Observed in code |
| Which engine does HE1 use? | Nordic DFU. The model switch sends HE1 to the KLTB003 implementation, which passes a firmware update to `DfuServiceInitiator.setZip`. | Observed in 2.17.0 and 2.27.0 code |
| Can the firmware or bootloader be unpacked? | The container and descriptor yes. The image no, with the material at hand. | Observed, with the limits below |

## Provenance

The `gruware` catalog supplied both files on December 13, 2026 at about 14:17 PST. The presigned links expired and are not recorded. The files stay in the ignored `private/firmware/` folder and are not in Git. This pass read that private copy only. It made no network request.

| Component | Version | File | Bytes | SHA-256 |
| --- | --- | --- | --- | --- |
| Firmware | 2.0.18 | `pmm-ce2-2.0.18.zip` | 156,056 | `9afdd78f55f01a2b3f6552114ffab4ed4ec4f9dd245259fdc5f5358e11b39350` |
| Bootloader | 3.0.9 | `pmm-bootloader-ce2-3.0.9.zip` | 24,759 | `bff755afbf623109cad449423881bd399318d7a7c42328b81df8e18c036f47b3` |

The app code came from the 2.17.0 (6825) base APK that the earlier pass extracted. Its DEX files are in a temporary working folder, not in Git. They are identified here by hash:

| DEX | Bytes | SHA-256 |
| --- | --- | --- |
| `classes.dex` | 10,025,708 | `ee1243fa48da3e78523e2c28a31699c0be49384e036a3eb744559d45ca0a2b88` |
| `classes2.dex` | 8,953,216 | `c894f2ea5b707b474fa830021ca09dc9ab44884264c1bdd6a5cea638610dc342` |
| `classes3.dex` | 9,998,708 | `c7358b50d17a29614970e420674298641ee0be2a407348873ab2106ffafeb572` |
| `classes4.dex` | 9,683,020 | `a630ff56f4fd03985c8689602044dbb8e85de1a3e22f5bf33f36c46604ad3592` |

Environment: macOS, Python 3.14.8, androguard 4.1.4 in a temporary virtual environment. Tools: Python `zipfile`, `hashlib`, `zlib`, `bz2`, `lzma`, `pycryptodome`, and a protobuf wire decoder written for this pass. The bundled Nordic DFU library reports version 2.1.0 in 2.17.0 and version 2.4.1 in 2.27.0.

The follow-up check read the 2.27.0 base from the archived `2.27.0.xapk`. Its base APK is SHA-256 `f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a`; its `classes3.dex` is 7,117,380 bytes, SHA-256 `64bf61d095198e41cb69482d33746d3d9ba7421ccc63d3e156e7979ff27c7f6a`. Its `classes4.dex` is 6,799,048 bytes, SHA-256 `3aeccd01328fc3f876aeeeda4b4b55c78b3c3df8482936e99fd1942e6421e9a7`.

## The container

Both ZIPs use the Nordic DFU package layout. Every entry is **stored**, so the bytes in the ZIP are the exact bytes of each file. There is no compression and no ZIP-level encryption.

| Package | Entry | Method | Bytes | CRC32 | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| Firmware | `encrypted.bin` | stored | 155,412 | `03f3ae51` | `e48d89419600148035f151fdb1c145be6105a1ccf1f6da5c253a93055d48ad45` |
| Firmware | `encrypted.dat` | stored | 173 | `a2ddc1d8` | `361915df040e95d85ad3bf83f026632736781d2984ad96440e33d68855a14dcc` |
| Firmware | `manifest.json` | stored | 143 | `7bebc13f` | `3be629de5ae4ac8bde4f43a29e2c51e91eecd3bfb3ca1b7b3f31430c98d9103e` |
| Bootloader | `encrypted.bin` | stored | 24,116 | `0a87052f` | `21c5f3484a3c7ffdf4988c56f498dddf1203ccfb105ad33f069282f85ee6633d` |
| Bootloader | `encrypted.dat` | stored | 173 | `68c5574d` | `71ebae139efc9d615b0e4234114df69a1ed0cca013b3afcb193f93c5fdd73721` |
| Bootloader | `manifest.json` | stored | 142 | `84eb1b2a` | `cd666a8f6bc71228d61e428cfce97d26fece2e78538a1921764ac25792623288` |

The manifests name only the two files:

```json
{"manifest": {"application": {"bin_file": "encrypted.bin", "dat_file": "encrypted.dat"}}}
```

```json
{"manifest": {"bootloader": {"bin_file": "encrypted.bin", "dat_file": "encrypted.dat"}}}
```

All entries carry the same ZIP timestamp, 2020-04-29 10:19. The catalog supplied them in 2026. I cannot tell whether the timestamp is the build time, the packaging time or a fixed value.

## The descriptor

`encrypted.dat` is a protobuf-wire message. I do not have its schema in the package, so the table gives wire positions and values. The field 6 and 7 names follow Nordic's published schema; the other labels are descriptive.

| Level | Field | Firmware value | Bootloader value |
| --- | --- | --- | --- |
| Outer | 2 (bytes, 170) | signed block | signed block |
| Signed block | 1 (bytes, 100) | command | command |
| Signed block | 2 (varint) | 0 | 0 |
| Signed block | 3 (bytes, 64) | signature | signature |
| Command | 1 (varint) | 1 | 1 |
| Command | 2 (bytes, 96) | image information | image information |
| Image information | 1 (varint) | `0x02000012` | `0x03000009` |
| Image information | 2 (varint) | 49 | 49 |
| Image information | 3 (bytes, 2) | `98 01` | `98 01` |
| Image information | 4 (varint) | 0 | 2 |
| Image information | 5 (varint) | 0 | 0 |
| Image information | 6 (`bl_size`, bootloader slot) | 0 | 24,116 |
| Image information | 7 (`app_size`, application slot) | 155,412 | 0 |
| Image information | 8 (message) | digest | digest |
| Digest | 1 (varint) | 3 | 3 |
| Digest | 2 (bytes, 32) | `45ad485d05933a255cdaf6f1cca10561be45c1b1fd51f1358014009641898de4` | `3d63e65ef88292063fd35a10fbcc0312dfdd98f4568c98f4fd7f3c4a48f3c521` |
| Image information | 9 (varint) | 0 | 0 |
| Image information | 10 (message) | 7-byte and 16-byte values | 7-byte and 16-byte values |
| Image information | 11 (bytes, 4) | `08 01 12 00` | `08 01 12 00` |

The packed version values match the catalog: `0x02000012` for 2.0.18 and `0x03000009` for 3.0.9. Field 4 separates the application (0) from the bootloader (2). Fields 6 and 7 are Nordic's `bl_size` and `app_size` slots. These two packages are single-component, so each fills the slot for its own image and leaves the other at zero. The signature is a raw 64-byte value, not DER. The 7-byte and 16-byte values in field 10 are not recorded here.

The 32-byte digest sits at bytes 36–67 of the 173-byte descriptor, directly after the six-byte header `42 24 08 03 12 20` at offset 30.

**The 32-byte digest is the SHA-256 of the shipped `.bin`, stored in reverse byte order.** I checked both packages on December 15, 2026: bytes 36–67 of `encrypted.dat` equal `SHA-256(encrypted.bin)[::-1]`. A direct-order compare fails, which caused the earlier mismatch. Reverse the digest bytes once and leave the payload untouched. This establishes internal consistency, not decryption or publisher identity.

I could not verify the signature. That needs the vendor public key, which is not in the package. The signature shows the descriptor was signed, not that this copy is authentic.

## The image

| Property | Firmware | Bootloader |
| --- | --- | --- |
| Bytes | 155,412 | 24,116 |
| Bytes mod 16 | 4 | 4 |
| Entropy (bits per byte) | 7.9986 | 7.9923 |
| Distinct byte values | 256 | 256 |
| Unique 16-byte blocks | 9,713 of 9,713 | 1,507 of 1,507 |
| Printable runs of 6 or more | 247, 11 characters or shorter | 41, 8 characters or shorter |
| CRC32 | `03f3ae51` | `0a87052f` |

A raw firmware image has code, a vector table, padding and strings. It does not look like this. The entropy is at the maximum for a byte stream, and no 16-byte block repeats.

Attempts to open it:

| Attempt | Firmware | Bootloader |
| --- | --- | --- |
| zlib, gzip, raw DEFLATE | Fail | Fail |
| bzip2 | Fail | Fail |
| LZMA | Fail | Fail |
| Repeating XOR, period 1 to 64 | No period. Best match rate 0.42%, near the 1/256 chance rate. | No period. Best match rate 0.51%. |
| AES-128-ECB with the descriptor's 16-byte field as key | First block is not a Cortex-M vector table | Same |
| AES-128-CTR with three candidate counters | First block is not a Cortex-M vector table | Same |
| Digest compare | Direct order fails; reversed order matches `encrypted.bin` SHA-256 | Same |

The length is 4 bytes past a 16-byte boundary. Plain AES-CBC with PKCS#7 padding would end on a 16-byte boundary, so that is not the scheme as shipped. A stream cipher or a custom container fits the length and entropy better. I did not identify the exact cipher or key.

## How the app handles the two files

### Download

In 2.17.0, `ud0.a.c()` builds `getCacheDir()/kolibree_cached_files`. `ud0.a.g(URL, name)` reuses a file when it exists, is a file and has a nonzero length. Otherwise it makes an OkHttp GET and writes the body. The app does not unzip the file and does not hash it at download time. The file name comes from the last path segment of the URL.

`r60.c` is `AvailableUpdate(version, updateFilePath, type, crc32, mandatory)`. The types are `TYPE_DSP`, `TYPE_BOOTLOADER`, `TYPE_FIRMWARE` and `TYPE_GRU`. For a firmware update, `am0.f.e()` reads the whole file into memory. `am0.b.b()` then compares a CRC32 of those bytes with the value from the server. That CRC covers the whole ZIP, not an entry.

### Two update engines

**Custom chunked writer.** In this engine, `zl0.q1` prepares and verifies the image. The legacy writer `zl0.z1` sends a file in 16-byte chunks, pads the last chunk with zeros, and writes each chunk with an object header. The header carries the type, chunk count, CRC32, version and model. `zl0.z1` never opens the ZIP and never calls a cipher.

This engine accepts only models `ARA` and `CONNECT_E1`. `am0.f.b()` throws `File is intended for an unknown toothbrush` for any other model. HE1 is `HUM_ELECTRIC`, so this engine rejects HE1.

**Nordic DFU.** `bm0.n` takes an `AvailableUpdate`, builds `File(updateFilePath).getAbsolutePath()` and calls `DfuServiceInitiator.setZip(path)`. It then starts `KLTB003ToothbrushUpdaterService`. The 2.17.0 bundle is Nordic DFU 2.1.0; the 2.27.0 bundle is 2.4.1.

`no.nordicsemi.android.dfu.internal.ArchiveInputStream` extends `ZipInputStream`. It finds `manifest.json`, parses it with Gson, reads `application` or `bootloader` and resolves `bin_file` and `dat_file`. It also has fallback names (`application.bin`, `application.dat`, `bootloader.bin`). It then streams the init packet and the image to the bootloader. It has no decryption step.

**Which engine does HE1 use?** Both builds select the Nordic engine in code.

In 2.17.0, `em0.k.b` is the toothbrush implementation factory. It switches on the model enum `r60.i`; its map `em0.k$a` gives `HUM_ELECTRIC` case 7. The switch sends case 7 to `em0.k.d`. That method builds `DaggerToothbrushKLTB003Component` and returns `em0.n` (`ToothbrushKLTB003Impl`). The constructor stores the updater from that component. `bm0.r.a` returns `bm0.n` for HE1; only PLAQLESS gets the `om0.w` wrapper. `em0.n.w(update)` calls `bm0.a.w(update)`, which is `bm0.n.w` for HE1. `bm0.n.w` calls `bm0.n.F`; that stream runs `bm0.k.a`, which calls `bm0.n.e`, which calls `bm0.n.G`. `bm0.n.G` builds `File(updateFilePath).getAbsolutePath()`, passes it to `bm0.n.o`, and `bm0.n.o` calls `DfuServiceInitiator.setZip`. `bm0.n.G` then starts `KLTB003ToothbrushUpdaterService`.

In 2.27.0 the names differ but the chain is the same. `if0.i` lists HE1 as `HUM_ELECTRIC` at ordinal 7. `iu0.k.b` uses the same switch; case 7 calls `iu0.k.d`. That method builds the KLTB003 component (`iu0.b`) and returns `iu0.n`. `fu0.r.a` returns `fu0.n` for HE1; only ARA gets the `su0.w` wrapper. `iu0.n.a(update)` calls `fu0.a.a(update)`, which is `fu0.n.a` for HE1. `fu0.n.a` calls `fu0.n.F`; that stream runs `fu0.j.a`, which calls `fu0.n.f`, which calls `fu0.n.G`. `fu0.n.G` builds the absolute file path, calls `fu0.n.p`, and `fu0.n.p` calls `DfuServiceInitiator.setZip`. `fu0.n.G` then starts `KLTB003ToothbrushUpdaterService`.

This is static evidence from both builds. No HE1 update was started, so the runtime path and the brush response remain unobserved. The 2.17.0 custom chunked writer accepts only ARA and CONNECT_E1, so it does not handle HE1. The exact switch payloads, DEX offsets and checks are in [the engine trace notes](firmware-engine-trace-notes.md).

### What the names mean

Neither engine looks for the strings `encrypted.bin` or `encrypted.dat`. The Nordic reader follows `manifest.json`. The custom writer forwards the whole file. The names are package content, not instructions to the app. A rename would not change how the app handles the file.

### Decryption

I searched the traced methods for `javax.crypto.Cipher`, `decrypt`, `encrypt` and AES calls. `bm0.n`, `am0.a` to `am0.f`, `zl0.q1`, `zl0.z1`, `zl0.y` and `zl0.k` contain none. The app moves bytes. Any decryption must happen in the brush bootloader, or the image uses a codec the bootloader understands.

## What would unpack it

- A vendor plaintext image, or the key and scheme that produced `encrypted.bin`.
- A signature check with the vendor public key. This would confirm the descriptor, not decrypt the image.
- A readable `kolibree_cached_files/` copy. The preserved stock AVD still blocks ADB access to the private cache.
- A live bootloader read or decrypt path. That is a hardware experiment and needs explicit authorization. Do not do it on a working brush.

## Chronology

The clock times are approximate. They come from file times and tool output, not a recorded timeline.

| Time (PST, approximate) | Action | Result |
| --- | --- | --- |
| 14:17 | Catalog download completed in the earlier pass | Two ZIPs in `private/firmware/` |
| 15:32 | Opened both ZIPs; read manifests and entry tables | Three stored entries per ZIP |
| 15:34 | Loaded the 2.17.0 DEX files and searched for ZIP, DFU, OTA and cache strings | Nordic DFU 2.1.0 and the KLTB002/KLTB003 updaters found |
| 15:38 | Traced the download and update classes | Raw download, CRC check, two engines |
| 15:42 | Decoded `encrypted.dat` as protobuf wire data | Version, type, size, digest, signature |
| 15:46 | Measured entropy, block uniqueness and hashes | No readable image |
| 15:50 | Tried zlib, gzip, DEFLATE, bzip2, LZMA and repeating XOR | All failed |
| 15:54 | Tried the descriptor's 16-byte field as an AES key | No vector table |
| 15:56 | Traced the Nordic `ArchiveInputStream` manifest reader | `bin_file` and `dat_file` are read from the manifest |
| 16:00 | Wrote this record and the evidence file | Complete |
| 21:35 | Re-read the 2.17.0 model factory and update dispatch | HE1 case 7 builds the KLTB003 component |
| 21:40 | Extracted the 2.27.0 base DEX and checked the same chain | Same model switch and Nordic start path |
| 21:48 | Updated this record and the evidence file | Observed in code in both builds |
| 22:05 | Added the engine trace notes and links | Exact switch payloads, DEX offsets and checks preserved |

No step wrote to the ZIPs. The extraction went to `/tmp`.

## Limits

- Static analysis only. I did not connect a brush, start an update or flash anything.
- The app trace covers 2.17.0 (6825) and 2.27.0 (7002).
- The HE1 engine selection is observed in code in both builds. I did not start an HE1 update, so runtime behavior and the brush response are not observed.
- I did not identify the cipher, the key or the compression scheme. "Encrypted" is the package's name and is consistent with the entropy; it is not a proven algorithm.
- The descriptor schema is not published in the package. The field numbers and values are wire facts; the names in the table are descriptive.
- I could not verify the 64-byte signature without the vendor public key.
- The descriptor digest matches the shipped `.bin` in reverse byte order. It does not identify the plaintext image or the publisher.
- The 2020 ZIP timestamp is not evidence of the build date.
- A vendor confirmation of the package, version and hardware would close the provenance gap.

## Next useful checks

1. Ask Baracoda or Colgate for the package format, the signing key and a plaintext reference image.
2. Compare a readable `kolibree_cached_files/` copy with these ZIPs. The cache still blocks ADB access.
3. If a vendor public key becomes available, verify the 64-byte signature and the signed range.
4. Keep the originals private. Do not flash, and do not test a bootloader path on a working brush.
