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
