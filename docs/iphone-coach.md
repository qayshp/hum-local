# Hum Coach for iPhone

Hum Coach is a local prototype that runs without a Colgate account or service. You can try its timer and view [recovered Colgate reports](#view-recovered-colgate-history) in the iPhone simulator. The Bluetooth code is designed to time the motor, pause when the brush pauses and save completed observations. Tests used simulated brush events. Operation with a physical iPhone and handle remains unverified.

## Try the prototype

Open [`ios/HumCoach.xcodeproj`](../ios/HumCoach.xcodeproj) on a Mac with Xcode. Select the **HumCoach** scheme and an iPhone simulator, then run the app. Choose **Try demo** to see the area prompts, a pause and resume, and the two-minute completion screen. The demo takes about 17 seconds and keeps its practice run separate from saved brushings.

The target requires iOS 17 or later. To run on an iPhone, add your Apple account to Xcode, select a team in the app target's **Signing & Capabilities** settings, and choose your connected iPhone as the run destination. [Apple's Xcode instructions](https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices)

For a physical trial, start with the [new or previously used brush guide](brush-setup.md). Hum Coach looks for a handle already advertising its Bluetooth device service. It has no Colgate account transfer or factory setup step.

1. Keep other phones and brush apps from connecting. Leave Colgate Connect closed and wake just one nearby handle.
2. Select **Find nearby brushes** and grant Bluetooth access. Select the brush in the list. A short suffix helps distinguish otherwise identical names.
3. Wait for **Ready. Start your brush.** With the motor stopped, check **Family → Connected brush → Person** and select the person who will use it. This works for a brush listed as **Unnamed brush** too. Start the motor with the brush's button. The session takes its assignment at motor start.
4. Follow the highlighted area. The schedule uses 30 seconds per area. Keep the app open until it sees the session end. The timer reaching two minutes alone does not save a session. Select **History** to check the motor time.

Moving the app to the background or losing Bluetooth ends the observation as interrupted. Timing covers only the part the phone saw while connected. The highlights are timed instructions. Tooth-surface coverage still needs separate validation. [Live motion evidence](live-zones.md)

## Use Garden and spoken cues

Choose **Garden** above the timer. Each of the four brushing areas has a plant that grows during its 30-second turn. A pot blooms as its turn finishes, growth holds while the motor is paused, and a fresh brushing starts a new garden. The plants track observed motor time. Use **Try demo** to see it work without connecting a brush.

Turn on **Spoken cues** to hear each area and the two-minute cue from an available English iPhone voice. Spoken cues start off each time the app opens and honor the Silent switch. They stop when you turn them off, leave the app, or pause the brush. With VoiceOver enabled, use the accessible area labels and progress values.

## Use surface-by-surface cues

Choose **Surfaces** for 16 cues over two minutes. The coach spends 7.5 seconds of observed motor time on each surface and holds the current prompt during a pause. **Spoken cues** reads the surface name aloud. **Try demo** shows the sequence without creating a saved brushing.

