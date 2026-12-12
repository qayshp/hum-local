# Reproduce the native coverage comparison

Use this check to compare the archived Android 2.27.0 implementation with the 28 fixed coverage cases in this repository. You need Python 3.11 or newer, Unicorn 2.1.4, pyelftools 0.33, and the original `libkml_jni.so` from the app's `arm64-v8a` split. An Android device and a Colgate account are unnecessary. The helper loads the native serializer and checkup calculator in a local CPU emulator.

From the repository root, run the following commands in a Python virtual environment.

```sh
python -m pip install unicorn==2.1.4 pyelftools==0.33
python tools/verify_native_coverage.py /path/to/libkml_jni.so
```

The library's SHA-256 must equal `869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2`. The verifier checks this before emulation. [Android release inventory](android-releases.md)

The helper constructs an empty native 16-zone brushing, supplies synthetic passes to the original JSON reader, calls the original serializer, and computes the default checkup. It compares all 16 zone percentages and the whole-mouth result in each case, including the 16 runs where only one zone was brushed. It also checks the supplied session time and duration, two known JSON reader/writer conversions, and the exact bytes of the native two-pass fixture. The cases include no recordings from people or brushes. [Case expectations](../evidence/native-coverage-default.json) · [Native two-pass fixture](../tests/fixtures/native-processed-v1.json) · [What the measured values mean](native-coverage.md)

On Ubuntu 24.04 arm64 under WSL, Python 3.12.3 verified 28 cases and the fixture in 6.2 seconds. A disagreement or library mismatch produces a nonzero exit code and identifies the failed comparison. The Python coverage importer and live BLE transport have separate tests.

## Reproduce the stored Classic model inputs

Run the second verifier against the same original library and Python environment.

```sh
python tools/verify_native_clusters.py /path/to/libkml_jni.so
```

Five synthetic Classic recordings pass through the original file parser at `0x46963c` and `computeRNNClusters` at `0x265794`. The verifier checks the parsed activity flags, the output cluster ranges, and yaw values in the model input windows. It compares all 26 floats per model input row for the baseline and trailing-pause control. It uses a fixed test window of 12 rows. The ordinary builder obtains its window size from the loaded model before calling the same routine. The replay runs the parsing, yaw adjustment and clustering code. It ends at the inputs to the model.

Each fixture retains 32 active intervals and 16 seconds of active time. The yaw values below are exact for the synthetic inputs.

| Change from the baseline | Native result |
| --- | --- |
| Leave all yaw values constant | Active yaw centers at 0° and the first model window has yaw 0° in all 12 rows. |
| Change only the 48 internal paused samples | The normalized yaw of the retained active samples becomes −110°. The first model window contains three padding rows followed by nine rows at −110°. |
| Change one active sample | The changed sample appears as +110° yaw in the second model window. |
| Prepend five paused samples | The first retained active yaw becomes +98° and appears in the first model window after its padding. |
| Append six paused samples | The normalized samples and complete model windows match the baseline. |

In the original routine, the yaw computation precedes the stable partition that removes paused samples. An implementation that removes pauses before this processing can discard information that affects the model's inputs. Keep the unmodified file when recovering a session. The five cases establish the input difference on a fixed build. They supply no estimate of what surface the model would select. [Stored-file layout](stored-files.md) · [Packaged model requirements](native-coverage.md#where-the-raw-file-path-still-depends-on-colgate)

## Reproduce how the native routines filter zone scores

```sh
python tools/verify_native_zone_scores.py /path/to/libkml_jni.so
```

The verifier supplies its own scores and allowed zones to the original native routines. `getGuessedZonesOfCluster` at `0x2639ac` retains zones present in more than half of the samples in the cluster's half-open interval. The denominator includes samples with no hint. Two zones can both satisfy the test. `updateScores` at `0x263d2c` leaves unrestricted scores unchanged, clears all scores when the allowed list is explicitly empty, and renormalizes the allowed scores otherwise. With an allowed zone whose only input score was zero, this routine returned NaN for that zone and zero for the other 15. Whether a production model can emit that combination remains unverified.

