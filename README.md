# hum-local

Use a Colgate hum toothbrush without a Colgate account, recover history from saved files, and experiment with local Bluetooth coaching. This is an independent project for Bluetooth hum handles. The separate camera-based hum kids tracking system is outside its scope.

**Colgate's US support and account deadline passed on December 11, 2026.** Colgate confirms the handle still works as a standalone powered toothbrush. Use its own button. Plan without sign-in or cloud sync. The exact server shutdown time and remaining records are unknown. [Colgate's US notice](https://shop.colgate.com/pages/colgate-connect-retirement) · [What changed at retirement](docs/retirement.md)

**If history matters, preserve existing backups before opening or changing the app.** Dismissing the retirement screen cleared local app data in an [offline Android 2.27.0 emulator](docs/android-retirement-test.md). The [iPhone 2.20.0 executable](docs/ios-features.md#retirement-and-retrieving-history) references a wipe routine whose runtime effect remains unknown. The personal-data PDFs tested contained no individual brushings.

## Start here

| I want to… | What to do now |
| --- | --- |
| Use a brush for the first time | [Power up a new handle](docs/brush-setup.md#brand-new-or-never-set-up). For a rechargeable HE1, [add it to Family Coach](docs/brush-setup.md#add-a-brush-to-family-coach) in current desktop source. Firmware initialization and a correctly dated first offline recording remain unverified. |
| Change app, phone or user | [Reconnect your own brush](docs/brush-setup.md#same-person-different-app-or-phone) or [start fresh for a different person](docs/brush-setup.md#previously-used-by-someone-else). Local assignments leave the firmware owner unchanged. Keep older users' files separate. |
| Recover old sessions | [Choose a recovery source](docs/retirement.md#recover-history-from-what-you-have). An encrypted iPhone backup yielded real sessions with dates, durations, profile links and surface times. Your results depend on the surviving data. [Mac](docs/ios-mac-handoff.md) · [Windows](docs/ios-local-history.md#run-recovery-in-windows) · [Android](docs/export-fields.md#recover-rows-from-a-saved-android-database) |
| Check battery, firmware version or pending count | [Scan and read details](docs/brush-setup.md#check-the-connection). Windows read these on [four Hum Electric HE1 handles](docs/bluetooth.md#four-he1-handles-on-windows). We preserved [two HE1 update packages and an older Connect M1 application](docs/firmware.md#how-the-investigation-unfolded). Reading the installed program remains unverified. Pending files represent only the current queue. |
| Try timed prompts or view saved history | Start with a [demo](#try-the-local-coach) or the [family timeline](#keep-a-family-timeline). Timed prompts indicate where to brush next. [Surface measurements](#recover-surface-times) require separate data. |
| Check my angle during guided brushing | On a Hum Electric HE1, try [desktop angle practice](docs/windows-quickstart.md#try-live-angle-guidance) or [iPhone angle feedback](docs/iphone-coach.md#check-the-handle-angle-during-guided-recording) from current source. [See all 16 angle maps](docs/angle-map.md). |

**Leave valuable recordings on the brush for now.** Windows [saved one recording from a queue of four](docs/android-ble.md#physical-he1-transfer-on-windows). Reliable [backlog retrieval](#read-stored-brushings), a full live coaching session and surface accuracy still need physical tests. [Findings and roadmap](docs/project-handoff.md#roadmap)

### Continue development or research

1. Check [current status, releases and verification](docs/project-handoff.md) and the [issue roadmap](docs/project-handoff.md#roadmap). The [experiment inventory](docs/experiment-inventory.md) maps research branches and local prototypes to reusable examples on `main`.
2. Use [Contributing](CONTRIBUTING.md) for the source map, a no-device baseline, platform checks and data boundaries. [AGENTS.md](AGENTS.md) gives coding agents the short version.
3. For Colgate Connect archives, games, account history or firmware, use the [preservation handoff](docs/preservation-handoff.md). For encrypted copies and restore checks, see [research backups](docs/research-backup.md). The detailed [references](#research-and-verification) are organized by topic.
4. Try the [offline prototypes](docs/shared-history.md#try-the-prototypes), [encrypted SQLite recovery](docs/encrypted-history.md#mac-to-windows-recovery) and [two-client sync lab](docs/sync-lab.md) with a [Mac to Windows trial](docs/sync-process.md#first-mac-to-windows-exchange). The [restricted viewer](docs/scoped-dashboard.md) and [replacement computer](docs/sync-transfer.md) experiments use separate synthetic households. The [local HTTP trial](docs/sync-http.md) uses invented records. Current apps still exchange files manually.

Working with several AI sessions? [Two searches for game files](docs/parallel-ai-investigations.md) shows how to divide the work. [Three firmware investigations](docs/parallel-ai-firmware.md) compares the contributions of Claude, DeepSeek and Codex, including corrections and a repeatable exercise.

## Try the local coach

| Platform | What you can try | Evidence and requirements |
| --- | --- | --- |
| [Windows preview 2](https://github.com/qayshp/hum-local/releases/tag/v0.1.0-preview.2) | Extract the ZIP and start **Coach demo.cmd**, **Garden demo.cmd**, **History.cmd** or **iPhone Recovery.cmd**. | ARM64 and x64 packages include their runtimes. [Windows quick start](docs/windows-quickstart.md) |
| [Hum Coach for iPhone](docs/iphone-coach.md) | **Try demo**, timed prompts, Garden, spoken cues, family profiles and [recovered history](docs/iphone-coach.md#view-recovered-colgate-history) with per-person dates and counts. | Build from source with Xcode for iOS 17 or later. The interface and a recovered report were tested in the simulator. Bluetooth needs a physical phone. |
| [Hum Local Android preview](https://github.com/qayshp/hum-local/releases/tag/android-v0.1.0-preview.1) | Find HE1 handles and try saving Classic recordings. To coach or score, import your verified Connect 2.27.0 XAPK locally. | ARM64 Android 15 or later. The preview passed package checks. Earlier builds ran in an emulator. [Android instructions and results](docs/android-standalone-coach.md) |
| [Python desktop](#python-quick-start) | Try the terminal demo or desktop coach, scan for a brush and open the history viewer. | Python 3.11 or newer. The graphical tools also require Tk. |

To add model estimates to supported HE1 recordings in a Hum Coach backup, use [Android](docs/android-standalone-coach.md#score-a-phone-history-backup) or the [Apple Silicon Mac emulator](docs/android-offline-scorer.md#score-a-hum-coach-phone-backup-on-the-mac). This works on saved recordings. A [recovered Colgate report](docs/iphone-coach.md#view-recovered-colgate-history) has a different format and keeps its original measurements.

### Python quick start

Run from this checkout in a Python 3.11+ virtual environment. In these guides, `private/`, `captures/` and sample output names stand for paths in a private, unsynced directory outside the checkout. Substitute your own paths before collecting or processing real data. The demo uses invented motor notifications and needs no brush.

```sh
python -m pip install .
python -m hum_local demo
```

For Bluetooth, follow [the setup guide](docs/brush-setup.md) first. Run `python -m hum_local scan --seconds 20` to list nearby advertising brushes. Only connect to a handle you can identify.

For a family, use `python -m hum_local.coach --family private/family` and select **Add brush…** for each new HE1. Assign a local person before coaching. Keep using that folder for [family history](docs/brush-setup.md#add-a-brush-to-family-coach). The coach rechecks the serial on each connection. Windows preview 2 predates this option.

Open the desktop coach with `python -m hum_local.coach`. Choose a nearby brush, select **Connect**, and wait for **Ready** before starting the brush. The highlighted area changes every 30 seconds of observed motor time. The progress bar shows the two-minute goal, and the timer pauses when a motor-off notification arrives. The window stays connected while open so a child can finish a session or start another one. Select **Disconnect** to switch handles. Use `python -m hum_local.coach --demo` to play the same two-minute routine in 15 seconds. The window uses Tk, included in the standard Windows Python installer.

For a garden activity, run `python -m hum_local.coach --garden` and connect through the same brush chooser. One of four flowers grows during each 30-second brushing prompt. The garden pauses when the motor stops and starts fresh for the next session. Flowers reward observed motor time only. Use `python -m hum_local.coach --garden --demo` to try it before connecting a brush.

In either Windows view, check **Spoken cues** to hear which area to brush and when you reach two minutes. The voice runs offline and follows the same timer as the screen. Try `python -m hum_local.coach --demo --speak` to hear the full routine without connecting a brush.

Run `python -m hum_local.coach --archive captures` to save the observations into one private folder per handle. The chooser generates a folder alias from that computer's Bluetooth identifier. Recheck assignments on a different computer. If the brush changes users, [choose a fresh alias](docs/brush-setup.md#keep-two-users-history-separate) to avoid relabeling earlier sessions. An explicit handle and alias also work with `python -m hum_local.coach --identifier BRUSH_ID --profile blue --archive captures`.

### Observe a live session

For a live check, keep other apps disconnected, bring **one known handle** within range and wake it. Replace `BRUSH_ID` with its identifier from the scan. Windows and Linux typically return a Bluetooth address. macOS uses a local device UUID.

```sh
python -m hum_local inspect BRUSH_ID
python -m hum_local info BRUSH_ID
python -m hum_local count BRUSH_ID
python -m hum_local observe BRUSH_ID --profile blue --out blue-session.jsonl --seconds 150
```

Start and stop the motor with the physical button during the observation. The terminal shows start, pause, quadrant prompt and end events as they become available. The JSON lines file records the original packets and local timestamps. Use a different alias and output file for each handle or trial. A lost connection marks the observation as interrupted. A timer that starts mid-brushing captures only the observed portion. The prompts reflect elapsed motor time. A physical timing comparison with a stopwatch is still pending.

### Motion and scoring experiments

On iPhone, **Surfaces** gives 16 timed cues. A supported HE1 can supply motion for a guided trial or a shorter capture in **Brush details → Motion trial**. The Mac emulator tool can replay either file using the archived model. [Capture and replay guided motion](docs/live-zones.md#replay-a-guided-iphone-capture) · [Train and import a personal model](docs/labeled-trials.md#run-a-personal-surface-model-on-the-iphone)

To record raw accelerometer, gyroscope and magnetometer counts from a computer, use a short IMU capture and select the hand used to brush. This command subscribes to notifications and enables the handle's normal sensor stream for the requested duration. It requests stream shutdown before disconnecting when the connection remains available.

```sh
python -m hum_local imu BRUSH_ID --hand right --profile blue --seconds 15 --out blue-imu.jsonl
```

Add `--with-scales` to save sensitivity-scaled axes or `--with-calibration` to also read the HE1/HB1 magnetometer matrix and offsets. Both preserve the raw counts. Use `python -m hum_local calibration BRUSH_ID` to read the coefficients without starting the motor or stream. The optional command to set one brush's clock for future sessions is `python -m hum_local sync-clock BRUSH_ID`. It sends the computer's UTC time and reports the brush's acknowledgment. [Clock and sensor calibration](docs/clock-calibration.md) · [Live zone scoring and inputs](docs/live-zones.md)

The desktop coach can collect observer-confirmed motion for an adult calibration trial. The project can then learn from those recordings and print experimental surface estimates during replay or a live Bluetooth stream. In public electric-brush recordings, a correction based on the sensor mounting diagrams raised cross-study exact-surface balanced accuracy from 0.42% to 36.88%. A separate within-study test reached 45.96% using three earlier labeled sessions from the same person. Collect samples on the intended handle and evaluate on separate brushings before interpreting its estimates. [Calibration and live trial instructions](docs/labeled-trials.md) · [Independent tests](docs/independent-zones.md)

For **live angle guidance**, try `python -m hum_local.coach --demo --angles right` with synthetic motion. The desktop and iPhone coaches can locally check a moving HE1 against the [measured angle regions for all 16 prompts](docs/angle-map.md). Several different surfaces can fit the same pose. The cue never awards coverage. [Accuracy on observed brushing](https://github.com/qayshp/hum-local/issues/18) remains unverified. For raw [estimated handle angles](docs/live-zones.md#estimate-live-handle-angles-without-the-archived-app), add `--orientation` to the motion capture command above.

The same Android lab can connect to a marked synthetic brush over Bluetooth and show coaching cues as it receives motion. It supports a short single-area test and a two-minute, 16-area guided session. The timer follows observed motor-on time. Movement feedback also requires fresh motion samples. [Android Bluetooth coaching lab](docs/android-bluetooth-coach.md)

The live evaluator can compare when to report or withhold a zone estimate and count false credit in deliberate wrong-surface trials. For saved Classic recordings there is a separate evaluator. It checks the observer labels against each original file and measures the estimate on whole held-out brushings. [Feedback evaluation](docs/labeled-trials.md#test-when-to-withhold-feedback) · [Stored Classic calibration and evaluation](docs/stored-calibration.md)

## Check brush status

Use your private family roster to check firmware, hardware, available battery readings, and pending brushings for nearby handles.

```sh
python -m hum_local.family_status private/family-roster.json --seconds 20
```

The command connects to matching handles one at a time. Its report uses your roster aliases and gives only a count for unassigned devices. Use an optional `bluetooth_id` from a scan on the same computer or the `hum-…` capture folder alias generated by the coach. [Roster example and status meanings](docs/bluetooth.md#check-a-family-roster)

## Read stored brushings

`count` uses the file service if present, otherwise it reads the older record-count characteristic. On hum electric and hum battery, it requests the number of Classic brushing files. The count request skips file selection and download.

**Use the following file reads only with disposable recordings on a spare you control.** The initial reader omits the erase command. One repeatable download cannot establish the safety of other queued files. Skip these steps if the queue contains valuable or unassigned history. The [tested account export](docs/export-fields.md#what-the-emailed-request-returned) contained no session backup.

```sh
python -m hum_local count BRUSH_ID
python -m hum_local peek BRUSH_ID --out first.brush
python -m hum_local.stored_file first.brush
python -m hum_local count BRUSH_ID
```

For a repeatability trial, use a handle with exactly one disposable test brushing and run `python -m hum_local.history_probe BRUSH_ID --out-dir private/test-brushing`. The command takes three connections, checks the count before each selection and again after the second read, and saves each CRC-verified file before reconnecting. Its report includes the three counts and both SHA-256 values. A full backlog import needs a verified way to move to the next record after a successful local save. [History trial and limitations](docs/android-ble.md#checking-whether-a-read-keeps-the-record)

To check both live timing and the stored file from the same new brushing, run `python -m hum_local.hardware_trial BRUSH_ID --out-dir private/spare-trial` on an initially empty spare handle. Start the brush only after the ready message. Add `--motion-hand right` or `--motion-hand left` to check whether the handle also sends raw motion during the session and still queues a Classic file. [One-brushing hardware check](docs/hardware-trial.md)

`python -m hum_local.stored_alignment` compares the live motor pauses with the internal pauses in that trial's Classic file under stated timing allowances. Use its report to review whether a common offset is plausible before aligning observer labels. [Compare the two recordings](docs/stored-calibration.md#compare-internal-pauses-before-choosing-label-offsets)

The [two-record trial](docs/android-ble.md#compare-read-orders-on-a-spare) compares successive selections across fresh connections. For a future HE1 test, preserve the spare’s empty-queue inspection **before** creating either disposable recording. The new probe can check the count between files and keep notifications active, matching two choices in the mobile clients. These variants have only been tested in simulation.

Use `python -m hum_local.history_archive capture BRUSH_ID private/brush.sqlite3` to keep a durable archive of captured files. It saves the selected recording before closing the file transfer and keeps a receipt per read. `inspect --export-to` exports all receipts, and `export` saves one receipt's original bytes. In Windows, open the archive and use **Save original recording** for the same single-file export. [Archive usage and disposable erase trial](docs/android-ble.md#keep-a-durable-archive)

For development, the virtual Bluetooth lab runs the timed coach, optional 50 Hz motion capture, and two Classic file downloads through a Linux BlueZ connection to a synthetic brush. [Reproduce the lab](docs/bluetooth-lab.md)

The `capture-queue` command can try successive selections in the same session, stop at repeated bytes, and save each CRC-verified file before moving on. It sends no erase request. On one physical HE1 it stopped after downloading the same file twice. A fresh connection returned the same bytes again. [Results and limits](docs/android-ble.md#physical-he1-transfer-on-windows) · [Spare-brush experiments](https://github.com/qayshp/hum-local/issues/11)

If `inspect` shows service 05 and **no** file-command characteristic on service 06, use `python -m hum_local peek-legacy BRUSH_ID --out first.legacy.json`. The legacy reader checks the record header and count again after reading, and saves each sample's motor flag, raw zone word and primary zone. That provides per-zone motor-on time when this format is present. All four HE1 handles answered Classic counts on service 06. The three full service inventories lacked service 05.

## Keep a family timeline

Try the [family dashboard](docs/family-dashboard.md#try-it-without-family-data) with fictional data from a source checkout using `python -B -m hum_local.dashboard_demo`. Choose a person, brush and period to see trends, surface times and the records behind each count. Only open a real collection if you may view **every profile**. Filters do not restrict access.

Already have a [consolidated database](docs/consolidation.md)? In current desktop source choose **History…** in Family Coach while disconnected, select the file and choose **Dashboard**. The [viewer](docs/windows-quickstart.md#view-a-consolidated-family-database) separates sessions from recovered rows and live observations that may overlap. Authorized reviewers can [correct a session assignment](docs/family-dashboard.md#review-one-session-in-family-coach) through Family Coach. The standalone history viewer stays read-only. [Restore an encrypted backup](docs/encrypted-history.md#keep-a-backup-and-test-it) to a new private database before opening it. Windows preview 2 predates this option.

To try [two offline corrections](docs/sync-conflict.md#try-a-correction-in-family-coach), run `python -B -m hum_local.sync_coach` from source with Tk and the [recovery-drill extra](CONTRIBUTING.md#component-checks). The demo lets you back up pending work and resolve a disagreement between two fictional clients. It discards its data when closed. Corrections to an ordinary local file stay in that file. The [lost-client trial](docs/sync-loss.md) recovers an unsent edit. The [coordinator recovery trial](docs/sync-coordinator.md) rebuilds the relay from a surviving peer and checks that a revoked device stays blocked.

Run `python -B -m hum_local.sync_trial --service-only` to try the [in-process household sync prototype](docs/sync-service.md) from source with the same extra. It resumes an interrupted upload, replaces the coordinator and handles a lost reply while two fictional reviewers disagree. Run `python -B -m hum_local.sync_http_trial` to try the [temporary loopback HTTP service](docs/sync-http.md) with two fictional clients and four successive service processes. The [separate custody trial](docs/sync-custody.md) tests missing or outdated recovery inputs. The [service design](docs/household-service.md) covers future hosting. No permanent service is required or installed.

Open `History.cmd` from Windows preview 2 to view local captures saved by the coach. From a checkout, open the same viewer with `python -m hum_local.history_viewer`. It works offline without a brush connection.

- **Open source** shows one source. Use **Add source** to view it alongside sources already open. You can combine Hum Local CSVs, capture folders, saved brushing or check-up archives, Hum Coach backups, recovered Colgate iPhone history, Apple Health exports, Apple Watch stores, and Android history.
- Use **Source lists** to save references to the files and active roster. Keep the referenced archives or backups so you can export recordings and screenshots from the combined view. A timeline CSV alone lacks those files.
- **Weekly recaps…** opens saved Colgate results emails and shows the reported average coverage, duration and brushing frequency for each period. It also opens or saves a weekly recap CSV. [Recover weekly email summaries](docs/export-fields.md#recover-weekly-summaries-from-email)

Filter by person, handle, or source. Select a session to see its saved timestamp and where its duration and coverage came from. Rows without a person or handle ID show as **Unassigned**. Choose **Use roster** to apply a private roster to local captures, archives, or saved iPhone and Android history. Use `--collection FILE`, `--report FILE`, `--captures DIR` or `--archive FILE` to choose what to open at startup. [Windows quick start](docs/windows-quickstart.md) · [iPhone database recovery](docs/ios-local-history.md)

Choose **View surface times** on a session with decoded area measurements from an iPhone Realm export, Android history, or a legacy brush capture. The table shows recorded time by surface and includes saved goals and pass counts when available. A dash represents a missing measurement. An explicit zero appears as **0 s**.

Create one folder per handle alias in a private directory, for example `captures/blue` and `captures/green`. Save each handle's `.brush` and `.legacy.json` files there, along with `observe` logs whose `--profile` matches the folder name. On Windows, check [CSV encoding and redirection](docs/windows-quickstart.md#capture-and-export-from-powershell) first. To generate the family CSV, run

```sh
python -X utf8 -m hum_local.timeline captures --output family-history.csv
```

The CSV keeps the start time, active seconds, alias, original filename and source of each observation. Within each alias, identical device files or observation logs count once. Repeated legacy peeks also count once when the queue grows and the saved session content matches. A live observation and a separately saved device file can describe the same brushing. They appear as separate source rows for comparison.

Use `python -m hum_local.timeline --archive private/brush.sqlite3` to include recordings directly from a saved archive. Repeat `--archive` for other handles. The reader checks each receipt's SHA-256 digest and decodes the stored timestamp and active duration. An unsupported file with valid framing and CRC appears with the reason its measurements are unavailable. The output identifies the source file and, for a database row, its receipt number. It uses the same handle alias as the coach's brush chooser on the computer that made the capture. One `timeline` command counts identical bytes with the same alias and person assignment once across the supplied archives and capture folder. The viewer loads sources separately, so **Add source** can show the same brushing twice.

For a Hum Electric HE1 archive, run the offline Android scorer on the saved recordings to add default coverage to those same rows. The Windows viewer can then show the percentage and per-surface times. The original brush timestamp and motor-on time stay available beside the model's processed duration. [Score a saved brush archive](docs/android-offline-scorer.md#add-coverage-to-a-family-archive)

For live captures a roster maps every row under a folder alias to the same person. Current source requires [explicit archive mappings](docs/brush-setup.md#keep-two-users-history-separate) for SQLite files. Windows preview 2 still matches archives by handle alone. If a handle changes users, [give future observations a fresh alias](docs/brush-setup.md#keep-two-users-history-separate). If one person has used multiple handles, give each handle its own folder and map both to that person. For example, a `private/family-roster.json` file could contain the following entries.

```json
{"people": [
  {"id": "person-a", "handles": [{"id": "blue"}, {"id": "blue-replacement"}]},
  {"id": "person-b", "handles": [{"id": "green"}]}
]}
```

Run `python -X utf8 -m hum_local.timeline captures --roster private/family-roster.json --output family-history.csv` to add the person to each row. Each handle ID matches its folder name and the `--profile` used when recording. A reserved handle ID can stay in the roster until its first capture.

Add `--android-room private/com.kolibree.sdkws.db` or `--android-room private/brushings.jsonl` to include Colgate's cached Android sessions with local captures. The CSV preserves app duration, available processed coverage, and the source of each row. [Android Room in the family timeline](docs/timeline-android-room.md)

Add `--apple-health PERSON private/apple-health.zip` to include toothbrushing events from an original Apple Health export. Previously extracted CSV and JSON Lines files also work. The timeline keeps the elapsed time and source app alongside the records from the brush. [Apple Health in the family timeline](docs/timeline-apple-health.md)

Open **iPhone Recovery.cmd** in the Windows recovery bundle or use `python -m hum_local.ios_recover BACKUP NEW_FOLDER` with the pinned Realm reader. Both routes check a completed backup for recoverable brushing rows and profile evidence. Add `--ios-realm private/iphone-history/iphone-brushings.jsonl` to the timeline to include the recovered sessions. The timeline preserves the database's date fields, duration if available, and coverage status. Review the private profile report before assigning sessions. [Windows recovery bundle](docs/ios-local-history.md#run-recovery-in-windows) · [Command-line recovery](docs/ios-local-history.md#recover-brushing-history-from-one-backup) · [Review profile links](docs/ios-local-history.md#review-profile-links-before-assigning-history)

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

The iPhone app has a Realm-backed brushing model. The backup inspector can locate and copy database candidates from a completed iPhone backup. For an encrypted backup, install the optional `ios-backup` extra and run `python -m hum_local.ios_backup BACKUP --encrypted`. Enter the existing backup password in the local terminal when prompted. The Realm reader can inspect and export the `KLBrushing` table from a selected copy. The tools recovered history from [one real encrypted Finder backup](docs/ios-local-history.md#what-a-real-backup-yielded). The recovered rows tell us what survived locally. Account-wide completeness remains unknown. [iPhone history recovery](docs/ios-local-history.md)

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
- [Verify preserved firmware packages offline](docs/firmware-inspection.md#repeat-the-package-checks) · [Android updater evidence](docs/firmware-engine-trace-notes.md) · [Legacy M1 search](docs/firmware-search-log.md)
- [Identify and verify the two Unity archive layouts](docs/game-asset-search.md#the-separate-linux-package-and-release-proposal)
- [Licensing and hosting of recovered games and firmware](docs/licensing.md)

Windows ARM64 read four HE1 handles on firmware 2.0.18 and hardware 3.2. [The original three](docs/bluetooth.md#discovery) also returned sensor calibration data. One queue fell to zero between December 2 and 3 without a trace of the change. Owner and profile queries timed out on December 2 and [succeeded on all four on December 25](docs/bluetooth.md#four-he1-handles-on-windows). A [private comparison with saved iPhone history](docs/bluetooth.md#compare-a-handle-with-saved-iphone-history) supported manual matching. A new brush's setup requirements remain open.

The Android study covers releases from 1.16.0 through 2.27.0. The feature matrix links each finding to a signed package, including the versions on either side of the pirate game's removal. The independent Classic decoder matched the Android ARM64 parser on timestamps, motion values and active timing in synthetic records. An accelerated Windows demo generated the prompts and two-minute cue with simulated playback. Complete queue recovery and a live zone comparison need separate controlled trials on a spare. [Archive inventory](docs/android-archive-inventory.md) · [Feature matrix](docs/android-feature-matrix.md) · [12 recovered Android and iOS bundles and preservation history](docs/game-asset-search.md) · [Android catalog](docs/android-games.md#android-catalog-and-bundle-files) · [iOS catalog](docs/ios-games.md#ios-catalog-and-bundle-files) · [Embedded GoPirate scenes in 19 earlier Android builds](docs/legacy-android-games.md) · [Device communication catalogue](docs/device-communication.md)

Start with the [offline checks](CONTRIBUTING.md#establish-a-baseline) or install the [additional test dependencies](CONTRIBUTING.md#component-checks) for the full suite. Keep family exports, radio identifiers, app binaries and real captures outside Git. The tests use invented data.
