# Score saved Hum Electric recordings offline

The [Android preview](android-standalone-coach.md#score-a-saved-recording) can score a copied `.brush` recording through the system file picker and export the result for a matching Windows archive receipt. The diagnostic tool below runs in an offline ARM64 Android emulator and can also score eligible recordings in a Hum Coach history backup. These workflows use a local 2.27.0 XAPK. Neither requires signing in to Colgate Connect or installing it. Tests used synthetic recordings in an Android 16 ARM64 emulator.

The replay tool takes a Hum Electric (HE1) Classic v2 brushing file and runs the trained model from the archived **Colgate Connect Android 2.27.0** release. It returns the default check-up, the native per-zone passes and the original recording's motor-active time. The record itself does not identify the handle model, so this tool always uses HE1. It accepts the original file including its four-byte transfer CRC. [Original file format](stored-files.md) · [Coverage and timing fields](native-coverage.md)

## Run in a disposable Android emulator

Use a local copy of the verified 2.27.0 XAPK, Python 3.11 or newer, a JDK, Android platform API 35, SDK Build Tools 36.0.0 and an Android 16 ARM64 emulator. The build and replay were verified on Apple Silicon. The emulator should be offline, with Wi-Fi and mobile data disabled. Replace `SERIAL` throughout with the disposable guest identifier from `adb -P 5037 devices`. Confirm its name with `adb -P 5037 -s SERIAL emu avd name` before each run. If using `--adb` or `--adb-port`, substitute the same executable and server port in **both** checks. The [runner](../tools/android-model-lab/replay.py) checks the emulator and network state and can install or stop the lab package. An offline guest may still contain preserved account data. Never use a preserved guest. Android Settings can turn on airplane mode. [Verified Android archive](android-archive-inventory.md) · [Android Emulator setup](https://developer.android.com/studio/run/emulator)

Run these POSIX examples from the checkout. Use a private, unsynced location outside it for `HUM_PRIVATE`. Set it again in each new terminal. The command needs a fresh APK output path.

```sh
umask 077
HUM_PRIVATE="$HOME/HumLocal-private"
mkdir -p "$HUM_PRIVATE"
python tools/android-model-lab/build.py "$HOME/Library/Android/sdk" "$HUM_PRIVATE/hum-score-lab.apk"
python tools/android-model-lab/replay.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL --output "$HUM_PRIVATE/synthetic-score.json"
```

Both builds display **Hum Local**. For `--lab-apk`, use the default build above. [Replay](../tools/android-model-lab/replay.py) uses `run-as` and `.ReplayActivity` in the debuggable package `org.humlocal.scorelab`. The [standalone build](../tools/android-model-lab/build.py) uses `org.humlocal.coach`, disables debugging and omits that activity from its manifest. If both are installed, a successful lab run still exercises the diagnostic package. To verify the published APK, use its [file picker and exported score check](android-standalone-coach.md#verify-a-published-apk-in-an-offline-emulator).

The default run uses the repository's invented Bluetooth recording. Reuse the built APK for further runs. The build tool creates a local development key beside the output and reuses it across builds in that folder, including [standalone builds](android-standalone-coach.md#build-from-source). Keep both files in the private build folder.

Add `--record` to score an original file saved from an HE1. The tool works on the copied recording. It leaves the brush and its queue alone. Run one replay at a time per emulator.

```sh
python tools/android-model-lab/replay.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL \
  --record "$HUM_PRIVATE/saved-brushing.brush" --output "$HUM_PRIVATE/saved-coverage.json"
python -m hum_local.surfaces "$HUM_PRIVATE/saved-coverage.json" --checkup
python -m hum_local.surfaces "$HUM_PRIVATE/saved-coverage.json" --passes
```

The result gives the Unix start time, the native processed duration, the whole-mouth coverage for the default five-second per-zone goal, the time the motor was active in the original recording and the source SHA-256. `processed_data` contains the native pass and quality fields. Hum Local independently recomputes the whole-mouth percentage from the serialized passes before emitting the result. Keep the input and output local if they describe an actual brushing.

## Score a Hum Coach phone backup on the Mac

Use the portable backup containing original brush recordings. The separate [Recovered Colgate history report](iphone-coach.md#view-recovered-colgate-history) contains previously saved measurements and cannot supply raw recordings for this tool. Use a disposable guest because the tool stages a copy of the entire backup there during scoring.

In Hum Coach on the iPhone, choose **History → Export history backup** and copy the resulting JSON to the Mac. Build the lab APK once using the emulator setup above. Start a dedicated Android 16 ARM64 emulator, turn on airplane mode, and turn off Wi-Fi if it stays enabled. Repeat the [guest identity checks](#run-in-a-disposable-android-emulator) with the SDK executable used below, then substitute the verified serial and your paths. This mode uses Python's standard library on the Mac.

```sh
python3 tools/android-model-lab/replay.py /path/to/2.27.0.xapk \
  --adb "$HOME/Library/Android/sdk/platform-tools/adb" --serial SERIAL \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --phone-backup "$HUM_PRIVATE/iphone-history.json" \
  --output "$HUM_PRIVATE/iphone-history-scored.json"
```

The command writes a new portable backup and prints only the counts. It scores confirmed Hum Electric HE1 recordings and keeps existing check-ups, original files, brush identities, family assignments, and timed observations. It leaves recordings from other models as originals. Add `--include-unlabeled-he1` only if you know the recordings without a model code came from Hum Electric HE1 handles.

Copy the scored file back to the iPhone. Use **History → Restore history backup**, review the added check-ups, and choose **Restore missing history**. The original recording IDs let Hum Coach match the scores to the existing history. The same scored file opens in the Windows history viewer. The diagnostic does not communicate with a brush during this run. [iPhone restore](iphone-coach.md#restore-coach-history-on-an-iphone) · [Windows history viewer](windows-quickstart.md#view-brushing-history)

## Add coverage to a family archive

For a SQLite archive created from a known Hum Electric HE1, install the Hum Local Python package into the environment that runs the scorer. Pass the archive with `--archive`, or add `--receipt 1` to score just receipt 1. This uses the same offline emulator setup as a single-file replay.

```sh
python -m pip install .
python tools/android-model-lab/replay.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL --archive "$HUM_PRIVATE/electric.sqlite3"
```

The scorer processes distinct recordings and saves each successful result immediately. It skips existing scores and reports recordings with unsupported formats. Rerun the command after an interruption to resume. The score is attached inside the archive by the SHA-256 of the original CRC-bearing recording. The archive keeps the original bytes and capture receipts. A Classic file carries no brush model identifier, so use the HE1 model for archives from a confirmed HE1.

When scoring on another device, work on a copy of the SQLite archive. Export the recording for a receipt, score it with the single-file command above or the [Android file picker](android-standalone-coach.md#score-a-saved-recording), then bring the JSON report back and attach it to the same receipt. The attachment checks the frame SHA-256 and CRC, timestamp, motor time and the coverage recomputed from all 16 surfaces.

```sh
python -m hum_local.history_archive export "$HUM_PRIVATE/electric.sqlite3" 1 "$HUM_PRIVATE/saved-brushing.brush"
# Score saved-brushing.brush and bring back saved-coverage.json before continuing.
python -m hum_local.history_archive attach-score "$HUM_PRIVATE/electric.sqlite3" 1 "$HUM_PRIVATE/saved-coverage.json"
```

From the extracted Windows preview, use PowerShell with your own private folder. Find the receipt’s `id` with `inspect` and substitute it for `1` in `export` and `attach-score`.

```powershell
$folder = 'C:\private\he1'
$db = Join-Path $folder 'electric.sqlite3'
.\runtime\python.exe -I -X utf8 -m hum_local.history_archive inspect $db
.\runtime\python.exe -I -X utf8 -m hum_local.history_archive export $db 1 "$folder\saved-brushing.brush"
# Score saved-brushing.brush and bring back saved-coverage.json before continuing.
.\runtime\python.exe -I -X utf8 -m hum_local.history_archive attach-score $db 1 "$folder\saved-coverage.json"
```

In the Windows history viewer, choose **Open source → Hum Local brushing archive** and select the scored SQLite file. Select a session to see the default coverage, model source and processed duration. Choose **View surface times** for the per-zone measurements. To combine the coverage with other family history, use `python -m hum_local.timeline --archive "$HUM_PRIVATE/electric.sqlite3"`. The CSV includes the default model percentage, source and model duration in milliseconds alongside the original motor-on time in seconds. The percentage uses the archive model's default five-second goal. [Windows history viewer](windows-quickstart.md#view-brushing-history)

## Verified results

The pinned 320-byte fixture produced **15%** whole-mouth coverage, a **15.5-second** native session duration and **16 seconds** of observed motor activity. It assigned four passes to three zones. The upper-right inside molar zone received 4.0 seconds, the upper-left inside molar zone received 3.0 seconds and the upper-front inside zone received 7.0 seconds over two passes. An invented 240-sample recording with a two-minute span returned **40%**, a **103.5-second** native duration and **104 seconds** of observed motor activity.

The short recording produced the same pass JSON and check-up using either normal installed-package resources or the archived APK alone. For the second test, Colgate Connect was removed from the disposable guest. The network was disabled throughout. The repository tool uses the archive-only route.

In the archive workflow, the offline model scored two distinct invented receipts at 15% each. A repeated copy of the first recording shared its score, and a second brush archive with the same bytes stayed unscored. Rerunning the scorer reused both saved scores. The combined timeline kept the separate 16-second motor-on time and 15.5-second model duration for each scored row. The original CRC-bearing bytes still matched their receipts.

The published Windows ARM64 preview runtime attached an earlier standalone Android export to a new archive holding the exact 320-byte preview fixture. Its timeline reported 16 seconds motor-on, 15% coverage and 15.5 seconds processed. Exporting the original from the scored receipt returned byte-identical data. [Preview fixture and validation](android-standalone-coach.md#verify-a-published-apk-in-an-offline-emulator)

On December 13, 2026, both preview 2 packages (`4c41764`) on Windows 11 ARM64 passed the export and attachment steps above using the [synthetic archive test](../tests/test_timeline_archive.py). The supplied score fixture gave 8% with 16 seconds motor-on and 15.5 seconds processed. The original bytes still matched on export. This checked the Windows commands without running the Android model.

The Mac phone-backup command added one check-up to a synthetic mixed-model backup in identified-only mode and two with the older-recording option. Both scored files matched the corresponding standalone Android exports byte for byte. The iPhone restore code and Windows viewer had independently verified both files. The Mac command kept the input and an existing destination file intact. Invalid input published no new backup, and test runs left no per-run files in the emulator. The diagnostic also replayed the existing single-file and live-motion fixtures successfully.

The Android lab app loads the pinned base APK's resources through `ResourcesProvider` and its Java classes through `DexClassLoader`. It loads the exact ARM64 JNI library from the matching split and calls the app's local HE1 providers and stored-brushing processor. It has no network permission, uses its own app identity and removes its per-run files from the emulator. The source repository contains the lab code. The original binaries and model resources come from the local archive and stay on the computer and in the temporary emulator workspace during the test. [Android resource loader](https://developer.android.com/reference/android/content/res/loader/ResourcesProvider) · [Android class loader](https://developer.android.com/reference/dalvik/system/DexClassLoader) · [Read-only file requirements](https://developer.android.com/about/versions/14/behavior-changes-14#safer-dynamic-code-loading)

These results exercise the original trained classifier on invented motion. Accuracy against observed tooth surfaces, other models and account-specific goals remains unverified. The tool processes stored files. The separate [Android live coach](android-bluetooth-coach.md) uses timed prompts and model-based movement cues. [Live coaching and calibration](live-zones.md)