The production `guessMouthZones` path runs the GRU to obtain scores, applies the restrictions, and calls `balanceClusters` at `0x268124`. The balancing routine separately uses a zone-angle processor. The eight synthetic checks reach the hint and score-filter routines. The trained GRU, stock validator values, and downstream balance calculation remain outside those checks.

## Reproduce the timing of assigned passes

```sh
python tools/verify_native_pass_timing.py /path/to/libkml_jni.so
```

The verifier supplies sample ranges with made-up zone assignments to `computeProcessedBrushing` at `0x244248`, with empty test angle and speed settings. It reads the result's separate session time and duration and runs the native version-1 JSON writer. The test covers no assigned range, a single sample, a gap and repeat visit, and externally supplied durations.

The repeated-visit fixture has ten half-second samples. Its assigned ranges are `[1, 3)` and `[6, 7)` for the lower-left chewing surface, plus `[3, 5)` for the upper-left chewing surface. The native writer produced pairs of `pass_datetime` and `effective_time` in tenths of a second. The two lower-left pairs were `(5, 10)` and `(30, 5)`. The upper-left pair was `(15, 10)`. The default session duration was 3.5 seconds, reaching the end of the last assigned range. A supplied duration replaced that session field and the saved passes stayed the same. [Export individual passes](native-coverage.md#input-identity-and-time-units)

## Run the complete native scorer on an invented recording

Use the original `lib/arm64-v8a/libkml_jni.so` from the 2.16.0 universal APK or the 2.27.0 ARM64 split. Supply both to compare the results. The tool checks the full SHA-256 of each binary before loading it. It runs locally with the same Python, Unicorn and pyelftools requirements as the checkup comparison above.

```sh
python tools/verify_native_stored_replay.py /path/to/2.16/libkml_jni.so /path/to/2.27/libkml_jni.so
```

The default input is the same 320-byte Classic file used in the [Netsim transfer test](bluetooth-lab.md#stock-android-replay-fixture). You can also pass a copy of that fixed file with `--frame`. The tool checks that it matches the synthetic fixture and validates the transport CRC before giving the original parser the header and payload. The original processor reads the generated GRU and configuration inputs locally, predicts scores for four 12-sample windows, assigns zones, serializes the passes, and calculates the checkup. Hum Local independently recomputes all 16 zone percentages and the whole-mouth result from the emitted passes.

The recording has 37 half-second samples, 16 seconds with the motor active, and two pauses. The processed brushing in both versions preserves the timestamp, reports a duration of 15.5 seconds, and credits 14 seconds across four passes. The processed duration and credited time are separate measurements from the motor-active time.

| Invented winning model index | First two passes | Last two passes | Whole-mouth coverage |
| --- | --- | --- | --- |
| 3 | Lower-right molar chewing surface | Upper-front inside surface | 13% |
| 15 | Upper-front inside surface | Upper-front outside surface | 13% |

The test model has zero recurrent and input weights, zero offsets, unit normalization divisors, and one output bias of 8. Changing the biased index changes the native softmax winner with a probability of about 0.995. It also changes the recorded zones. These 13% results use invented weights and movement. The [separate trained-model replay](android-offline-scorer.md#verified-results) scored the same invented recording at 15% with Colgate's archived HE1 model. Anatomical accuracy still needs independent observation on real brushings.

Both archived ARM64 libraries produced matching pass JSON and checkup values in these tests. The 2.16.0 library hashes to `0e3bcb052798346c2db9a4380b043711fb7f6182b2b6dedef69432a74b26f13f`. Comparing instructions in the two builds found that 10,884 changed words in `.text` and 3,353 in `.plt` were AArch64 page references that moved by the same `0x5000` delta as the writable segment. The remaining changed instruction returns the library patch version. The read-only data section matched byte for byte. The comparison covers the ARM64 native binaries. The Android user interface, provider selection, and x86-64 build require their own checks. [Signed package inventory](android-archive-inventory.md) · [Model resources](native-coverage.md#model-resources-in-the-android-archives)
