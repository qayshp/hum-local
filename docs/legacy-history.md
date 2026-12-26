# Legacy Brushing service and queue-head retrieval

The Android 2.27.0 SDK selects the legacy parser when it cannot discover the Files command characteristic. Service discovery is the runtime test. The retail model name alone does not identify the history format. Verify the profile of each family handle.

The [readable Connect M1 0.11.1 service table](firmware-inspection.md#which-history-service-is-in-the-readable-firmware) contains service 05 with the three characteristic IDs below. On the HE1, [the Files protocol](android-ble.md#checking-whether-selection-can-reach-a-second-record) uses different commands. A fragment number here cannot be used to select a later HE1 session.

## Transfer

A compatible handle exposes the Brushing service `05000000-a1d0-4989-b640-cfb64e5c34e0`. The three characteristics below share the suffix `-55d0-4989-b640-cfb64e5c34e0`. For a preconfigured brush, the SDK reads the pending count and obtains the current queue head through these operations.

| Characteristic prefix | Operation |
| --- | --- |
| `01000005` | Read the pending record count as an unsigned 16-bit little-endian value. |
| `02000005` | Subscribe to record responses. |
| `03000005` | Write hex `03` to request the current header. Write hex `04` followed by a little-endian 16-bit packet index, starting at zero, to fetch each fragment. |

The inspected Android 2.27.0 code includes a **separate delete after retrieval**. Its behavior on a real handle remains untested here. Code anchors in `classes3.dex` are `ut0.a.a` and `wt0.x.E0` for selecting the history format, `zt0.d.l/m/t` and `wt0.x.W0/X0/i1` for retrieval, then `zt0.d$d.a → zt0.d.k → wt0.x.V0` for deletion. The error message in the latter method explicitly identifies deletion. The project helper only requests the header and indexed fragments. It rereads the header and queue count before returning and raises an error if either changed. The profile provides no verified way here to address the second queued record while retaining the first. A competing client could change the queue during a read. Test with disposable recordings on a handle you control. [Previously used brushes](brush-setup.md#previously-used-by-someone-else)

## Decoder

All multibyte integers are unsigned and little-endian. The app enforces exact packet lengths and types in `zt0.d.f/g`. `zt0.d.p/q` parses the fields, `qt0.b` implements the byte reader, and `zt0.d$b/$c` labels the data.

| Header byte offset | Bytes | Meaning |
| --- | --- | --- |
| 0 | 1 | Type `01` |
| 1 | 4 | CRC field. Preserved as an integer. The checksum algorithm and its input range are unverified. |
| 5 | 4 | Timestamp in Unix seconds. The decoder also reports UTC for comparison with the phone. The handle's clock can differ from wall time. |
| 9 | 2 | Sample count |
| 11 | 2 | Sampling period in milliseconds |

| Fragment byte offset | Bytes | Meaning |
| --- | --- | --- |
| 0 | 1 | Type `02` |
| 1 | 2 | Zero-based packet index |
| 3 | 1 | Motor bit mask, least-significant bit for slot zero |
| 4 | 16 | Eight 16-bit zone words, one per slot |

There are `ceil(sample_count / 8)` fragments. The SDK derives record duration by multiplying sample count by period. For a nonzero word, the SDK maps its four nibbles, high to low, to four mouth-zone identifiers and uses the first when constructing this record's sample. It skips all-zero words. The local decoder keeps the raw word, motor flag, and elapsed offset for each declared sample including an all-zero word. Such a sample has no assigned zone. It discards padding beyond the declared sample count and validates the packet indices. Relevant code anchors are `zt0.d.h/i/j/o/r`, `qt0.a.c`, and the explicit 16-entry table in `yu0.h`.

The summary groups the elapsed milliseconds of motor-on samples by primary zone. This reflects the handle's reported classifications. Colgate's UI percentage may use additional scoring or thresholds. Abbreviations are lower/upper (Lo/Up), molars/incisors (Mol/Inc), left/right (Le/Ri) and occlusal/outer/inner surface (Occ/Ext/Int).

`decode_legacy_record(header, packets).to_dict()` works entirely offline with characteristic values. The async helper `(await peek_legacy(client)).to_dict()` accepts a connected Bleak client and adds the counts before and after the read. The code has been exercised with synthetic asymmetric little-endian fields, duplicate and corrupt fragments, padding, an unrelated index, a changed head/count and a timeout. Physical validation requires a compatible legacy handle with a pending session.
