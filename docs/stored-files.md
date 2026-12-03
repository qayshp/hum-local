# Offline brushing files

The Android 2.27.0 application receives an entire brushing file, checks its CRC, then passes the header and payload to its native Kolibree processing library. This provides a way to recover timestamps and timing locally. Classic and Glimmer files also preserve a time series of motion features. This decoder operates on a completed file that someone has already captured. A live BLE packet and the legacy 13-byte record header need their own transport parsers.

## Run the decoder

```sh
python -m hum_local.stored_file brushing.bin
python -m hum_local.stored_file brushing.bin --samples
python -m hum_local.stored_file native-file-without-trailer.bin --without-crc
```

The default input contains the six-byte file header, its payload, and the four-byte little-endian transport CRC32. Supply `--without-crc` only when an upstream tool has already removed the trailer. The parser checks the declared length in either mode. Use one file per invocation.

## File layout

All multibyte integers below are little-endian. Offsets begin at the first file header byte after BLE framing has been removed.

| Offset | Size | Meaning |
| --- | --- | --- |
| 0 | 1 | Native file family. 1 = Classic, 2 = Plaqless, 3 = Glimmer, 4 = Adopt. |
| 1 | 1 | File family version. The decoder supports Classic 2, Glimmer 1 and Adopt 1. Plaqless has a different header and sample layout. |
| 2 | 4 | Payload length. Android's transfer reader accepts at most 10,240 payload bytes. |
| 6 | 4 | Unsigned seconds used as the brushing timestamp. The app displays an instant in local time. The CLI also renders UTC for comparison with a known session. |
| 10 | 1 | Status. These three native parsers take an early return for a nonzero value. This tool retains the value and omits time estimates for such a record. |
| 11 | 2 | Number of sample periods. |
| 13 | 2 | Period in milliseconds. All three supported native parsers require 500. |
| 15 onward | variable | Family-specific body. The optional capture trailer follows the declared payload. |

The family byte and the file-transfer request's brushing-file selector are separate fields. Read the family and version from the archived bytes. Device model names and BLE service availability alone cannot identify a payload format.

**Classic and Glimmer.** Samples are grouped in blocks of up to eight, including a final partial block. Classic starts each block with one activity mask. Glimmer adds a second mask. Bit zero corresponds to the first record in that block. Each record has three signed angle codes followed by five unsigned feature codes. The native decoder doubles angle codes in the range −90 through 90 and multiplies each remaining code by five. The first mask has a set bit for an active sample. The second Glimmer flag is retained without assigning it a physical meaning. The five feature channels and three angles are reported in wire order. The axis names and the five channels' physical units still need confirmation.

**Timing.** `sample_span_ms` counts every 500 ms interval. `active_time_ms` counts intervals selected by the first mask. Adopt instead stores a single 16-bit excluded-interval count when the sample count is positive. Its native duration is (sample count − excluded count) × 500 ms. An empty Adopt record has no extension. Original app scores, displayed time rounding and mouth-zone estimates still require verification against an app session.

**Coverage.** For Classic and Glimmer, those eight bytes are features consumed by a separate processing stage. The native builder can compute recurrent-model clusters and produces a processed 16-zone brushing record. Treating one of the feature bytes as a zone number would yield spurious coverage. Retaining the original file and samples allows later classifier work. Adopt's supported summary contains time alone.

## Evidence and verification

The source artifact is the arm64 split and base DEX of Android package `com.colgate.hum`, version 2.27.0. The following anchors can be checked with Android SDK `dexdump -d` and AArch64 ELF symbol/disassembly tools. ELF locations are virtual addresses in this particular build.

| Component | Evidence |
| --- | --- |
| File assembly | `classes3.dex`, `yt0/o0$a`, `yt0/j0`, `yt0/r0$c`, `yt0/r0$d$a`. They parse length, concatenate header and payload, cap the transfer and compare the received CRC. `zt0/d$b` describes the separate legacy record header. |
| Dispatch | `parseStoredBrushingFromBuffer` at `0x46963c`. Its four-way jump table at `0x52963a` routes families 1 through 4. `GenericHeader::fromBufferView` at `0x469ab0` and `BrushingHeader::fromBufferView` at `0x46a44c` define the field widths. |
| Format and timing | `parseClassicStoredBrushingFromBuffer` at `0x46b9f4`, Glimmer at `0x46cdb0`, Adopt at `0x469b98`. Adopt's positive-count branch subtracts the final two-byte count before multiplying by the period. |
| Feature interpretation | `extractFeaturesFromBlock` at `0x46c6d8` and `0x46d988`, and `decodeAngle` at `0x46ca90`. Cleared first-mask bits map to the pause status removed by `BrushingBuilder::build` at `0x2400a0` and its partition helper at `0x241338`. |
| Result construction | `StoredBrushingProcessorImpl::processBrushing` at `0x22f880`, `BrushingBuilder::buildFromStoredBrushing` at `0x23fef8`, and `yt0/t$b$a` consume timestamps in seconds and output duration in milliseconds. |

SHA-256 values for replication:

```text
libkml_jni.so    869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2
classes3.dex     64bf61d095198e41cb69482d33746d3d9ba7421ccc63d3e156e7979ff27c7f6a
```

Tests build synthetic files covering block boundaries, activity masks, timing-only summaries, angle bounds, an early-return status, corruption and truncation. No brush capture was available during this analysis. For a physical check, save one original file from a known handle, compare the timestamp and active time with the manufacturer's app, and explicitly record firmware and file family before attributing the format to that handle.
