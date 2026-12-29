# Hum Local for Windows

Use [Windows preview 2](https://github.com/qayshp/hum-local/releases/tag/v0.1.0-preview.2) for the combined history viewer and saved source lists described here. Preview 1 predates these features. This guide reflects current preservation advice even if you have an older ZIP.

**The US Colgate Connect deadline passed on December 11, 2026.** Use existing backups and files. Avoid reopening Connect for setup or a final sync. [History recovery options](https://github.com/qayshp/hum-local/blob/main/docs/retirement.md) · [New brushes, replacement phones and changes of user](https://github.com/qayshp/hum-local/blob/main/docs/brush-setup.md)

Download the ZIP that matches your computer's system type. Windows lists it in **Settings → System → About**. Use `arm64` for an ARM-based PC and `amd64` for an Intel or AMD x64 PC. The `-iphone-recovery.zip` includes the coach, history viewer, and iPhone backup recovery app. [Windows downloads](https://github.com/qayshp/hum-local/releases)

Each preview ZIP has a companion `.sha256` checksum. The `build-info.json` inside identifies the source commit, Windows architecture, and Python version.

1. Extract the whole ZIP to a short folder path such as `C:\HumLocal`. Open the extracted top-level folder. The bundled recovery dependencies can exceed the Windows path limit when extracted deep inside other folders.
2. Double-click **Coach demo.cmd** for the 15-second demonstration.
3. Disconnect other Bluetooth clients, wake one known handle, and double-click **Coach.cmd**. Choose the brush, select **Connect**, and wait for **Ready**. Start the brush with its own button. This launcher records under the computer's handle alias. If someone else previously used it, [start a new alias first](https://github.com/qayshp/hum-local/blob/main/docs/brush-setup.md#keep-two-users-history-separate).
4. Open **Garden.cmd** to use the same chooser and timer with a garden activity. Open **Garden demo.cmd** for its demonstration.
5. Open **History.cmd** to view saved brushing sessions. The history viewer works offline without a brush connection.

Live observation requires Bluetooth on the Windows PC. The demos and local history viewer work without a brush. It uses the included Python runtime and runs offline without admin access, a system Python installation, or a Colgate account. A brushing with the motor running moves the timer and timed prompts. A full hardware coaching session on the family's handles is still pending.

**Adding a new or replacement HE1 in a newer build?** If your folder contains **Family coach.cmd**, open it, select one nearby handle and choose **Add brush…**. Check the serial ending and choose or enter the person who will use it. Confirm, check the person, select **Connect** and wait for **Ready**. **Family history.cmd** opens those observations. Keep `%LOCALAPPDATA%\HumLocal\family` private and back up its roster and captures together. These launchers are separate from **Coach.cmd** and absent from preview 2. [Family Coach setup and limits](https://github.com/qayshp/hum-local/blob/main/docs/brush-setup.md#add-a-brush-to-family-coach)

Check **Spoken cues** in the coach or garden to hear each area and the two-minute cue using an installed Windows voice. Cues start off each time you open the window. To try the spoken demo, run `.\runtime\python.exe -I -m hum_local.coach --demo --speak` from PowerShell in the extracted folder.

The accelerated Windows ARM64 demo generated all four area prompts and the two-minute cue locally. Playback was simulated. Audible output and timing alongside a real motor still need a listening test.

The garden grows one of four flowers during each 30-second brushing prompt. Growth pauses when the motor stops, and the next brushing starts a fresh garden. Flowers reflect observed motor time only. Saving garden observations is optional. To save them, run the following from PowerShell in the extracted folder.

```powershell
.\runtime\python.exe -I -m hum_local.coach --garden --archive "$env:LOCALAPPDATA\HumLocal\captures"
```

## Try live angle guidance

**Experimental, HE1 only.** Use the current source or a local build with **Angle demo.cmd** and **Angle coach.cmd**. Preview 2 predates this feature. To see all 16 prompts without a brush or roster, double-click **Angle demo.cmd**. From a checkout with [the base dependencies](https://github.com/qayshp/hum-local/blob/main/CONTRIBUTING.md#component-checks) and Tk installed, run the equivalent command below.

```powershell
python -B -m hum_local.coach --demo --angles right
```

The 30-second demo replays two minutes of invented motion at 4× speed. It starts still and then rotates the simulated handle. It uses the same [angle checks](https://github.com/qayshp/hum-local/blob/main/docs/live-zones.md) as a live session, with no account or original app required.

For a live trial on a known HE1, open **Angle coach.cmd** or run `python -m hum_local.coach --angles right` from source. Choose your brush, then check **Practice mode → HE1 angles** and select your brushing hand. The launcher initially selects the right hand. Select **Connect** and wait for **Ready** before starting the motor yourself. You can also choose this mode in **Family coach.cmd**, which requires an existing assignment and checks the handle's serial. The default **Timed quadrants** mode and its usual recording options are unchanged.

The clock counts observed motor time. Each target lasts 7.5 seconds, with the countdown rounded up. Pausing freezes the clock and clears feedback. **Angle fits the prompt** means the moving handle was at a compatible tilt. Other surfaces may fit the same angle. **Check your angle** indicates an apparent mismatch. **Angle unclear** or **Waiting for fresh motion** withholds a verdict. **Try a brushing motion** can also appear during a very smooth rotation. If the motor channel works and the motion channel fails to start, the timer continues with **Timed only**.

Angle practice is visual only. It reads sensitivity and requests the temporary motion stream. It saves no session, score or motion file, and never selects a queued recording. The observation ends when the brushing session ends, at two minutes of motor time, after five minutes of monitoring, or on disconnect. The coach requests stream shutdown if still connected. A lost link or failed cleanup can leave shutdown unconfirmed. Stop the motor with the handle. [Physical trial considerations](https://github.com/qayshp/hum-local/blob/main/docs/hardware-trial.md#capture-live-motion-during-the-same-trial)

## View brushing history

**History.cmd** opens `%LOCALAPPDATA%\HumLocal\captures`, where **Coach.cmd** saves its per-handle files. Use **Open source** to replace the current view or **Add source** to keep what is open. For example, open an **iPhone Realm export**, then add a **Hum Coach iPhone backup** or a **Hum Local brushing archive** to see both in the same timeline. If you add the same source again, its rows refresh in place. A brushing present in more than one source stays visible in each of those sources.

Choose **Source lists → Save source list** to save the current set of inputs and the optional roster. **Open saved source list** reads them again. The list is a small JSON file that references your originals. If you want to move it with the data, save it in a folder containing the sources and roster, then copy that whole folder. Keep the list private because it can include local paths.

When browsing a Hum Local database, select **Save original recording** to export the receipt's exact bytes. The viewer lists unrecognized file formats alongside decoded brushings and leaves their measurements blank. [Stored brushing archives](https://github.com/qayshp/hum-local/blob/main/docs/android-ble.md#keep-a-durable-archive)

An HE1 archive scored with the offline Android model also shows the default coverage for each scored recording. Select the row and choose **View surface times** to see the model's per-surface measurements. The row keeps the motor-on time from the brush, and the detail shows the separate duration computed by the model. [Add coverage to a saved archive](https://github.com/qayshp/hum-local/blob/main/docs/android-offline-scorer.md#add-coverage-to-a-family-archive)

Both source menus offer these app exports and databases.

- **iPhone Realm export** opens the JSON Lines file recovered from a local iPhone backup. The viewer uses `durationMs` for duration. If the viewer shows a dash, check the export for a raw `duration` with unspecified units. [iPhone database export](https://github.com/qayshp/hum-local/blob/main/docs/ios-local-history.md)
- **Apple Health export** opens the original ZIP or `export.xml` and shows the brushing intervals. The viewer reads the file locally and leaves the person unassigned. [Apple Health export steps](https://github.com/qayshp/hum-local/blob/main/docs/apple-health.md)
- **Apple Watch database** opens a saved Watch SQLite store and shows its brushing dates and any elapsed interval between saved dates. A private JSON Lines export can retain the original binary payload. [Apple Watch store recovery](https://github.com/qayshp/hum-local/blob/main/docs/ios-local-history.md#read-a-saved-watch-store)
- **Android database or export** opens a consistent saved copy of `com.kolibree.sdkws.db` or `kolibree-room-db`, or an extracted JSON Lines file. Keep the matching `-wal` or `-journal` from the same snapshot beside the database if it was saved with one. Hum Local reads a temporary copy. [Android Room recovery](https://github.com/qayshp/hum-local/blob/main/docs/timeline-android-room.md)

**Weekly recaps…** opens a Colgate results email (`.eml`), mail export (`.mbox`), or weekly recap CSV. The weekly view displays the original period and averages. Use **Save CSV…** to keep the numbers locally. [Recover weekly email summaries](https://github.com/qayshp/hum-local/blob/main/docs/export-fields.md#recover-weekly-summaries-from-email)

Select a supported Classic or Glimmer recording to see its recorded span, inactive time, internal pauses, and active bouts. The same information appears for originals saved in a Hum Local archive or a Hum Coach iPhone backup. [Recorded activity](https://github.com/qayshp/hum-local/blob/main/docs/stored-activity.md#view-recorded-activity-in-the-family-history)

Select a brushing with recorded area data and choose **View surface times**. The table shows the time saved for each surface. A dash means that the source omitted that measurement.

## View a consolidated family database

In current source or a new build, choose **History…** in **Family coach** while disconnected. Select a [consolidated SQLite database](https://github.com/qayshp/hum-local/blob/main/docs/consolidation.md). The button is disabled during setup and a live connection so the file picker cannot interrupt coaching. To browse without Bluetooth, open **Family history.cmd** or **History.cmd** and choose **Open source → Consolidated family database…**. Preview 2 predates this feature.

From the repository root with the base dependencies installed, open the database directly with the following command.

```powershell
python -B -m hum_local.history_viewer --consolidated "C:\path\history.sqlite"
```

Choose an existing, trusted Phase 2 database. [Restore an encrypted backup first](https://github.com/qayshp/hum-local/blob/main/docs/encrypted-history.md#keep-a-backup-and-test-it) if needed. Restored databases contain plaintext family data. Keep them private. A portable ZIP, a brush transfer archive and a family roster have different formats.

The window validates a read-only snapshot and closes the database. Choose **Refresh** to read again. **Filter rows** searches the displayed columns in the current section. Use **Previous** and **Next** to move through 200 rows at a time. Select a row and scroll the lower pane for its evidence.

Choose **Dashboard** to see totals by person, brush and period, weekly trends and time on each surface. **View records** opens the matching rows in History. Brush sessions and recovered Colgate reports stay separate because they can overlap. Filters change the view only. Anyone with the database can view the full collection. [Family dashboard guide and synthetic example](https://github.com/qayshp/hum-local/blob/main/docs/family-dashboard.md)

With permission to change the full local database, open **Family Coach → History… → Sessions** and select **Review assignment…** to correct one recognized recording. A confirmed save adds a decision and keeps earlier evidence. The standalone history viewer stays read-only. [Review steps and conflict handling](https://github.com/qayshp/hum-local/blob/main/docs/family-dashboard.md#review-one-session-in-family-coach)

- **Sessions** counts each recognized recording once after confirmed handle matches. Multiple receipts can support one session. **Check link** flags possible duplicates on unconfirmed handles. The brush clock can be wrong. Motor time, model coverage, processed duration and estimated surface times have separate labels.
- **Unknown** means nobody was identified, **Unassigned** means someone explicitly cleared the assignment, and **Needs review** means the evidence conflicts. The person label includes the installation and a short ID to distinguish namesakes. The full assigned ID appears below. The viewer ignores current roster defaults.
- **Recovered** keeps saved Colgate rows separate from **Live observations** and **Sessions**. These sections can overlap, so avoid adding their counts. Multiple reports of the same source record share one row. **Varies** points to differing values in the details. A dash means unavailable. Zero is a measurement.
- Under **Dashboard → Recovered reports**, select **Reported seconds** for Colgate's original duration or **Saved milliseconds** when present. Use [Duration check](https://github.com/qayshp/hum-local/blob/main/docs/family-dashboard.md#check-reported-duration) to compare reported seconds with the time between the two saved timestamps and inspect any differences.
- Use **Activity** to filter saved reports, or choose **All activities → Guided vs offline** to [compare pairs from the same profile](https://github.com/qayshp/hum-local/blob/main/docs/family-dashboard.md#compare-guided-and-offline-brushing) with similar dates and durations. Estimated coverage needs all 16 saved surface times. [Older reports](https://github.com/qayshp/hum-local/blob/main/docs/ios-local-history.md#activity-codes) can lack activity labels.
- **Sources** lists the original inputs and warnings, including recordings omitted from the session count.

This collection stays separate from the timeline and saved source lists. The standalone viewer cannot edit assignments. Neither entry point imports new captures. To update a collection use the [import and review tools](https://github.com/qayshp/hum-local/blob/main/docs/consolidation.md#review-links-and-attribution).

**December 26, 2026, Windows 11 ARM64, CPython 3.12.10, changes based on `b40c965`.** A synthetic Mac backup restored to SQLite and re-exported byte-for-byte identically to its unsealed ZIP. The Family Coach picker opened two sessions from three receipts. One retained both competing decisions and an 8% model score. The other remained unknown. The database bytes were unchanged after viewing. Separate synthetic checks covered measured zeros, multiple reports, pagination, refresh and source warnings. No personal records or devices were used for these tests.

## Recover a Colgate Connect iPhone history backup

The `-iphone-recovery.zip` bundle adds **iPhone Recovery.cmd**. Preserve older backups before making a new one. Choose a completed local Apple Devices or iTunes backup and a new private destination folder. If the backup is encrypted, enter the existing password in the hidden prompt. The app exports the available brushing records and evidence for matching profiles to people. Select **View recovered brushings** to open the history on Windows, or **Save report for iPhone** to prepare a file for Hum Coach. [Recover an iPhone backup on Windows](https://github.com/qayshp/hum-local/blob/main/docs/ios-local-history.md#run-recovery-in-windows) · [Open the report in Hum Coach](https://github.com/qayshp/hum-local/blob/main/docs/iphone-coach.md#view-recovered-colgate-history)

## Save Colgate check-up screenshots

Use **Record check-up** to save the displayed values and one or more original screenshots from Colgate Connect. Choose **Open source → Check-up archive** to reopen it. [Save check-up screens](https://github.com/qayshp/hum-local/blob/main/docs/save-checkup-screens.md)

Filter by person, handle, or source and select a session to see where its duration and coverage came from. The viewer shows **Unassigned** for rows without a person or handle ID. Before combining archives from a reassigned brush, check [roster compatibility](https://github.com/qayshp/hum-local/blob/main/docs/brush-setup.md#keep-two-users-history-separate). Choose **Use roster** to map people to local captures, archives, or saved phone and Watch history. To open a different file, folder, or roster at startup, use the options below. [Family roster and timeline](https://github.com/qayshp/hum-local#keep-a-family-timeline)

```powershell
.\runtime\python.exe -I -X utf8 -m hum_local.history_viewer --report "C:\path\family-history.csv"
.\runtime\python.exe -I -X utf8 -m hum_local.history_viewer --captures "$env:LOCALAPPDATA\HumLocal\captures" --roster "C:\path\family-roster.json"
.\runtime\python.exe -I -X utf8 -m hum_local.history_viewer --archive "$env:LOCALAPPDATA\HumLocal\brush.sqlite3"
.\runtime\python.exe -I -X utf8 -m hum_local.history_viewer --android-room "C:\path\com.kolibree.sdkws.db"
.\runtime\python.exe -I -X utf8 -m hum_local.history_viewer --watch-coredata "C:\path\watch-store.sqlite"
.\runtime\python.exe -I -X utf8 -m hum_local.history_viewer --collection "C:\path\hum-local-history.json"
```

## Capture and export from PowerShell

The command line can check a brush's pending count or export a family timeline. Run the scan first in the extracted folder. Substitute your brush's local identifier for `BRUSH_ID`. Keep the output private. The last command assumes you already have saved observations.

```powershell
.\hum-local.cmd scan --seconds 15
.\hum-local.cmd info BRUSH_ID
.\runtime\python.exe -I -X utf8 -m hum_local.timeline "$env:LOCALAPPDATA\HumLocal\captures"
```

With current source, run `python -m hum_local.timeline captures --output family-history.csv` from the checkout with your own input path and a new private filename. Python writes UTF-8 directly and refuses to overwrite a file. Avoid `>` in Windows PowerShell 5.1 because the shell can re-encode redirected output.

With preview 2, use PowerShell 7.7 or Command Prompt and append `> family-history.csv` to a `timeline` command. Use a private output path if the extracted folder is shared. In Command Prompt use `%LOCALAPPDATA%` in place of `$env:LOCALAPPDATA`. Choose a new filename since `>` replaces existing files. Check for exit code 0 (`$LASTEXITCODE` in PowerShell or `echo %ERRORLEVEL%` in Command Prompt) and reopen the CSV in **History.cmd** to verify the rows.

On December 13, 2026, both preview 2 packages on Windows 11 ARM64 wrote only the header before failing on a synthetic non-ASCII alias without `-X utf8`. With that flag, PowerShell 7.7 preserved the alias in both packages. Windows PowerShell 5.1 still wrote UTF-16 with `>`, which the viewer rejected. Command Prompt passed the same UTF-8 check with the ARM64 package.

Stop after the information check if the queue contains valuable history or belongs to another user. **Only try the following capture on a spare with a disposable recording.** The archive saves a local copy in SQLite. A normal capture omits the erase command. In a [separate Windows source test](https://github.com/qayshp/hum-local/blob/main/docs/android-ble.md#physical-he1-transfer-on-windows), a brush reported four pending files but returned the same recording three times. The other files remain unverified.

```powershell
New-Item -ItemType Directory -Path "$env:LOCALAPPDATA\HumLocal" -Force
.\runtime\python.exe -I -m hum_local.history_archive capture BRUSH_ID "$env:LOCALAPPDATA\HumLocal\brush.sqlite3"
.\runtime\python.exe -I -m hum_local.history_archive inspect "$env:LOCALAPPDATA\HumLocal\brush.sqlite3"
.\runtime\python.exe -I -X utf8 -m hum_local.timeline --archive "$env:LOCALAPPDATA\HumLocal\brush.sqlite3"
```

To bring in iPhone brushing history that has already synced to Apple Health, export your Health data on the phone and copy the ZIP to this computer. Replace the input path and person alias with your own. The bundle includes the extractor.

```powershell
New-Item -ItemType Directory -Path "$env:LOCALAPPDATA\HumLocal" -Force
.\runtime\python.exe -I .\tools\apple_health_brushings.py PATH_TO_EXPORT_ZIP "$env:LOCALAPPDATA\HumLocal\colgate-times.csv" --source Colgate
.\runtime\python.exe -I -X utf8 -m hum_local.timeline --apple-health PERSON "$env:LOCALAPPDATA\HumLocal\colgate-times.csv"
```

[Apple Health export and metadata](https://github.com/qayshp/hum-local/blob/main/docs/apple-health.md)

If you already exported brushing rows from an iPhone's local database on a Mac, the Windows timeline can read the JSON Lines file. It keeps the saved timestamps, duration, and coverage fields alongside any other sources you include. [iPhone database export and roster mapping](https://github.com/qayshp/hum-local/blob/main/docs/ios-local-history.md#combine-iphone-rows-with-local-brush-history)

```powershell
.\runtime\python.exe -I -X utf8 -m hum_local.timeline --ios-realm PATH_TO_IPHONE_BRUSHINGS_JSONL
```

For a backup from the **Hum Coach** iPhone app, choose **Hum Coach iPhone backup** in either source menu. This keeps the phone's family assignments. Add `--iphone-coach` to combine one such backup with older sources in a CSV. The JSON backup retains the original recording bytes for later extraction. [Export from the iPhone coach](https://github.com/qayshp/hum-local/blob/main/docs/iphone-coach.md#back-up-the-iphone-coachs-history)

```powershell
.\runtime\python.exe -I -X utf8 -m hum_local.timeline --iphone-coach "C:\path\hum-coach-history.json"
```

To record an observer-confirmed motion trial, replace the hand, alias and model if needed. This requires an adult who can mark the actual surface independently. The package contains the collection and labeling tools. The optional classifier uses a separate research environment.

```powershell
.\runtime\python.exe -I -m hum_local.coach --calibrate right --person adult-a --model HE1 --archive "$env:LOCALAPPDATA\HumLocal\calibration"
```

[Calibration instructions](https://github.com/qayshp/hum-local/blob/main/docs/labeled-trials.md) · [Device history and export](https://github.com/qayshp/hum-local#read-stored-brushings)

To check both live notifications and repeatable storage retrieval, use a spare brush with an empty queue. Run this command and wait for its ready message before starting the brush by hand. [Disposable brushing trial and report](https://github.com/qayshp/hum-local/blob/main/docs/hardware-trial.md)

```powershell
.\runtime\python.exe -I -m hum_local.hardware_trial BRUSH_ID --out-dir "$env:LOCALAPPDATA\HumLocal\spare-trial"
```

Add `--motion-hand right` or `--motion-hand left` to capture raw motion during the same trial and check whether the brush queues a recording with streaming enabled. In `report.json`, the `stream_disable` field distinguishes an acknowledged write, a write sent without a response, and an unconfirmed stop request.

After a completed trial, use `hum_local.stored_alignment` to compare pauses in `motor.jsonl` and `history/first.brush`. The comparison uses stated timing bounds and reports if the recordings support a common shift. [Pause comparison and timing assumptions](https://github.com/qayshp/hum-local/blob/main/docs/stored-calibration.md#compare-internal-pauses-before-choosing-label-offsets)

## Build from source

The [builder](https://github.com/qayshp/hum-local/blob/main/tools/build_windows_bundle.ps1) at `f97491d` failed in Windows PowerShell 5.1 because it stripped double quotes in the Python ZIP command. The updated command uses single quotes inside Python. On December 13, 2026, Windows PowerShell 5.1 and PowerShell 7.7 both packaged a fixture folder successfully on Windows 11 ARM64. This check covered the final ZIP step only.

Run the following in a Windows checkout on a machine that can run the target executable. Building initially downloads Python and the pinned dependency wheels. The builder supports local copies with `-RuntimeZip` and `-DependencyDirectory`. Use a new build-directory path. The archive and its SHA-256 file appear in the output directory.

```powershell
.\tools\build_windows_bundle.ps1 -Architecture arm64 -OutputDirectory .\dist -WorkDirectory .\build-arm64
```

The builder verifies the full official Python 3.14.10 runtime ZIP digest and the Python Software Foundation's signature on the extracted executable. Dependencies are installed from pinned wheels with required hashes. The ZIP includes its third-party notices in the runtime and package metadata. [Python install manager runtime index](https://www.python.org/ftp/python/index-windows.json)

The example makes the basic ZIP. For a build like the previews, add `-WithIphoneRecovery -SourceCommit (git rev-parse HEAD)` to that command in a clean checkout. The first option bundles the [iPhone reader](https://github.com/qayshp/hum-local/blob/main/docs/ios-local-history.md#build-the-portable-recovery-bundle). The second checks the revision and working tree and writes `build-info.json`. Use a fresh work directory for each build.

To test an extracted package, run this from the matching source checkout with `$bundle` set to the extracted folder. The isolated interpreter loads the packaged app while discovery reads the test files from the checkout.

```powershell
& "$bundle\runtime\python.exe" -I -X utf8 -m unittest discover -s tests -p 'test_history_collection*.py' -v
```

On Windows 11 ARM64, all ten combined-history tests passed for each [preview 2](https://github.com/qayshp/hum-local/releases/tag/v0.1.0-preview.2) ZIP at `4c41764`. The x64 package ran under emulation. Synthetic tests covered reopening source lists, changing rosters and exporting the correct original when two archives shared a receipt number.

### Verify a Windows ZIP without running it

Use [the offline verifier](https://github.com/qayshp/hum-local/blob/main/tools/verify_windows_bundle.py) in a Git checkout with Python 3.11+, the selected revision available locally and the original `.zip.sha256` beside the ZIP. This example assumes the [preview 2](https://github.com/qayshp/hum-local/releases/tag/v0.1.0-preview.2) ARM64 files are in the current user's Downloads folder. For the x64 ZIP, change both occurrences of `arm64` to `amd64`.

```powershell
$zip = Join-Path $HOME 'Downloads\hum-local-windows-arm64-iphone-recovery.zip'
python -B -S tools/verify_windows_bundle.py $zip --revision v0.1.0-preview.2 --architecture arm64 --iphone-recovery
python -B -S -Werror -m unittest tests/test_windows_bundle.py
```

For a basic bundle, omit `--iphone-recovery`. Supply the intended commit explicitly. The verifier compares the packaged Python module set, launchers, guide, dependency lists and selected recovery sources with Git, allowing Windows line endings. It checks the ZIP checksum, file integrity, build metadata, expected notices, executable architectures and common unwanted file types. ARM64 recovery packages use x64 Node and Realm. A matching checksum file alone cannot establish provenance. Compare the reported digest with an independent release record. This check does not execute the programs or audit every third-party file.

**December 29, 2026.** On Windows 11 ARM64, CPython 3.12.10, the verifier based on `770ca4b` passed six synthetic tests. The four local recovery ZIPs for previews 1 and 2 matched their tags and GitHub's release digests. Two local basic builds matched `9d59353`. A separate ARM64 angle build matched the project files at `b99d713` with `--allow-unversioned`. That flag allows absent build metadata only. The comparison establishes a source match, not which commit produced the ZIP. None of the three basic builds was a GitHub release.

### Family Coach build checks

**December 26, 2026 · angle guidance.** On the changes based on `75f20c8`, 32 focused coach and paired-capture tests passed on Windows 11 ARM64 with CPython 3.12.10. Both locally built basic ZIPs passed checksum and packaged angle source checks. Each extracted bundle passed 25 coach tests on bundled Python 3.14.10, native ARM64 and emulated x64. The ARM64 demo displayed all 16 timed targets and all five feedback states. The [synthetic tests](https://github.com/qayshp/hum-local/blob/main/tests/test_coach_angles.py) cover connection, pauses, stale cues, partial setup, cancellation, link loss and a failed stream stop. These runs used no physical handle. Next compare deliberate matches and mismatches against independent observations under [#18](https://github.com/qayshp/hum-local/issues/18).

```powershell
& "$bundle\runtime\python.exe" -I -B -X utf8 -Werror -m unittest discover -s tests -p 'test_coach*.py'
```

On December 25, 2026, local ARM64 and x64 builds of [9d59353](https://github.com/qayshp/hum-local/commit/9d593539d658fcfe6dddca8b29dc201fd5e91c77) used the basic builder with `-SourceCommit`, cached runtime archives and pinned wheels. Both ZIP checksums, build metadata and all packaged Python source files matched. These builds omit the optional iPhone recovery app. With `$bundle` pointing to each fresh extraction, the following 25 synthetic tests passed on Windows 11 ARM64 with bundled Python 3.14.10, natively for ARM64 and under emulation for x64.

```powershell
foreach ($pattern in 'test_family*.py', 'test_initialization.py', 'test_coach_window.py') {
    & "$bundle\runtime\python.exe" -I -B -X utf8 -m unittest discover -s tests -p $pattern
}
```

A separate Tk check opened the packaged **Add brush** dialog six times with invented inspections. It created five people and selected the first again for a replacement. After each addition the test reopened the roster, checked the serial and wrote a synthetic 35-second observation to the corresponding folder. Both history viewers showed the expected person on all six rows. Bluetooth hardware and offline recording on a new handle remain untested.
