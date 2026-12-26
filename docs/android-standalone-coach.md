# Android Hum Local coach

The Hum Local preview targets ARM64 devices with Android 15 or later. It uses Bluetooth and local files without a Colgate account or internet permission. Earlier builds ran in an offline Android 16 ARM64 emulator with a simulated Hum Electric HE1. A physical brush connection, first-use recording, queue retention and live movement feedback still need testing with this app. [New and previously used brushes](brush-setup.md) · [Verification details](#verification)

| What you have | What you can try |
| --- | --- |
| The Hum Local APK alone | Find HE1 brushes, try reading a stored brushing and export saved originals. |
| The APK and a verified Colgate Connect 2.27.0 XAPK | Import the model to enable coaching and scoring. Try [the synthetic recording](#score-a-saved-recording) without connecting a brush. |
| History in the retired Colgate app | Preserve the existing installation and look for [saved database copies or exports](export-fields.md). Hum Local cannot access Connect's private files or retrieve account history. |

**Keep a private copy of the original 2.27.0 XAPK outside the app.** Select it as a file inside Hum Local without installing or launching Colgate Connect. The [importer](../tools/android-model-lab/CoachArchive.java) verifies the size and SHA-256 of the whole archive, the base APK, the ARM64 split and the native library. Repacking the same APKs can change the archive hash and fail import. Hum Local keeps the base APK and native library in its no-backup directory. History and recording exports omit the engine, so a fresh installation needs the original XAPK again. [Archive identity and expected hashes](android-releases.md) · [Local data clearing in Connect](android-retirement-test.md)

## Install the Android preview

Download `hum-local-android-preview.1.apk` to an ARM64 phone running Android 15 or later. Open the APK from the phone's Files app, or identify the intended target with `adb devices` and replace `SERIAL` in `adb -s SERIAL install hum-local-android-preview.1.apk`. The release includes SHA-256 checksums and a synthetic recording for trying the scorer without a brush. It uses a project signing key. Android requires the same signing key to update an existing installation. Before switching signing keys, save both [History → Export JSON](#keep-a-local-history) and [Stored recordings → Export stored recordings backup](#move-a-recording-to-iphone-or-windows) outside the app. This Android build has no in-app restore for either collection. Importing the model again only restores scoring capability. [Android preview downloads](https://github.com/qayshp/hum-local/releases/tag/android-v0.1.0-preview.1)

## Build from source

Use Android SDK Platform 35, Build Tools 36.0.0, Python 3.11 or newer and a JDK. This build was verified with JDK 21. Set `ANDROID_HOME` to the installed Android SDK. Build from the repository root in a POSIX shell. Choose a private, unsynced location outside the checkout for `HUM_PRIVATE`. Use a new APK filename on each build.

```sh
umask 077
HUM_PRIVATE="$HOME/HumLocal-private"
mkdir -p "$HUM_PRIVATE"
python tools/android-model-lab/build.py --standalone "$ANDROID_HOME" "$HUM_PRIVATE/HumLocal.apk"
```

For an authorized install, choose the target from `adb devices` and run `adb -s SERIAL install "$HUM_PRIVATE/HumLocal.apk"` with its identifier.

Both build modes default to the same development key file beside the APK, `hum-score-lab.p12`, with a fixed development password. This key cannot update the published preview. Use it for local development only. Keep the key private for future updates so Android can install them over the existing app and retain the saved history.

## Connect a brush

For a [new HE1](brush-setup.md#brand-new-or-never-set-up) you can scan without a model. Selecting a result only stops discovery. The app has no family assignment step. Avoid the stored-recording buttons for a connection check because they can select a queued file.

1. For coaching or scoring, tap **Choose archive**. Select the 2.27.0 XAPK in Android's file picker and wait for **Offline model ready**. Hum Local checks the archive and copies the required files into its private storage. You can skip this step to [read a stored brushing](#read-one-stored-brushing-over-bluetooth). [Android system file picker](https://developer.android.com/training/data-storage/shared/documents-files)
2. Turn on Bluetooth and wake one handle. Tap **Find brushes**, grant **Nearby devices** access and select the handle. The nine-second scan looks for both HE1 model code 6 and the normal Device service. It omits the replaceable-battery HB1. If names match, use the displayed address suffix to tell handles apart. Selecting a result stops the scan. It does not change the handle's owner or transfer a profile. [Discovery code](../tools/android-model-lab/BrushPicker.java) · [Android Bluetooth permissions](https://developer.android.com/develop/connectivity/bluetooth/bt-permissions)
3. For a live trial, select the brushing hand and tap **Start coaching**. Wait for the prompt, then press the brush's power button. The app checks that the selected handle is in normal mode before enabling its motion stream. The prompts advance with observed motor time. Pauses freeze the timer, and movement feedback requires a fresh, consecutive motion window. [Prompts, timing and movement cues](android-bluetooth-coach.md#run-the-full-guided-sequence)

## Keep a local history

After a session ends normally, **History** shows the brush's advertised name, when coaching was launched, and the observed motor-on time. The app also records whether the two-minute goal completed and how many model updates met the movement rule. That count measures feedback events. Per-surface coverage, original brush recordings and old Colgate Connect sessions are outside this history.

Choose **Export JSON** in History and save the file in Android's file picker to make a portable copy. The export preserves the summary fields without raw motion samples or Bluetooth addresses. It includes the brush display name and no person field. Keep it private. If a handle changes users, record who used it and when so earlier sessions stay separate.

## Read one stored brushing over Bluetooth

Start on a handle with only a disposable test brushing. A read issues file commands even though it omits the erase command. If the handle may contain [someone else’s sessions](brush-setup.md#previously-used-by-someone-else), skip both read buttons.

1. Wake your Hum Electric HE1 and leave its motor off. In Hum Local, tap **Find brushes**, grant **Nearby devices** access, and select the handle.
2. Tap **Read stored brushing**. The app checks the firmware response and pending count, requests one file and saves a supported Classic v2 original in private storage after checking the format and CRC. It then rechecks the pending count and closes the session. This path sends no erase command. [Classic file-transfer protocol](android-ble.md#file-transfer-for-he1-and-hb1) · [Android Bluetooth transfer](https://developer.android.com/develop/connectivity/bluetooth/ble/transfer-ble-data)
3. Open **Stored recordings** to revisit a saved original. Choose **Export original recording** to copy the exact CRC-bearing `.brush` bytes. With the offline model imported, the app can score the original immediately after a read or from its saved receipt.

Saving and exporting originals work before importing the model. **Read stored brushing** reads one queue entry. Repeat reads can return the same recording. The app keeps one receipt per combination of Bluetooth identifier and recording hash. If the post-read queue check or close is unconfirmed, a successfully saved original stays available.

## Try successive queued recordings

Use only a spare with disposable recordings. After selecting one awake Hum Electric with its motor off, tap **Read queued brushings**. Hum Local tries successive selections in one Bluetooth connection, up to the starting queue count. It verifies and saves each distinct original before requesting another. It checks the queue count after each transfer and stops if the count changes, if the brush returns the same file again in that attempt, or if the transfer is interrupted. The commands omit erasure. Use **Stop after current recording** to end the batch without interrupting a transfer that has already begun.

Open **Stored recordings** for the files available on the phone. A verified file can reuse an existing local receipt from an earlier attempt. The count shown on the result screen comes from the brush during that connection. The [Windows HE1 transfer](android-ble.md#physical-he1-transfer-on-windows) repeatedly reached one file without a count between selections. Access to successive files and retention after disconnect using this Android client remain unverified.

## Score a saved recording

With **Offline model ready** showing, select **Score saved recording** and choose an original Classic v2 `.brush` file from a known Hum Electric HE1. You can also open a local receipt under **Stored recordings** and choose **Score saved brushing**. The app verifies the file size, framing and CRC before scoring it on the phone. The Classic format identifies the recording layout. Confirm the handle model when choosing an imported file. [Windows originals](windows-quickstart.md#view-brushing-history) · [iPhone originals](iphone-coach.md#save-a-stored-brushing)

The check-up displays estimated coverage using the model's default five seconds per surface. It shows the recording date, measured motor-on time, model-processed duration, and model-assigned time and pass count for each of the 16 surfaces.

To try scoring without a brush, download `synthetic-he1.brush` from the Android preview release and open it with **Score saved recording** after importing the model. In the Android 16 ARM64 emulator, the same sample produced **15% coverage**, **16 seconds motor-on**, and **15.5 seconds processed**. The sample is generated by `tools/bluetooth-lab/stock_classic_fixture.py`. [Synthetic replay results](android-offline-scorer.md#verified-results)

Choose **Export score JSON** to save a copy through Android's document picker. The report contains the original file's SHA-256 and the unchanged model output. Use the report with `history_archive attach-score` to display the score inside the exact matching Windows archive receipt. Keep the original `.brush` file and the exported report together. The phone's **History** screen contains its live coaching summaries. [Android system file picker](https://developer.android.com/training/data-storage/shared/documents-files) · [Attach a score to a Windows archive](android-offline-scorer.md#add-coverage-to-a-family-archive)

### Verify a published APK in an offline emulator

1. Start a fresh ARM64 Android 15 or later emulator. Enable airplane mode, turn off Wi-Fi and confirm that Colgate Connect is absent. Substitute the serial from `adb devices` for `SERIAL`. Confirm the disposable guest with `adb -s SERIAL emu avd name`. Leave any preserved guest intact.
2. Check the downloaded APK and synthetic file against the release's checksum files. Install the APK with `adb -s SERIAL install hum-local-android-preview.1.apk`. Use `adb -s SERIAL push FILE /sdcard/Download/` to stage the verified 2.27.0 XAPK and `synthetic-he1.brush`.
3. In Hum Local, import the archive and wait for **Offline model ready**. Quit and reopen Hum Local to check that it remembers the model. Then choose **Score saved recording**, open `synthetic-he1.brush`, and save the result with **Export score JSON** in Downloads.
4. Pull the saved file with `adb -s SERIAL pull /sdcard/Download/hum-local-brushing-score.json`. Use the actual filename if Android's file picker changed it. From the repository root, run the verifier below. It checks the fixture fingerprint, motor time, model duration, coverage derived from the complete 16-surface report, and all four expected surface passes.

```sh
python tools/android-model-lab/check_preview_score.py hum-local-brushing-score.json
```

## Move a recording to iPhone or Windows

Open **Stored recordings → Export stored recordings backup** to save the entire local recording library in one JSON file. With no model configured, the backup contains the originals. If you have imported the model, the app calculates and checks the scores locally before opening Android's save picker. If a score fails, the backup still includes that original and reports the missing check-up. The file must fit the iPhone restore limit of 128 MiB. This export includes every brush saved in **Stored recordings**. Timed coaching summaries have their own export under **History**.

Open a receipt under **Stored recordings** or its check-up, then choose **Export recording backup**. Android saves one portable JSON file with the complete original recording and its check-up when available. With the model imported, exporting from a receipt can calculate its score. Without the model you can still save the original in a backup. [Android system file picker](https://developer.android.com/training/data-storage/shared/documents-files)

On iPhone, copy the file into Files and use **History → Restore history backup** in Hum Coach. Recordings exported from Android start unassigned. Use **Person** to assign a restored brushing when you know who brushed. On Windows, choose **Open source → Hum Coach iPhone backup** and select the same file. [iPhone restore](iphone-coach.md#restore-coach-history-on-an-iphone) · [Windows history viewer](windows-quickstart.md#view-brushing-history)

Re-exporting the same Android receipt keeps its backup identity. A later backup can add a score to an already restored recording while keeping its iPhone family assignment. A separately captured iPhone receipt uses that phone's Bluetooth identity and may appear as a second copy. Older Android receipts had no save timestamp saved by the app. Their backups use the export time for that field and retain the brush's own session timestamp in the original bytes.

## Score a phone history backup

Use a portable Hum Coach history backup containing original brush recordings. The separate **Recovered Colgate history** report contains historical measurements and cannot be rescored here. [iPhone backup contents](iphone-coach.md#back-up-the-iphone-coachs-history)

1. On the iPhone, open **History → Export history backup** in Hum Coach and copy the JSON file to Android.
2. In Hum Local for Android, import the offline model if needed. Choose **Score Hum Electric phone backup**, select **Identified Hum Electric HE1 recordings**, and pick the JSON file. Review the counts for new check-ups, existing check-ups, and originals kept without a score.
3. Save the scored copy from the file picker. On iPhone, use **History → Restore history backup**, select the scored copy, and review the preview before choosing **Restore missing history**. On Windows, use **Open source → Hum Coach iPhone backup** to open the same file. [iPhone restore](iphone-coach.md#restore-coach-history-on-an-iphone)

The scored copy keeps the original brush IDs, model codes, recording fingerprints, and timestamps, so iPhone can match the recordings it already has. It also includes the family profiles, assignments, timed observations, and existing check-ups. Unfamiliar recordings stay in the copy as originals. Each file must fit the shared 128 MiB backup limit.

By default, Android scores recordings with Bluetooth model code 6, the code observed on the rechargeable Hum Electric HE1 handles. Explicitly labeled other models stay in the output as originals. Older backups and some iPhone recordings lack a model code. Choose **Include unlabeled recordings from known HE1 brushes** only when you know those source handles were HE1 brushes. The HE1 and HB1 can use the same Classic file layout. [Classic file format](android-ble.md#file-transfer-for-he1-and-hb1)

## Verification

The [published preview](https://github.com/qayshp/hum-local/releases/tag/android-v0.1.0-preview.1) passed APK signature, manifest and package content checks. The runs below used earlier builds. The [runtime test of the published APK](#verify-a-published-apk-in-an-offline-emulator) remains open.

On an offline ARM64 Android 16 emulator, the app imported the original model through the file picker, scanned for a synthetic Hum Electric, and coached a short session using the left-handed stream. The fixture sent 525 notifications and acknowledged stream shutdown. The app saved 9,011 milliseconds of observed motor time and three movement feedback events. After a force-stop and relaunch, the app still showed the imported model and saved session. The JSON selected in Android's save dialog contained that same record.

Two more sessions ran consecutively in the same app process. Switching from right-handed to left-handed coaching sent the corresponding stream controls, and the export contained all three sessions with distinct start times. The diagnostic build also still returned 15% default coverage for the synthetic Classic recording and 48 updates for the 1,200-sample live replay.

The stored check-up was tested in airplane mode on the same Android and CPU architecture. An app update retained the previously imported model. The app displayed 15% estimated coverage, 16 seconds of motor-on time, 15.5 seconds of model-processed time, and all 16 surface rows for the invented Classic fixture. It rejected a damaged CRC and scored the valid file again in the same process. Android's save dialog stayed open while the app process was killed and recreated. The exported JSON matched the previous diagnostic result field for field, and the ARM64 Windows viewer opened it after attachment to the same original recording.

The offline Android guest also read a queued recording over its Bluetooth stack from the synthetic Hum Electric. The first read completed before any model was imported. The complete 320-byte original survived an app force-stop and exported byte for byte. After model import, a repeat read displayed the 15% check-up and left one receipt. Across three Android reads, the fixture logged three stream requests, three closes, zero erase requests, and one file still pending. The Android exports of the raw file and its score opened together in the Windows history viewer. Separate runs verified that an empty queue stopped before file selection and that a file with a deliberately damaged CRC never became a saved receipt. [Synthetic brush and fixture](bluetooth-lab.md#stock-android-replay-fixture)

The Android backup test exported the same synthetic original before and after model import. The second backup added the verified check-up while retaining the exact original bytes, save time, and brush identity. Exporting again from a reopened stored receipt produced the same scored backup. The Windows viewer opened both versions and displayed the saved 16 surface measurements when the score was present. An iPhone simulator restored the original-only backup and assigned it to a test family member. Restoring the scored backup added one check-up to that same recording and preserved the assignment.

For the library export, an Android 16 ARM64 emulator read three different recordings from the advancing Bluetooth fixture. It exported all three before and after importing the model. The two backups had byte-identical originals and the same brush identity and save times. The scored backup added three reports, each with 15% estimated coverage, 16 seconds of motor time, 15.5 seconds of model-processed time, and 16 surfaces. Canceling the save picker returned to the recording library. Killing the app process while the picker was open and then saving produced an identical scored file. The Windows ARM64 viewer opened both backups. The iPhone simulator restored the first as three new recordings and the second as three new check-ups while retaining the existing family assignment through relaunch. The simulated brush reported three queued originals before and after the read, with no erase or settings writes.

For the phone backup score, the Swift app's encoder supplied a fixture with four originals, two family profiles, existing assignments, one timed observation, and one existing check-up. An Android 16 ARM64 emulator with Bluetooth and external network access disabled added two verified check-ups and kept the unfamiliar original and old report byte-for-byte. Scoring the result again produced an identical file. The Windows viewer showed all five sessions, including the newly scored recording in its assigned person's history. Restoring the result through Files on an iPhone simulator added two check-ups and zero other entries. An assignment edited locally after the original export was still present after relaunch. Android rejected the wrong backup format, an invalid recordings field, and a mismatched SHA-256 before offering to save a copy.

A separate native Swift fixture included an unscored HE1 recording, an unscored recording marked with another model code, an older unmarked recording, and an existing HE1 check-up. The Android emulator added one score in identified-only mode and two when explicitly including older recordings. The other labeled model remained unscored in both runs, even though its original bytes matched one of the HE1 recordings. The iPhone decoder and Windows viewer reopened both exact outputs. All originals, model codes, dates, and family data were preserved. Merging on iPhone also kept a newer local family assignment. Android rejected a contradictory model code on an existing HE1 report before opening the save picker.

The queued-read button saved three distinct originals in the advancing fixture test. All three exported files matched the source bytes and reopened after force-stop. The repeat and count-change fixtures each stopped after one distinct original. Pressing **Stop after current recording** during a delayed transfer also retained the first original and made no second selection. [Command traces and queue scenarios](bluetooth-lab.md#android-queue-fixture)

A separate diagnostic test completed the two-minute, 16-area sequence, including two motor pauses. Connection and movement feedback on a physical Hum Electric still require verification. [Bluetooth lab results](android-bluetooth-coach.md#verified-behavior)
