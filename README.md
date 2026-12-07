# hum-local

Local Bluetooth tools for the Colgate hum electric and battery handles. A laptop can listen for a handle, time brushing from motor notifications, give a child timed quadrant prompts, and capture motion samples. The history tools cover the two storage protocols found in Colgate Connect for Android. The software runs without a Colgate account.

**Save your data before December 11, 2026.** The tested Colgate Connect email export contains shared-account and profile details. It omits brushing sessions. Save important check-up screens from the app and check Apple Health for any intervals already shared there. In an offline emulator test, Android 2.27.0 cleared its app data when the retirement screen was closed. The separate camera-based hum kids app has its own export path. [Save check-up screens](docs/save-checkup-screens.md) · [Retirement and export details](docs/retirement.md) · [Android test](docs/android-retirement-test.md) · [Colgate's US notice](https://shop.colgate.com/pages/colgate-connect-retirement)

To preserve existing iPhone brushing history, start with a completed computer backup. The [MacBook handoff](docs/ios-mac-handoff.md) covers Finder, recovery, and other sources. [Windows backup recovery](docs/ios-local-history.md#run-recovery-in-windows) · [Project findings and cross-platform handoff](docs/project-handoff.md)

## Try the local coach

The native **Hum Coach** prototype for iPhone uses the same motor notifications and timed prompts, with a Garden activity and optional spoken cues. It includes an offline demo, local family profiles, and a history that can be filtered by person. A connected brush can report battery and firmware details, and a supported hum electric can have its clock set explicitly. The app can attempt one or several Classic recordings directly from a connected brush, import check-ups scored on Android, and restore both from a portable backup. [Run the iPhone prototype](docs/iphone-coach.md)

Hum Coach can also open reports made from a recovered Colgate iPhone database. Recovered records keep their original date fields, available surface times, and any profile assignments you verified. [Bring recovered Colgate history to your iPhone](docs/iphone-coach.md#view-recovered-colgate-history)

On iPhone, **Surfaces** gives 16 timed cues and can record the displayed prompts with the original motion from a supported Hum Electric HE1. A shorter single-surface capture is available in **Brush details → Motion trial**. The Mac emulator tool replays either file using the archived model. For a separate experiment, use observer-labeled recordings to train a personal model and run its surface estimates directly on the iPhone. [Capture and replay guided motion](docs/live-zones.md#replay-a-guided-iphone-capture) · [Train and import a personal model](docs/labeled-trials.md#run-a-personal-surface-model-on-the-iphone)

On ARM64 Android 15 or later, **Hum Local** can save one Classic brushing or try successive queued recordings from a selected Hum Electric HE1. Import the model from a local Colgate Connect 2.27.0 XAPK to use the two-minute coach or score Classic recordings. The app can back up its saved recording library or add check-ups to identified Hum Electric recordings in an iPhone history backup. Both files can be opened on iPhone and Windows. [Android preview download](https://github.com/qayshp/hum-local/releases/tag/android-v0.1.0-preview.1) · [Android setup and verification](docs/android-standalone-coach.md)

On an Apple Silicon Mac, the offline emulator tool can add those same check-ups to a Hum Coach iPhone backup. It reads the model from the local XAPK and writes a scored backup that the iPhone can restore. [Score an iPhone backup on the Mac](docs/android-offline-scorer.md#score-a-hum-coach-phone-backup-on-the-mac)

On Windows, the portable ZIP includes the coach, history viewer, and iPhone backup recovery app with their runtimes. Extract the ZIP and open **Coach demo.cmd** to try it without a brush. [Windows downloads](https://github.com/qayshp/hum-local/releases) · [Windows quick start](docs/windows-quickstart.md)

Install Python 3.11 or newer and run these from the checkout. A Python virtual environment keeps the Bluetooth dependency local to the project.

```sh
python -m pip install .
python -m hum_local demo
python -m hum_local scan --seconds 15
```

Open the desktop coach with `python -m hum_local.coach`. Choose a nearby brush, select **Connect**, and wait for **Ready** before starting the brush. The highlighted area changes every 30 seconds of observed motor time. The progress bar shows the two-minute goal, and the timer pauses when a motor-off notification arrives. The window stays connected while open so a child can finish a session or start another one. Select **Disconnect** to switch handles. Use `python -m hum_local.coach --demo` to play the same two-minute routine in 15 seconds. The window uses Tk, included in the standard Windows Python installer.

For a garden activity, run `python -m hum_local.coach --garden` and connect through the same brush chooser. One of four flowers grows during each 30-second brushing prompt. The garden pauses when the motor stops and starts fresh for the next session. Flowers reward observed motor time only. Use `python -m hum_local.coach --garden --demo` to try it before connecting a brush.

In either Windows view, check **Spoken cues** to hear which area to brush and when you reach two minutes. The voice runs offline and follows the same timer as the screen. Try `python -m hum_local.coach --demo --speak` to hear the full routine without connecting a brush.

Run `python -m hum_local.coach --archive captures` to save the observations into one private folder per handle. The chooser assigns a stable folder alias from that computer's Bluetooth identifier. Use these aliases in the optional family roster below. An explicit handle and alias also work with `python -m hum_local.coach --identifier BRUSH_ID --profile blue --archive captures`.

The demo replays synthetic motor notifications through the same coach used with a brush. For a live check, close Colgate Connect, bring **one known handle** within range and wake it. Replace `BRUSH_ID` with its identifier from the scan. Windows and Linux typically return a Bluetooth address. macOS uses a local device UUID.

```sh
python -m hum_local inspect BRUSH_ID
python -m hum_local info BRUSH_ID
python -m hum_local count BRUSH_ID
python -m hum_local observe BRUSH_ID --profile blue --out blue-session.jsonl --seconds 150
```

Start and stop the motor with the physical button during the observation. The terminal shows start, pause, quadrant prompt and end events as they become available. The JSON lines file records the original packets and local timestamps. Use a different alias and output file for each handle or trial. A lost connection marks the observation as interrupted. A timer that starts mid-brushing captures only the observed portion. The prompts reflect elapsed motor time. Measured mouth-zone guidance still requires validation against a handle and the original app.

To record raw accelerometer, gyroscope and magnetometer counts for that comparison, use a short IMU capture and select the hand used to brush. This command subscribes to notifications and enables the handle's normal sensor stream for the requested duration. It requests stream shutdown before disconnecting when the connection remains available.

```sh
python -m hum_local imu BRUSH_ID --hand right --profile blue --seconds 15 --out blue-imu.jsonl
```

Add `--with-scales` to save sensitivity-scaled axes or `--with-calibration` to also read the HE1/HB1 magnetometer matrix and offsets. Both preserve the raw counts. Use `python -m hum_local calibration BRUSH_ID` to read the coefficients without starting the motor or stream. To set one brush's clock for future sessions, use `python -m hum_local sync-clock BRUSH_ID`. It sends the computer's UTC time and reports the brush's acknowledgment. [Clock and sensor calibration](docs/clock-calibration.md) · [Live zone scoring and inputs](docs/live-zones.md)

The desktop coach can collect observer-confirmed motion for an adult calibration trial. The project can then learn from those recordings and print experimental surface estimates during replay or a live Bluetooth stream. In public electric-brush recordings, a correction based on the sensor mounting diagrams raised cross-study exact-surface balanced accuracy from 0.42% to 36.88%. A separate within-study test reached 45.96% using three earlier labeled sessions from the same person. Collect samples on the intended handle and evaluate on separate brushings before interpreting its estimates. [Calibration and live trial instructions](docs/labeled-trials.md) · [Independent tests](docs/independent-zones.md)

The archived Android HE1 model also runs in the offline lab. It accepts motion packets with a prompted zone and emits successive correctness and quality updates. On an invented stationary stream, the model still awarded prompt credit while reporting underspeed. [Live replay and controls](docs/live-zones.md#replay-the-archived-live-model)

The same Android lab can connect to a marked synthetic brush over Bluetooth and show coaching cues as it receives motion. It supports a short single-area test and a two-minute, 16-area guided session. The timer follows observed motor-on time. Movement feedback also requires fresh motion samples. [Android Bluetooth coaching lab](docs/android-bluetooth-coach.md)

The live evaluator can compare when to report or withhold a zone estimate and count false credit in deliberate wrong-surface trials. For saved Classic recordings there is a separate evaluator. It checks the observer labels against each original file and measures the estimate on whole held-out brushings. [Feedback evaluation](docs/labeled-trials.md#test-when-to-withhold-feedback) · [Stored Classic calibration and evaluation](docs/stored-calibration.md)

## Check brush status

Use your private family roster to check firmware, hardware, available battery readings, and pending brushings for nearby handles.

```sh
python -m hum_local.family_status private/family-roster.json --seconds 20
```

The command connects to matching handles one at a time. Its report uses your roster aliases and gives only a count for unassigned devices. Use an optional `bluetooth_id` from a scan on the same computer or the `hum-…` capture folder alias generated by the coach. [Roster example and status meanings](docs/bluetooth.md#check-a-family-roster)

## Read stored brushings

`count` uses the file service if present, otherwise it reads the older record-count characteristic. On hum electric and hum battery, the file-service count selects the classic brushing file type. Run an initial history trial with a disposable brushing **after saving the account export**. The first-file reader omits the app's separate erase command. A before-and-after trial can check how a particular firmware treats the earlier selection and read.

```sh
python -m hum_local count BRUSH_ID
python -m hum_local peek BRUSH_ID --out first.brush
python -m hum_local.stored_file first.brush
python -m hum_local count BRUSH_ID
```

For a repeatability trial, use a handle with exactly one disposable test brushing and run `python -m hum_local.history_probe BRUSH_ID --out-dir private/test-brushing`. The command takes three connections, checks the count before each selection and again after the second read, and saves each CRC-verified file before reconnecting. Its report includes the three counts and both SHA-256 values. A full backlog import needs a verified way to move to the next record after a successful local save. [History trial and limitations](docs/android-ble.md#checking-whether-a-read-keeps-the-record)

To check both live timing and the stored file from the same new brushing, run `python -m hum_local.hardware_trial BRUSH_ID --out-dir private/spare-trial` on an initially empty spare handle. Start the brush only after the ready message. Add `--motion-hand right` or `--motion-hand left` to check whether the handle also sends raw motion during the session and still queues a Classic file. [One-brushing hardware check](docs/hardware-trial.md)

`python -m hum_local.stored_alignment` compares the live motor pauses with the internal pauses in that trial's Classic file under stated timing allowances. Use its report to review whether a common offset is plausible before aligning observer labels. [Compare the two recordings](docs/stored-calibration.md#compare-internal-pauses-before-choosing-label-offsets)

The follow-up `history_probe --check-next` compares two select-and-read operations in a single open session across fresh connections. It uses exactly two disposable records to check whether the handle can expose more than one record without erasing either. [Two-record trial](docs/android-ble.md#checking-whether-selection-can-reach-a-second-record)

Use `python -m hum_local.history_archive capture BRUSH_ID private/brush.sqlite3` to keep a durable archive of captured files. It saves the selected recording before closing the file transfer and keeps a receipt per read. `inspect --export-to` exports all receipts, and `export` saves one receipt's original bytes. In Windows, open the archive and use **Save original recording** for the same single-file export. [Archive usage and disposable erase trial](docs/android-ble.md#keep-a-durable-archive)

For development, the virtual Bluetooth lab runs the timed coach, optional 50 Hz motion capture, and two Classic file downloads through a Linux BlueZ connection to a synthetic brush. [Reproduce the lab](docs/bluetooth-lab.md)

The `capture-queue` command can try successive selections in the same session, stop at repeated bytes, and save each CRC-verified file before moving on. It sends no erase request. Simulated tests passed, and a disposable hardware trial is still needed to see whether a family handle advances through its queue this way. [Successive selections and count checks](docs/android-ble.md#save-successive-selections-without-sending-erase)

If `inspect` shows service 05 and **no** file-command characteristic on service 06, use `python -m hum_local peek-legacy BRUSH_ID --out first.legacy.json`. The legacy reader checks the record header and count again after reading, and saves each sample's motor flag, raw zone word and primary zone. That provides per-zone motor-on time when this format is present. All three tested hum electric handles exposed the Classic file service on 06.

## Keep a family timeline

Open `History.cmd` from the Windows bundle to view local captures saved by the coach. From a checkout, open the same viewer with `python -m hum_local.history_viewer`. It works offline without a brush connection.

- **Open source** shows one source. Use **Add source** to view it alongside sources already open. You can combine Hum Local CSVs, capture folders, saved brushing or check-up archives, Hum Coach backups, recovered Colgate iPhone history, Apple Health exports, Apple Watch stores, and Android history.
- **Source lists** saves and reopens the selection of files and the active roster. Keep the source files with the list. Each session keeps the link to its original file, so you can still export recordings and screenshots from the combined view.
- **Weekly recaps…** opens saved Colgate results emails and shows the reported average coverage, duration and brushing frequency for each period. It also opens or saves a weekly recap CSV. [Recover weekly email summaries](docs/export-fields.md#recover-weekly-summaries-from-email)

Filter by person, handle, or source. Select a session to see its saved timestamp and where its duration and coverage came from. Rows without a person or handle ID show as **Unassigned**. Choose **Use roster** to apply a private roster to local captures, archives, or saved iPhone and Android history. Use `--collection FILE`, `--report FILE`, `--captures DIR` or `--archive FILE` to choose what to open at startup. [Windows quick start](docs/windows-quickstart.md) · [iPhone database recovery](docs/ios-local-history.md)

Choose **View surface times** on a session with decoded area measurements from an iPhone Realm export, Android history, or a legacy brush capture. The table shows recorded time by surface and includes saved goals and pass counts when available. A dash represents a missing measurement. An explicit zero appears as **0 s**.

Create one folder per handle alias in a private directory, for example `captures/blue` and `captures/green`. Save each handle's `.brush` and `.legacy.json` files there, along with `observe` logs whose `--profile` matches the folder name. To generate the family CSV, run

```sh
python -m hum_local.timeline captures > family-history.csv
```

The CSV keeps the start time, active seconds, alias, original filename and source of each observation. Within each alias, identical device files or observation logs count once. Repeated legacy peeks also count once when the queue grows and the saved session content matches. A live observation and a separately saved device file can describe the same brushing. They appear as separate source rows for comparison.

Use `python -m hum_local.timeline --archive private/brush.sqlite3` to include recordings directly from a saved archive. Repeat `--archive` for other handles. The reader checks each receipt's SHA-256 digest and decodes the stored timestamp and active duration. An unsupported file with valid framing and CRC appears with the reason its measurements are unavailable. The output identifies the source file and, for a database row, its receipt number. It uses the same handle alias as the coach's brush chooser on the computer that made the capture. Repeated copies of the same bytes under that alias count once, including copies present in the captures folder.

For a Hum Electric HE1 archive, run the offline Android scorer on the saved recordings to add default coverage to those same rows. The Windows viewer can then show the percentage and per-surface times. The original brush timestamp and motor-on time stay available beside the model's processed duration. [Score a saved brush archive](docs/android-offline-scorer.md#add-coverage-to-a-family-archive)

If a person has used multiple handles, give each physical handle its own capture folder and map both to the same person in a private roster. For example, a `private/family-roster.json` file could contain the following entries.

```json
{"people": [
  {"id": "person-a", "handles": [{"id": "blue"}, {"id": "blue-replacement"}]},
  {"id": "person-b", "handles": [{"id": "green"}]}
]}
```

Run `python -m hum_local.timeline captures --roster private/family-roster.json > family-history.csv` to add the person to each row. Each handle ID matches its folder name and the `--profile` used when recording. A reserved handle ID can stay in the roster until its first capture.

Add `--android-room private/com.kolibree.sdkws.db` or `--android-room private/brushings.jsonl` to include Colgate's cached Android sessions with local captures. The CSV preserves app duration, available processed coverage, and the source of each row. [Android Room in the family timeline](docs/timeline-android-room.md)

Add `--apple-health PERSON private/apple-health.zip` to include toothbrushing events from an original Apple Health export. Previously extracted CSV and JSON Lines files also work. The timeline keeps the elapsed time and source app alongside the records from the brush. [Apple Health in the family timeline](docs/timeline-apple-health.md)

Open **iPhone Recovery.cmd** in the Windows recovery bundle or use `python -m hum_local.ios_recover BACKUP NEW_FOLDER` with the pinned Realm reader. Either route recovers private brushing rows and profile evidence from a completed iPhone backup. Add `--ios-realm private/iphone-history/iphone-brushings.jsonl` to the timeline to include the recovered sessions. The timeline preserves the database's date fields, duration if available, and coverage status. Review the private profile report before assigning sessions. [Windows recovery bundle](docs/ios-local-history.md#run-recovery-in-windows) · [Command-line recovery](docs/ios-local-history.md#recover-brushing-history-from-one-backup) · [Review profile links](docs/ios-local-history.md#review-profile-links-before-assigning-history)

Add `--watch-coredata private/watch-store.sqlite` to include an owner-supplied Apple Watch database. The reader preserves saved dates and measures the elapsed interval between creation and end dates when both are available. Export to JSON Lines to preserve the original binary payload for further analysis. [Apple Watch store recovery](docs/ios-local-history.md#read-a-saved-watch-store)

Add `--checkups private/colgate-checkups.sqlite3` to include saved Colgate check-up screens. In the desktop viewer, use **Record check-up** to add the displayed date, duration and coverage alongside the original screenshots. Open the check-up archive to see the saved rows and retrieve their images. [Capture and save the check-ups](docs/save-checkup-screens.md)

## Recover surface times

For a `.legacy.json` record, or a single app session containing Colgate's 16-zone `processed_data`, the following command produces one CSV row per surface. A bare processed object and a session with `processed_data` as either JSON text or an object are supported.

```sh
python -m hum_local.surfaces private/session.json > private/surfaces.csv
```

For app-processed data the CSV preserves time recorded in each area, the expected time saved by the app, and the number of passes. An explicit empty pass list yields zero. A missing surface has blank measurements. For a legacy capture, the tool reports motor-on time assigned to each primary zone. Unassigned time belongs to no zone. The raw Classic file from `peek` has motion features and requires classification before it can produce these results.

For a version-1 processed session with all 16 zones, add `--checkup` to calculate whole-mouth and per-zone percentages using the Android library's default five-second goal. The example below runs on the included [synthetic session](tests/fixtures/native-processed-v1.json) and returns 8% overall. The stock app can select a different goal. Preserve its original score if it appears in your data. [Native score and 28 reference trials](docs/native-coverage.md)

A saved Classic v2 file from a Hum Electric (HE1) can also be processed with the original 2.27.0 model in a disposable offline ARM64 Android emulator. The tool uses your local app archive and writes the default check-up and per-zone passes to JSON. [Run the offline scorer](docs/android-offline-scorer.md)

```sh
python -m hum_local.surfaces tests/fixtures/native-processed-v1.json --checkup
```

The Colgate Connect email delivered a PDF with account and profile details. It contained no brushing sessions or surface data in the tested account. Keep your PDF in a private location. [What the export evidence establishes](docs/export-fields.md)

If you already have a copy of the Android app's Room database, `python -m hum_local.android_room private/com.kolibree.sdkws.db private/brushings.jsonl` saves its brushing rows, including any processed coverage. Extract a single row with `--row ID` when you want an input for the surface reader. [Android database recovery](docs/export-fields.md#recover-rows-from-a-saved-android-database)

The iPhone app has a Realm-backed brushing model. The backup inspector can locate and copy database candidates from a completed iPhone backup. For an encrypted backup, install the optional `ios-backup` extra and run `python -m hum_local.ios_backup BACKUP --encrypted`. Enter the existing backup password in the local terminal when prompted. The Realm reader can inspect and export the `KLBrushing` table from a selected copy. The database copy and export have been verified with synthetic data. Recovery from a real iPhone backup remains unverified. [iPhone history recovery](docs/ios-local-history.md)

## Research and verification

- [Review a saved iPhone or Android Bluetooth trace and recover captured brushing files](docs/att-trace.md)
- [Air interface, advertising and hardware test](docs/bluetooth.md)
- [Verified Android release inventory and reproduction commands](docs/android-releases.md)
- [Android GATT commands and model-specific driver evidence](docs/android-ble.md)
- [Motor state and the local coach](docs/motor.md)
- [Independent brush-motion benchmark and held-out accuracy](docs/independent-zones.md)
- [Label and evaluate an adult trial on a real Hum](docs/labeled-trials.md)
- [Legacy record structure and primary zones](docs/legacy-history.md)
- [Stored file formats and native decoder evidence](docs/stored-files.md)
- [Recover a duration timeline from Apple Health](docs/apple-health.md)
- [Colgate Connect iPhone release history, Bluetooth, games and other features](docs/ios-release-history.md)
- [Detailed inspection of the three latest iPhone releases](docs/ios.md)

The Windows ARM64 client connected to three family hum electric handles. All three reported firmware 2.0.18 and hardware 3.2. The client read their names, distinct serials, battery state, sensor sensitivities and pending Classic brushing counts over BLE. The counts were stable on a second connection. [Hardware observations and information reads](docs/bluetooth.md)

The Android study covers releases from 1.16.0 through 2.27.0. The feature matrix links each finding to a signed package, including the versions on either side of the pirate game's removal. The independent Classic decoder matched the Android ARM64 parser on timestamps, motion values and active timing in synthetic records. The Tk coach completed its two-minute routine in an accelerated Windows demo. A complete history transfer and live zone comparison on a family brush are pending. [Archive inventory](docs/android-archive-inventory.md) · [Feature matrix](docs/android-feature-matrix.md) · [Go! Pirate and its downloaded assets](docs/android-games.md) · [Device communication catalogue](docs/device-communication.md)

Run `python -m unittest discover -s tests -v` in the checkout after installing the package. Keep family exports, radio identifiers, app binaries and real captures outside Git. The tests use invented data.
