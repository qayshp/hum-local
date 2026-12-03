# Score saved Hum Electric recordings offline

The replay tool takes a Hum Electric (HE1) Classic v2 brushing file and runs the trained model from the archived **Colgate Connect Android 2.27.0** release. It returns the default check-up, the native per-zone passes and the original recording's motor-active time. The record itself does not identify the handle model, so this tool always uses HE1. It accepts the original file including its four-byte transfer CRC. [Original file format](stored-files.md) · [Coverage and timing fields](native-coverage.md)

## Run in a disposable Android emulator

Use a local copy of the verified 2.27.0 XAPK, Python 3.11 or newer, a JDK, Android platform API 35, SDK Build Tools 36.0.0 and an Android 16 ARM64 emulator. The build and replay were verified on Apple Silicon. The emulator should be offline, with Wi-Fi and mobile data disabled. Use its explicit serial from `adb devices`. Android Settings can turn on airplane mode. [Verified Android archive](android-archive-inventory.md) · [Android Emulator setup](https://developer.android.com/studio/run/emulator)

```sh
mkdir -p private
python tools/android-model-lab/build.py "$HOME/Library/Android/sdk" private/hum-score-lab.apk
python tools/android-model-lab/replay.py /path/to/2.27.0.xapk \
  --lab-apk private/hum-score-lab.apk --serial emulator-5554 --output private/synthetic-score.json
```

The default run uses the repository's invented Bluetooth recording. Reuse the built APK for further runs. The build tool creates a separate lab signing key beside the output and reuses it for subsequent builds in that folder. Keep both files in the private build folder. If ADB uses a custom server port or executable, pass `--adb-port` or `--adb`.

Add `--record` to score an original file saved from an HE1. The tool works on the copied recording. It leaves the brush and its queue alone. Run one replay at a time per emulator.

```sh
python tools/android-model-lab/replay.py /path/to/2.27.0.xapk \
  --lab-apk private/hum-score-lab.apk --serial emulator-5554 \
  --record private/saved-brushing.brush --output private/saved-coverage.json
python -m hum_local.surfaces private/saved-coverage.json --checkup
python -m hum_local.surfaces private/saved-coverage.json --passes
```

The result gives the Unix start time, the native processed duration, the whole-mouth coverage for the default five-second per-zone goal, the time the motor was active in the original recording and the source SHA-256. `processed_data` contains the native pass and quality fields. Hum Local independently recomputes the whole-mouth percentage from the serialized passes before emitting the result. Keep the input and output local if they describe an actual brushing.

## Verified results

The pinned 320-byte fixture produced **15%** whole-mouth coverage, a **15.5-second** native session duration and **16 seconds** of observed motor activity. It assigned four passes to three zones. The upper-right inside molar zone received 4.0 seconds, the upper-left inside molar zone received 3.0 seconds and the upper-front inside zone received 7.0 seconds over two passes. An invented 240-sample recording with a two-minute span returned **40%**, a **103.5-second** native duration and **104 seconds** of observed motor activity.

The short recording produced the same pass JSON and check-up using either normal installed-package resources or the archived APK alone. For the second test, Colgate Connect was removed from the disposable guest. The network was disabled throughout. The repository tool uses the archive-only route.

The Android lab app loads the pinned base APK's resources through `ResourcesProvider` and its Java classes through `DexClassLoader`. It loads the exact ARM64 JNI library from the matching split and calls the app's local HE1 providers and stored-brushing processor. It has no network permission, uses its own app identity and removes its per-run files from the emulator. The source repository contains the lab code. The original binaries and model resources come from the local archive and stay on the computer and in the temporary emulator workspace during the test. [Android resource loader](https://developer.android.com/reference/android/content/res/loader/ResourcesProvider) · [Android class loader](https://developer.android.com/reference/dalvik/system/DexClassLoader) · [Read-only file requirements](https://developer.android.com/about/versions/14/behavior-changes-14#safer-dynamic-code-loading)

These results exercise the original trained classifier on invented motion. Accuracy against observed tooth surfaces, other models, account-specific goals and the stock app's automatic sync remain to be verified. The tool processes stored files. Live coaching still uses the project's timing prompts. [Live coaching and calibration](live-zones.md)
