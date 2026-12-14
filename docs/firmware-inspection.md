# Reading the recovered HE1 update packages

**December 13, 2026 · Mac, starting at `e708732`.** Both private ZIPs open. We can read their descriptors and check the integrity of the distributed images. We have not recovered plaintext firmware or bootloader code. No brush, live account, emulator or update service is needed for these checks.

Start with the [package provenance](firmware.md#verified-update-packages) and [file inventory](../evidence/firmware-packages.json). Keep the two original ZIPs and all derived bytes private. Use local copies and check their SHA-256 before and after analysis.

## What the other investigation covered

The [Freebuff analysis at `03c883e`](https://github.com/qayshp/hum-local/blob/03c883ec545fb73f879180ae4b92e78f3ee918dd/docs/firmware-package-analysis.md#the-image) reports these results. We used them to avoid repeating low-information tests.

| Prior work | Limit |
| --- | --- |
| Both ZIPs stored their members without ZIP compression. The two payloads have high byte entropy. Standard zlib, gzip, raw DEFLATE, bzip2 and LZMA decoders failed. | A decoder failure or high entropy cannot identify a cipher. |
| Repeating XOR periods 1–64 showed little correlation. Treating a 16-byte descriptor field as an AES key in ECB and three CTR variants did not yield a recognizable initial vector table. | The field's purpose was unknown. A plausible first block alone would be weak evidence of successful decryption. |
| The 2.17.0 Android analysis traced download and update methods. The custom writer rejects HE1. The Nordic path passes a ZIP and follows its manifest. No decrypt step was found in the methods examined. | HE1 selecting that path is inferred. The evidence neither locates decryption on the device nor rules out other code paths. |
| Direct-order digest comparisons failed. | Both [reversed digest comparisons](firmware.md#descriptor-digest-byte-order) succeeded. The earlier suggestion that the descriptor hashes some other content is superseded. |

## Where the descriptors differ from stock Nordic DFU

We checked the original serialized fields in both 173-byte `encrypted.dat` files. The [Nordic v6.1.7 schema](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/dfu/dfu-cc.proto#L18-L89) accounts for the signed wrapper, image types, size slots and SHA-256 designation. Nordic's [hash implementation](https://github.com/NordicSemiconductor/pc-nrfutil/blob/v6.1.7/nordicsemi/dfu/package.py#L550-L566) reverses the bytes. The packages do not identify their build tool or its version.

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

The shared point comes from these two packages. It establishes internal signature consistency without authenticating the publisher. A verification key does not decrypt either image. No signing material is needed to repeat this comparison.

### Check against the archived clients

On December 13 we checked all [141 deliveries](firmware.md#what-shipped-in-the-apps) against their inventory SHA-256 values. The search covered 88,353 earlier Android entries, 128,086 hum Android entries and 66,095 iOS entries. The Android counts include top-level non-APK members and files inside APKs. For iOS we used `Payload/` excluding `SC_Info/`.

We found no exact match for the candidate public point (raw X‖Y, individually reversed coordinates, compressed point, upper- or lowercase X‖Y hex or the first 64 base64 characters of the public key's DER encoding). We also found neither image's first 64 bytes nor the literal member names `encrypted.bin` or `encrypted.dat`. We checked uncompressed archive members without unwrapping arbitrary embedded formats or decrypting store executables. This limited cross-check cannot exclude keys in other representations or identify the decryption location.