To capture motion with those prompts, connect a stopped Hum Electric HE1, choose the brushing hand, and tap **Record guided motion**. Wait for the ready message before starting the brush. The app records the scheduled surface with each motion sample while a prompt is active. It closes the motion stream at the two-minute goal or when the brush ends its session. You can also tap **Stop recording**. Use **Export latest motion recording** to replay the capture on the Mac with its recorded prompts. [Replay a guided iPhone capture](live-zones.md#replay-a-guided-iphone-capture)

To try local surface estimates, import a personal model built from observer-labeled HE1 trials and select the matching brushing hand. The **Record experimental estimate trial** button runs the model on the iPhone and saves the original motion with the model's votes and estimates. Timed prompts continue during the trial. [Train and import a model](labeled-trials.md#run-a-personal-surface-model-on-the-iphone) · [Audit the recorded decisions](labeled-trials.md#audit-the-iphones-recorded-surface-decisions)

### Check the handle angle during guided recording

Connect a stopped HE1, select **Surfaces** and your brushing hand, switch on **Show angle feedback**, then tap **Record guided motion**. Start the motor when recording is ready. The optional check runs locally without a personal model or a Colgate installation. It uses the [measured Android angle map](../ios/HumCoach/AngleMap.swift), independent of the personal estimate trial.

| Message under the timer | Interpretation |
| --- | --- |
| Collecting motion… | Waiting for 25 consecutive samples under the current prompt, about half a second. |
| Try a brushing motion | Rotation was too weak, too steady or too brief to evaluate. |
| Angle uncertain | No usable gravity reference, an untested tilt, or nearby reference angles disagreed. |
| Angle fits prompt | The handle tilt is compatible with the current prompt. [Several surfaces can fit](live-zones.md#compare-identical-motion-across-prompts). |
| Check angle | The measured tilt falls outside the compatible region. Check the prompt and brush position. |

The [angle check](../ios/HumCoach/AngleGuidance.swift) clears feedback on a pause, prompt change, missing tick, invalid packet or motion gap over 250 ms. A pause also hides the cue. The motor timer and spoken prompts keep their normal schedule. Recording still saves the original packets and prompts. Angle cues stay on screen only and award no coverage or extra seconds. Use **Export latest motion recording** before starting another trial if you want to keep the current one.

## Check a connected brush

With the brush stopped, open **Brush details → Refresh details**. Check the name and short suffix against the handle you connected. The app reads the firmware and hardware versions, then uses the advertised model to interpret the battery reply. A rechargeable hum electric reports its percentage and charging state. Supported replaceable-battery models report a battery category. When a scan omits the model code, the battery field stays unavailable.

Choose **Read sensor calibration** to see the sensitivity factors, matrix columns, and magnetometer offsets reported by a supported handle. These are the values supplied by the brush. Learning which mouth surface you're brushing requires a separate motion trial. [Calibration and motion evidence](clock-calibration.md#read-a-handles-motion-calibration)

For a positively identified hum electric (HE1) running normal firmware, **Set clock from this iPhone** sends this iPhone's current UTC time after confirmation. Use it when new recordings have the wrong date or time. The reply acknowledges the request. Compare a future brushing with its known start time to verify the result. [Clock packet and independent verification](clock-calibration.md#set-the-clock-on-one-brush)

## Record a motion trial

1. Connect a rechargeable Hum Electric HE1 with its motor stopped. Open **Brush details → Motion trial**, choose the brushing hand, and tap **Record motion**. The app checks normal firmware and reads the brush's current sensor scale factors.
2. When the screen says it is ready, start the brush using its own button. Use one tooth surface for the trial if you want to replay it against the archived model. Keep the iPhone app in the foreground.
3. Stop the brush, then tap **Stop recording → Export latest motion recording** to save the JSON in Files. Hum Coach retains the latest capture on the iPhone. Export it before starting another trial.

The capture preserves the original raw motion and motor notification bytes, phone receipt times, brush model, brushing hand, and brush-reported scale factors. The app stops the trial after three minutes or when its packet buffer fills. If the link drops, it keeps the samples already received and marks the stream stop as unconfirmed. The live replay on the Mac uses a surface label supplied by the person running the trial. [Replay an iPhone motion capture](live-zones.md#replay-an-iphone-motion-capture)

## Organize a family's history

1. Open **Family** from the coach or from **History** and add each person by name or nickname.
2. Connect one brush and check its name and short suffix. In **Family**, select a person under **Connected brush** while the motor is stopped.
3. Open **History** and use **Show brushings** to see all sessions, a person's sessions, or unassigned sessions. Use the **Person** control on a row to assign or correct it.

Multiple brushes can belong to one person. The coach uses the iPhone's local Bluetooth identifier and records the person selected when it first sees the motor start. Changing **Family → Connected brush → Person** affects future observations on this phone. It leaves Colgate accounts, recovered reports and earlier sessions unchanged. If the handle changes hands, check this setting before the next brushing. Use **Unassigned** when unsure. Only save older recordings you have permission to read, and assign each one after verifying who used the handle at the time.

## View recovered Colgate history

First recover the brushing rows from a completed computer backup of the iPhone that used Colgate Connect. In the Windows recovery app, select **Save report for iPhone** after recovery succeeds. From a Mac or Windows checkout, generate the same report from the recovered `iphone-brushings.jsonl`. Replace `private/` with a private folder outside the checkout and choose a new output filename. [Recover the Colgate database](ios-local-history.md#recover-brushing-history-from-one-backup)

```sh
python -m hum_local.ios_history_report private/iphone-brushings.jsonl private/colgate-for-iphone.json
```

Add `--roster private/family-roster.json` to include profile assignments you have verified for that export. Without a match, the report keeps the original profile ID and shows the person as **Unassigned**. [Verify profile links](ios-local-history.md#review-profile-links-before-assigning-history) · [Roster format](ios-local-history.md#combine-iphone-rows-with-local-brush-history)

1. Put the JSON report somewhere you can open with Files on the iPhone.
2. In Hum Coach, open **History → Recovered Colgate history → Import recovery report** and select the report.
3. Open the report and use **Show brushings** to choose **All**, a person from the report, or **Unassigned**. The summary and list both follow the same selection.

| Summary | How to read it |
| --- | --- |
| **Sessions** | All rows in the selection, including sessions with no date or surface data. |
| **Date range** | Earliest and latest valid recorded days. For each session the app prefers the assigned day, then the creation day, then the end day, without changing time zones. A single day appears once. **Unavailable** means no usable date. |
| **Sessions with surface measurements** | Sessions with at least one decoded effective surface time, including a recorded zero. Partial data counts. This number says nothing about how many surfaces the person brushed. |

Open a session to see the saved dates and measurements. Records with a time and explicit offset appear newest first, followed by other records in source order. The details convert `durationMs` to seconds when available and preserve the [separate reported duration](ios-local-history.md#what-a-real-backup-yielded). Under **Time by surface**, an explicit zero appears as **0 s** and missing values appear as **Missing**.

The report keeps the source export's name and SHA-256, and the source line and Realm row for each session. Both the Windows and iPhone tools work offline. A report can contain up to 25,000 rows and use up to 32 MiB. Re-importing a report from the same original export refreshes its saved copy, including any updated roster assignments. Keep the original `iphone-brushings.jsonl` and the report privately. Use **Export recovery report** to save the exact report through Files, separately from Hum Coach's regular history backup.

## Back up the iPhone coach's history

Choose **History → Export history backup** and save the JSON file in Files. It contains all family profiles, brush assignments, completed observations, and downloaded recordings available to this app, including their original bytes and any attached check-up scores. The export covers every person even when the list is filtered. The [backup format](../ios/HumCoach/PortableHistory.swift) excludes recovered reports, the latest motion recording and personal surface models. Before changing phones or removing the app, use **Export recovery report** for each report and [Export latest motion recording](#record-a-motion-trial) for the current capture. Keep the original [personal model JSON](labeled-trials.md#run-a-personal-surface-model-on-the-iphone) for reimport. Store all of these privately.

On Windows, open **History.cmd → Open source → Hum Coach iPhone backup**. Filter by person and select a row to see its timing source and recorded brush model when available. Use **Save original recording** to extract an original file, including recordings whose internal format is unfamiliar. The viewer checks every original frame's CRC and SHA-256. When a verified score is present, it shows the percentage and enables **View surface times**. An export notice indicates that some saved information was unavailable when or before the backup was made. [Windows history viewer](windows-quickstart.md)

This is the Hum Coach app's history. For historical sessions recorded by Colgate Connect, use the separate [iPhone backup recovery](ios-local-history.md).

The backup uses JSON version 1, with UTC epoch seconds and embedded original bytes. Newly saved originals include the optional `brush_model_code` byte when the connected brush advertised it. A scored recording also carries the original report in an optional `checkup` field. Older backups remain readable. For a family timeline CSV with these scores, run `python -m hum_local.timeline --iphone-coach PATH --archive-scores`. [Synthetic native export](../tests/fixtures/portable-iphone-history.json)

## Restore coach history on an iPhone

Disconnect the brush, open **History → Restore history backup**, and choose a Hum Coach JSON backup in Files. Review the session counts and any notices before choosing **Restore missing history**.

Hum Local for Android can back up its entire saved recording library or one original at a time in the same format. Restore that file to keep the recordings and their available scores. Use **Person** on a restored row to assign it. [Export a recording backup on Android](android-standalone-coach.md#move-a-recording-to-iphone-or-windows)

Restore adds missing people, observations, recordings, and scores. It can fill in a score for an existing recording and keeps names and session assignments you already changed on this phone, including sessions you explicitly left unassigned. Opening the same backup again skips entries already present. A new iPhone may assign a brush a different Bluetooth identifier. Connect each brush and check its person under **Family** before the first new brushing.

The app verifies the whole backup before writing. It prepares the combined history in a new location and switches to it only after the records are saved. The pre-restore files remain on the phone. Later observations and family edits go to the restored store. The app verifies and preserves unfamiliar original recordings so you can still export them.

## Save a stored brushing

Use a spare with disposable recordings only. The reader sends no erase command. The iPhone sequence still needs a physical trial. Skip reading valuable or unassigned queues. [Brush setup and history precautions](brush-setup.md)

With a connected brush and its motor stopped, open **History → Save a stored brushing** for one file or **Save queued brushings** to try successive recordings. The app checks the file length and CRC32 and saves each verified original before continuing. It closes the file session and disconnects when finished. The command sequence is limited to open, count, select, download, and close. [Classic file transfer](android-ble.md#file-transfer-for-he1-and-hb1)

**Save queued brushings** checks the pending count after each transfer. It stops at the initial reported count or sooner if the brush repeats a file, reports a different count, or stops responding. **Stop after current recording** lets the current transfer and its count check finish. Saved files stay in history if a later transfer fails. Starting the brush or putting the app in the background ends the connection. The [Windows HE1 transfer](android-ble.md#physical-he1-transfer-on-windows) repeated a file without a count between selections. Whether the iPhone's intervening count affects selection remains open.

Under **Saved from a brush**, a decoded Classic v2 row shows the brush's own timestamp and the motor-on time recorded in its activity flags. The app keeps other verified files with their original bytes available for analysis. Repeated bytes from the same brush count as one saved receipt. A locally timed observation and a downloaded recording can both describe the same brushing and remain visible in their named sections.

Use **Export original file** to save a copy for the desktop tools. The app suggests a `.brush` name for a decoded Classic file and `.bin` for an unfamiliar format. Original motion data can be inspected later. [Desktop archive and decoder](../README.md#read-stored-brushings)

## View a stored check-up

Score the original Hum Electric HE1 recording using Hum Local on Android or the offline Android lab. Export the score as JSON and copy it into Files on the iPhone. In **History → Saved from a brush**, find the matching original and choose **Import check-up JSON**. The app checks the original recording's fingerprint, timestamp and motor-on time against the report and recalculates the default coverage before attaching it. [Android scoring](android-standalone-coach.md#score-a-saved-recording) · [iPhone document picker](https://developer.apple.com/documentation/swiftui/view/fileimporter(ispresented:allowedcontenttypes:oncompletion:))

For several HE1 recordings, send a Hum Coach history backup to **Score Hum Electric phone backup** in Hum Local for Android, or score the backup on an Apple Silicon Mac using the offline emulator tool. Restore the scored copy on the iPhone to add the new check-ups in one step. [Score on Android](android-standalone-coach.md#score-a-phone-history-backup) · [Score on the Mac](android-offline-scorer.md#score-a-hum-coach-phone-backup-on-the-mac)

Choose **View check-up** to see the estimated percentage, both measured motor time and model-processed duration, and time and pass counts for all 16 surfaces. The report uses the original Android 2.27.0 model's default five-second goal per surface. The iPhone uses the imported result. The score follows the original recording in backups and inherits that recording's family assignment.

## Bluetooth and local data

The app scans for the normal device service `04000000-a1d0-4989-b640-cfb64e5c34e0` and switches to ready after Core Bluetooth confirms the motor-status subscription on `02000004-55d0-4989-b640-cfb64e5c34e0`. The Bluetooth manager starts when you ask to find a brush. Explicit detail requests use the versions characteristic and the existing parameters subscription. Each parameter write waits for both a confirmed Bluetooth write and a notification that matches its opcode and, where applicable, calibration selector. Motor notifications continue to reach the coach. An uncertain operation ends that connection so a late reply cannot complete a later request. The separately selected stored-brushing transfer uses the Files service, `06000000-a1d0-4989-b640-cfb64e5c34e0`. [Motor notification format](motor.md) · [Device command catalogue](device-communication.md)

The queue reader reuses the file-data notification subscription for successive downloads. Each original gets a fresh receive buffer, byte count, and deadline. The reader closes the previous data stream before sending another command. [Apple Core Bluetooth notification state](https://developer.apple.com/documentation/corebluetooth/cbcharacteristic/isnotifying)

Completed observations go to `brushings.json` in the app's Application Support directory. Each entry contains the local brush identifier, its displayed name, the host date when motor-on was first observed, elapsed motor time, and the optional family profile ID. Demo runs and interrupted observations do not enter the completed history. Downloaded files have separate receipts in `stored-brushings`, including a SHA-256, the queue count at selection time, and the complete CRC-bearing frame. The family names, current brush assignments, and assignments for saved recordings live in `family.json` on that iPhone.

## Run tests

Use a separate test simulator with no personal history. Choose its entry with `xcrun simctl list devices available`, then substitute its identifier for `SIMULATOR_ID`.

```sh
xcodebuild test -project ios/HumCoach.xcodeproj -scheme HumCoach \
  -destination 'platform=iOS Simulator,id=SIMULATOR_ID' \
  -parallel-testing-enabled NO CODE_SIGNING_ALLOWED=NO
```

### Repeat the recovered summary check

A local December 12 simulator experiment checked a private report against its expected people. The reusable [UI test](../ios/HumCoachUITests/CoachUITests.swift) uses invented expectations and [six synthetic records](../tools/verify_recovered_summary.py). From the root on a Mac with Xcode and an iOS Simulator runtime supporting iPhone 16 Pro, use [Python 3.11 or newer](../CONTRIBUTING.md#establish-a-baseline). Check the version first. The system `python3` on the test Mac was 3.9.6, so the test used `python3.14`.

```sh
python --version
python -B -S tools/verify_recovered_summary.py
```

The runner creates a new simulator, builds from source with `HUM_SUMMARY_FIXTURE`, installs only there and stages a saved report in that app's empty container. It requires one passing test and removes the simulator it created on exit. The standard test command above leaves this experiment out. The test opens the saved report, then checks the session count, date range and measured-session count for four people, **Unassigned** and **All**. The combined result must show six sessions from January 1 through February 1, 2026, three with measurements. A zero measurement counts. A missing date stays unavailable. An assigned day takes precedence over a different creation date.

On December 29, 2026 the new test passed on macOS 27.3 arm64, Python 3.14.8 and Xcode 27.3 with iOS 27.3 using the files committed in `5b05f58`. This checks the saved report view. It does not exercise the Files picker, backup decryption or a physical phone. The earlier real report and its expectations remain private.

### Earlier verification

**December 26, 2026 · angle feedback.** The changes based on `75f20c8` were tested with Xcode 27.3 on an isolated iOS 27.3 iPhone 16 Pro simulator. All 102 unit tests and four UI tests passed. With one more test for a reversed arrival clock, all 103 unit tests passed. An unsigned Release build also succeeded for the generic iPhone destination. The [angle tests](../ios/HumCoachTests/AngleGuidanceTests.swift) check computed poses against the Python filter, interruptions and the movement thresholds. Swift agreed with the desktop map on 28,800 surface and angle combinations including uncertain decisions. A separate comparison fed both implementations all seven [synthetic controls](live-zones.md#compare-identical-motion-across-prompts). The feedback state agreed after each of 18,000 packets.

A disposable simulator build with a simulated HE1 connection displayed **Check angle** on alternating gyro motion at zero tilt, **Try a brushing motion** when motion stopped and **Collecting motion…** during a data gap. It hid the cue during a motor pause, displayed **Angle fits prompt** after the handle tilt changed and cleared the cue when recording stopped. The saved version 2 capture retained all 350 original motion packets, four motor events and a confirmed stop. It contained no angle verdicts or scores. A physical trial with independently observed positions is still required to measure false credit and response delay.

Ninety-two unit tests and four UI tests passed with Xcode 27.2 on an isolated iOS 27.2 simulator. The native suite covers live timing, family history, export and restore, original recording integrity, battery layouts, motion calibration, motion-capture limits, and the UTC clock packet. Restore tests include a duplicate import, a conflicting observation, a failed activation, reopening the combined data, and recording a new session after restore. Check-up tests cover mismatched originals, incompatible model codes, repeat imports, and adding a score while preserving the recording's local family assignment. The UI tests exercise Timer, Garden, Surfaces, and family history filters. In the Surfaces practice, the prompt held at the inside of the upper front teeth during the simulated pause. The Garden test checks the paused pot, four completed blooms, and empty history after practice. Speech tests verify cue timing and cancellation without playing audio. Separate tests with simulated Bluetooth callbacks verify interleaved motor events, parameter reply and write confirmation arriving in either order, cancellation, and timeouts. An unsigned Release build succeeded for the generic iPhone destination. Physical iPhone audio playback and Bluetooth validation remain pending.

Surface estimate tests exercise valid and malformed model files, the Float32 feature comparisons, ties and vote thresholds, tick wrap, and interruption of a motion window. The trial tests cover motor pauses, stale data, prompt changes, and storage of separate models for two brush identifiers. Motion export tests also check the model fingerprint, exact indexes in the raw stream, and the distinction between an uncertain window and a trial without any complete windows.

A separate simulator trial imported the Python model through Files and used simulated brush notifications. It showed an estimate during motion, cleared it during a gap and a motor pause, and showed uncertainty after an ambiguous window. It saved 350 motion packets and four motor events with a confirmed stop. The imported model reopened after relaunch with its original bytes and remained available only for the selected simulated brush.

A later simulator trial exported the recording through Files and confirmed that the exported JSON matched the app's saved bytes. Its six completed estimate windows included three explicit abstentions. Each window's source packet indexes and votes matched an independent reconstruction from the original 350 motion packets and four motor notifications.

Recovered history tests cover original date strings, typed profile IDs, refresh of a report from the same source, and recovery from an unreadable report alongside a valid one. The Swift reader on the Mac imported and reopened a Python-generated report of 25,000 sessions without changing a byte. The converter rejected an additional row before publishing an output file.

A separate iPhone simulator trial imported a five-row Python report through Files, relaunched Hum Coach, and reopened the saved report. It confirmed the person and unassigned filters and the order of records with explicit offsets, tied times, a calendar day, and an unknown offset. The copy saved back through Files matched the bytes of the original report.

A separate December 12, 2026 manual simulator trial of the summaries added in `8e57a98` and `788adbb` used a report from the [real Finder backup](ios-local-history.md#what-a-real-backup-yielded). The report was loaded through the app's import code into the simulator's storage. The Files picker did not show this particular file. The stored bytes matched the source, and the displayed totals, dates and measurement counts matched the report for each person, **All** and **Unassigned**. Session details showed individual surface times. This verifies the report view in the simulator. The ordinary family filter tests exercise a different history view. The [separate summary check](#repeat-the-recovered-summary-check) now covers this one with invented records. The real-data trial did not test a physical iPhone or end-to-end selection through Files.

Eight queue tests exercise the command sequence and stop conditions with a synthetic transport. These include three distinct recordings, a repeated selection, a changed pending count, a stop during transfer, and failures during receipt saving, file transfer or confirmation. They check that each verified original is saved before the next count request and stays saved when a later read fails. In a separate simulator run with a synthetic Bluetooth connection, the History screen saved all three fixture files and reopened them after relaunch. A second run selected **Stop after current recording**, kept the first file, and finished without selecting the next one.

Separate simulator motion trials used a synthetic connection. A completed trial saved 50 exact motion packets and four motor events with a confirmed stop. The export opened the native Files picker. An interrupted trial retained 25 packets and three motor events, marked the stop as unconfirmed, and still offered export. A guided trial reached the second surface, saved automatically when the simulated motor session ended, and exported a recording whose 539 labeled packets the replay converter accepted.

A separate simulator trial used the native Files picker with two invented reports. The app rejected the report for a different recording and displayed the matching Bluetooth fixture's 15% check-up, 16 seconds of motor-on time, and 15.5 seconds of model-processed time. A round trip through the Swift backup encoder and the packaged Windows viewer kept the matching original and all 16 surface rows.
