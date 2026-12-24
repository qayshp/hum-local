# Use a new or previously connected hum toothbrush

**For ordinary brushing, use the handle's power button.** Colgate says powered brushing continues after the [December 11, 2026 US retirement](retirement.md). There is no need to sign in to use the motor. If you want a timer, history or Bluetooth readings, choose the path below. Hum Local works independently of Colgate accounts.

This guide covers Bluetooth hum handles. The separate hum kids app used the phone camera and a marked connector. Its tracking cannot be restored with these Bluetooth tools.

[New brush](#brand-new-or-never-set-up) · [Different app or phone](#same-person-different-app-or-phone) · [Different person](#previously-used-by-someone-else) · [Troubleshoot Bluetooth](#check-the-connection)

## Choose your starting point

### Brand new or never set up

1. Check the model on the box. Charge a rechargeable handle on its base. For a Smart Rhythm battery handle, check the two AAA batteries and their orientation. Fit your own clean brush head. [Colgate rechargeable guide](https://shop.colgate.com/pages/hum-adult-smart-rechargeable-electric-toothbrush) · [Colgate battery guide](https://shop.colgate.com/pages/hum-adult-smart-rhythm)
2. If you want to test whether the handle stores its first brushing and it is already discoverable, [check its pending count before starting](#check-whether-a-new-brushing-was-stored). Skip this for standalone use.
3. Press the power button to brush. On the models above, brief presses cycle modes. After at least three seconds in the selected mode, press again to stop. For optional live timing, [connect](#check-the-connection) and [choose a coach](#choose-a-local-coach) before starting the motor.
4. For a replacement brush used by the same person, give it a distinct local identity. You can assign both brushes to that person and retain the original history.

Hum Local has no verified factory setup sequence. We have yet to establish whether a correctly dated first offline brushing requires a clock setting, an on-brush profile or another setup step. The [virtual brush](bluetooth-lab.md) simulates setup and cannot answer this question. The original Android app's observed add-device steps are summarized in the [command catalogue](device-communication.md#what-the-stock-app-did-when-adding-a-brush). [Clock experiment](https://github.com/qayshp/hum-local/issues/5) · [Offline setup work](https://github.com/qayshp/hum-local/issues/6)

### Same person, different app or phone

1. Preserve the old phone's history first. Keep any previous computer backup. For Hum Coach save the history backup, recovered reports, latest motion export and original personal models separately. For Hum Local on Android save both [coaching summaries and stored recordings](android-standalone-coach.md#install-the-android-preview). Avoid opening Colgate Connect just to unpair or sync. Its retirement screen can put local history at risk. [Recovery options](retirement.md#recover-history-from-what-you-have) · [Hum Coach backups](iphone-coach.md#back-up-the-iphone-coachs-history)
2. Disconnect the old Bluetooth client or temporarily turn off Bluetooth on the old phone. If Connect is showing a retirement screen, leave that screen alone. You can move the phone out of range instead.
3. [Scan again](#check-the-connection) on the new device. The same brush may have a different Bluetooth identifier here. Check the physical handle, then [choose a coach](#choose-a-local-coach) and confirm the local person. A successful connection does not bring over the previous app's history or account. [Identity limitation](https://github.com/qayshp/hum-local/issues/4)

### Previously used by someone else

1. Confirm you have permission to use the handle. Use your own replacement head. Let the former user preserve their history separately. You need no access to their account.
2. Treat any queued recordings as private. **Skip reading, assigning or erasing them.** If preserving those files matters, put the handle aside until the previous user has dealt with them. We don't know what a full queue will discard as new brushings accumulate.
3. For future observations, [connect the handle locally](#check-the-connection) and use a new person or capture alias. In Hum Coach, check **Family → Connected brush → Person** with the motor stopped before the next session. On desktop, use [separate capture aliases](#keep-two-users-history-separate). Leave uncertain records unassigned.

Changing a local label leaves Colgate account ownership and firmware settings alone. This project has no verified transfer, secure wipe or factory reinitialization procedure. If the handle must be free of earlier data before reuse, we cannot certify that condition. [Ownership work](https://github.com/qayshp/hum-local/issues/7) · [Recovery work](https://github.com/qayshp/hum-local/issues/8)

## Check the connection

Bring one known handle close, keep competing clients disconnected and allow Bluetooth access. Start in the local app or scanner. The tools connect directly from their own lists. They have no separate pairing step in system settings. For a rechargeable handle, try scanning on the charger first. If the brush is asleep, use its ordinary power button and stop the motor before starting a timed observation.

For the Windows preview, open PowerShell in the extracted folder. Run the scan first, then replace `BRUSH_ID` in the second command with the selected `identifier` from this computer.

```powershell
.\hum-local.cmd scan --seconds 20
.\hum-local.cmd info BRUSH_ID
```

From a [Python installation](../README.md#python-quick-start), use these equivalents.

```sh
python -m hum_local scan --seconds 20
python -m hum_local info BRUSH_ID
```

The scan lists handles advertising the normal device service. The information check connects and sends queries for versions, name, battery and pending count. On a Classic handle it opens and closes a file session without selecting, downloading or erasing a recording. It sends no clock, profile or ownership settings. It cannot tell whether a brush has ever been paired or who used it. [Current inspection limits](https://github.com/qayshp/hum-local/issues/3) If you need to compare a **known** handle with your own inventory, add `--serial` and keep the output private. If you cannot tell two handles apart, move the other one out of range and scan again.

| Observation | What it tells you |
| --- | --- |
| No result, an unknown model or a connection timeout | Check power, Bluetooth permission and competing devices. Scan again nearby. Parts of an advertisement may arrive separately. If still unclear, stop at standalone use. This does not diagnose an ownership lock. |
| Model 6, normal firmware and readable details | This matches the Hum Electric HE1 family. Windows read three HE1 handles on firmware 2.0.18 and hardware 3.2, including two previously configured handles and one reported never paired to a phone. Factory state was not independently verified. |
| Model 7 or missing model data | Code 7 can mean Hum Battery or another product. Check the label. The Android preview specifically looks for HE1. Avoid HE1-specific operations on unidentified hardware. |
| Pending count is zero, positive or unavailable | Zero means no pending files of the queried type at that moment. A positive number says nothing about who brushed. An error or missing result leaves the count unknown. None of these reports lifetime use. |

[Physical observations and roster checks](bluetooth.md) · [Hardware and pairing history](clock-calibration.md#read-a-handles-motion-calibration) · [Information queries](../hum_local/device_info.py)

## Choose a local coach

| Platform | First check |
| --- | --- |
| [Windows preview](windows-quickstart.md) or [Python desktop](../README.md#try-the-local-coach) | Try **Coach demo.cmd** or `python -m hum_local demo`. For live use, **Coach.cmd** saves observations automatically. For an unsaved session, use **Garden.cmd** or `python -m hum_local.coach`. Choose your brush, select **Connect** and wait for **Ready**. |
| [Hum Coach on iPhone](iphone-coach.md#try-the-prototype) | Build from source with Xcode. Use **Try demo** without hardware. On a phone choose **Find nearby brushes**, select the handle, wait for **Ready**, then check **Family** while stopped. |
| [Hum Local Android preview](android-standalone-coach.md#connect-a-brush) | On ARM64 Android 15 or later use **Find brushes** to look for HE1. Coaching and scoring require your own verified Colgate Connect 2.27.0 XAPK. Discovery works without it. Skip stored recording controls when checking connectivity. |

Start with the physical button only after the coach is ready. Confirm that the timer actually moves and pauses with the motor. When finished, check the saved person and duration if recording was enabled. Treat a missed start or a disconnect as an incomplete observation. A timed cue tells you **where to brush next**. It cannot tell where you actually brushed.

## Keep two users' history separate

On Android, live coaching summaries include the brush name and no person field. Keep a separate private note of who used it and when. [Android history](android-standalone-coach.md#keep-a-local-history)

For live captures the desktop roster applies one person to a handle alias across **all** its rows. Reusing an old alias for another person can relabel earlier sessions in the viewer. Keep the old roster and files. For example, to start a separate set of future observations, choose an unused alias such as `blue-next` and use this command instead of the default coach launcher.

```powershell
.\runtime\python.exe -I -m hum_local.coach --identifier BRUSH_ID --profile blue-next --archive "$env:LOCALAPPDATA\HumLocal\captures"
```

From a checkout use `python -m hum_local.coach --identifier BRUSH_ID --profile blue-next --archive captures`. Map only that new alias to the new person in the [private roster](../README.md#keep-a-family-timeline). Use this alias on each subsequent run for that person. The default **Coach.cmd** launcher generates its alias from the computer's Bluetooth identifier. [Capture code](../hum_local/coach.py) · [Roster matching](../hum_local/timeline.py)

`--profile` selects the alias for live observations. A [SQLite archive](../hum_local/history_archive.py) derives its `hum-…` alias from the Bluetooth identifier stored inside it. Even a new archive for the same identifier gets the same alias. The timeline matches live folders by the roster’s handle `id`. The optional `bluetooth_id` is for [status checks](bluetooth.md#check-a-family-roster).

**SQLite archives in current source.** Start a new archive when a handle changes users. Open each archive without a roster to find its `hum-…` alias. Add an `archives` list to each person in your private roster. Replace the sample alias with the one shown for that archive. Paths resolve relative to the roster.

```json
{"people": [
  {"id": "person-a", "handles": [{"id": "blue"}],
   "archives": [{"file": "old.sqlite3", "handle_id": "hum-0123456789abcdef"}]},
  {"id": "person-b", "handles": [{"id": "blue-next"}],
   "archives": [{"file": "new.sqlite3", "handle_id": "hum-0123456789abcdef"}]}
]}
```

Reload the roster in the viewer or run `python -m hum_local.timeline --archive old.sqlite3 --archive new.sqlite3 --roster family-roster.json` from that folder. Handle-only rosters now leave archive rows without a person. Duplicate paths and mismatched handles raise errors. Update paths after moving files. Replacing a mapped file with another from the same handle reuses its assignment.

Leave mixed archives unmapped. Open mixed live captures without a roster. Regenerate previously exported CSVs from the original sources after correcting assignments.

**Windows preview 2** still applies handle assignments to all matching archives and ignores `archives`. Keep separate archive and roster pairs and open each pair separately in that version.

## Check whether a new brushing was stored

Only try this on your own handle with a known empty queue and a disposable test session. Record a successful initial count, disconnect all clients, run a 30–60 second brushing, stop and let the session finish. Reconnect and repeat `info`. A higher count supports local recording on this handle. It leaves timestamp accuracy, file readability and repeatability open. An unchanged count alone cannot identify the cause.

If dates on **new** recordings are wrong, see [clock setting and verification](clock-calibration.md#set-the-clock-on-one-brush). Setting the clock writes to the handle. It is optional and has no demonstrated ability to enable recording or repair previous dates. For a more involved test on a spare, see the [one-brushing trial](hardware-trial.md).

**Avoid resets as a discovery step.** Colgate's [older connection FAQ](https://shop.colgate.com/pages/colgate-connect) described app unpairing and troubleshooting. Its [rechargeable guide](https://shop.colgate.com/pages/hum-adult-smart-rechargeable-electric-toothbrush) describes a long button hold as a reset. Neither establishes what happens to pending files, the clock or owner settings. Hum Local has no verified need for that operation.
