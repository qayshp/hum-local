# Android Hum Local coach

Hum Local uses the trained live and stored-brushing models in the Colgate Connect 2.27.0 Android archive. The standalone app runs on ARM64 Android 15 and later. It uses Bluetooth and local files without a Colgate account or an internet permission. The app package contains Hum Local code. Importing the original model requires a local copy of the verified 2.27.0 XAPK. [Archive identity and expected hashes](android-offline-scorer.md)

## Build and open

Use Android SDK Platform 35, Build Tools 36.0.0, Python 3.11 or newer and a JDK. This build was verified with JDK 21. Set `ANDROID_HOME` to the installed Android SDK. From the repository root, build and install the APK.

```sh
python tools/android-model-lab/build.py --standalone "$ANDROID_HOME" HumLocal.apk
adb install HumLocal.apk
```

The build defaults to a local development signing key. Keep the key for future updates so Android can install them over the existing app and retain the saved history.

1. Open **Hum Local** and tap **Choose archive**. Select the 2.27.0 XAPK in Android's file picker and wait for **Offline model ready**. Hum Local checks the archive and copies the required files into its private storage. [Android system file picker](https://developer.android.com/training/data-storage/shared/documents-files)
2. Tap **Find brushes**, grant **Nearby devices** access and choose the handle to use. The list recognizes the Hum Electric HE1 advertisement and normal device service. When two handles advertise the same name, the final bytes of their Bluetooth addresses help identify them. [Android Bluetooth permissions](https://developer.android.com/develop/connectivity/bluetooth/bt-permissions)
3. Select the brushing hand and tap **Start coaching**. Wait for the prompt, then press the brush's power button. The app checks that the selected handle is in normal mode before enabling its motion stream. The prompts advance with observed motor time. Pauses freeze the timer, and movement feedback requires a fresh, consecutive motion window. [Prompts, timing and movement cues](android-bluetooth-coach.md#run-the-full-guided-sequence)

## Keep a local history

After a session ends normally, **History** shows the brush's advertised name, when coaching was launched, and the observed motor-on time. The app also records whether the two-minute goal completed and how many model updates met the movement rule. That count measures feedback events. Per-surface coverage, original brush recordings and old Colgate Connect sessions are outside this history.

Choose **Export JSON** in History and save the file in Android's file picker to make a portable copy. The export preserves the summary fields without raw motion samples or Bluetooth addresses.

## Score a saved recording

With **Offline model ready** showing, select **Score saved recording** and choose an original Classic v2 `.brush` file from a known Hum Electric HE1. Use the complete file exported from a Windows brush archive or Hum Coach for iPhone. The app verifies the file size, framing and CRC before scoring it on the phone. The Classic format identifies the recording layout. Confirm the handle model when choosing a file. [Windows originals](windows-quickstart.md#view-brushing-history) · [iPhone originals](iphone-coach.md#save-a-stored-brushing)

The check-up displays estimated coverage using the model's default five seconds per surface. It shows the recording date, measured motor-on time, model-processed duration, and model-assigned time and pass count for each of the 16 surfaces.

Choose **Export score JSON** to save a copy through Android's document picker. The report contains the original file's SHA-256 and the unchanged model output. Use the report with `history_archive attach-score` to display the score inside the exact matching Windows archive receipt. Keep the original `.brush` file and the exported report together. The phone's **History** screen contains its live coaching summaries. [Android system file picker](https://developer.android.com/training/data-storage/shared/documents-files) · [Attach a score to a Windows archive](android-offline-scorer.md#add-coverage-to-a-family-archive)

## Verification

On an offline ARM64 Android 16 emulator, the app imported the original model through the file picker, scanned for a synthetic Hum Electric, and coached a short session using the left-handed stream. The fixture sent 525 notifications and acknowledged stream shutdown. The app saved 9,011 milliseconds of observed motor time and three movement feedback events. After a force-stop and relaunch, the app still showed the imported model and saved session. The JSON selected in Android's save dialog contained that same record.

Two more sessions ran consecutively in the same app process. Switching from right-handed to left-handed coaching sent the corresponding stream controls, and the export contained all three sessions with distinct start times. The diagnostic build also still returned 15% default coverage for the synthetic Classic recording and 48 updates for the 1,200-sample live replay.

The stored check-up was tested in airplane mode on the same Android and CPU architecture. An app update retained the previously imported model. The app displayed 15% estimated coverage, 16 seconds of motor-on time, 15.5 seconds of model-processed time, and all 16 surface rows for the invented Classic fixture. It rejected a damaged CRC and scored the valid file again in the same process. Android's save dialog stayed open while the app process was killed and recreated. The exported JSON matched the previous diagnostic result field for field, and the ARM64 Windows viewer opened it after attachment to the same original recording.

A separate diagnostic test completed the two-minute, 16-area sequence, including two motor pauses. Connection and movement feedback on a physical Hum Electric still require verification. [Bluetooth lab results](android-bluetooth-coach.md#verified-behavior)
