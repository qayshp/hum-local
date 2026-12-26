# Colgate Connect after the US retirement deadline

**The December 11, 2026 deadline has passed.** Colgate set that date for the end of US support and account access for both Colgate Connect (formerly hum by Colgate) and hum kids. The notices asked users to request data **before** that date. Colgate says the toothbrushes still work independently. For powered brushing, use the handle's own button. [Colgate Connect retirement](https://shop.colgate.com/pages/colgate-connect-retirement) · [hum kids retirement](https://shop.colgate.com/pages/hum-kids-retirement) · [New and previously connected brushes](brush-setup.md)

The notices give no cutoff hour or time zone. Colgate says it will delete or anonymize personal information. We have no independent confirmation of when individual services went offline or which records remain. Plan without sign-in, cloud sync, in-app exports, guided sessions or game downloads. Colgate set December 1, 2026 as the last date for Connect reward redemption.

## Preserve the copies you still have

**Keep an older backup before creating a new one.** Leave the original app and its data in place. Avoid signing out, clearing storage, updating, reinstalling, changing the device clock or launching the app just to check availability. If a retirement screen is visible, avoid dismissing it to try to reach history.

- **Android** — In an offline Android 16 emulator set to December 12, backing out of Colgate Connect 2.27.0's retirement screen triggered Android's app-data clear. The test guest had no personal history. Clearing app data puts private databases at risk even without a network connection. This is a local calendar check, independent of the published service deadline: the installed build showed the screen offline when the emulator date crossed midnight UTC, so that behavior did not depend on an update arriving on December 11. [Reproduction and code](android-retirement-test.md)
- **iPhone** — The inspected 2.20.0 executable contains references to retirement and local data removal. We have no runtime confirmation of its trigger or effect. Start with a completed computer backup. [iPhone evidence](ios-features.md#retirement-and-retrieving-history)
- **Brush** — Keep competing apps disconnected. Connect historically synced pending sessions automatically, and the Android file transfer path requests deletion after retrieval. A brush's pending queue is separate from the phone's database. [File transfer evidence](android-ble.md#file-transfer-for-he1-and-hb1)

## Recover history from what you have

Start with the most complete local source you control. Save outputs in a new private folder. Compare known dates and profiles before assigning people or treating different sources as separate sessions.

| What you still have | What to do now | Limits |
| --- | --- | --- |
| iPhone or archived computer backup | Archive existing backups in **Manage Backups**. If needed, make a separate completed backup without opening Connect. Use [Finder on Mac](ios-mac-handoff.md#preserve-an-iphone-backup-first) or [Apple Devices on Windows](ios-local-history.md#run-recovery-in-windows). | One encrypted Finder backup yielded dates, durations, profile links and surface measurements. Check your own recovered rows. A newer backup may already lack the database. |
| Android database or a signed-in emulator | Keep a [snapshot or consistent database copy](export-fields.md#preserve-a-running-android-guest) with its matching journal files. Use the [local reader](timeline-android-room.md) if accessible. | A [restored 2.17.0 checkpoint](export-fields.md#offline-restore-on-the-mac) reopened the cached Journal offline. Direct database access remained blocked and completeness is unknown. |
| Saved check-ups, or a check-up already on screen | [Keep the original screenshots](save-checkup-screens.md) and transcribe only the values you can see. | A map image cannot supply exact time per surface. |
| Apple Health, a saved Watch database or weekly results emails | Look for [shared intervals](apple-health.md), [Watch records](ios-local-history.md#read-a-saved-watch-store) or [weekly figures](export-fields.md#recover-weekly-summaries-from-email). | A weekly average cannot reconstruct individual sessions. Intervals alone cannot provide a coverage map. |
| A Colgate personal-data PDF | Keep it privately as possible profile evidence. [What the PDFs contained](export-fields.md#what-the-emailed-request-returned) | All four tested Connect exports from one account omitted individual brushings. |
| Only the handle | [Check the connection and pending count](brush-setup.md#check-the-connection) if it is yours to inspect. Leave valuable queues intact. | [One physical transfer](android-ble.md#physical-he1-transfer-on-windows) repeatedly returned the same file. There is no verified way to recover a full backlog safely. Counts cannot recover earlier synced history. |

If local sources fall short, [Colgate's privacy notice](https://shop.colgate.com/pages/app-privacy) describes how to request a copy of information. [What to ask for](export-fields.md#request-a-broader-copy-from-colgate). No post-retirement response, record format or retention period has been verified here.

## How to interpret older instructions

The old Connect menu offered **Settings → Email me my data**. The separate camera-based hum kids app used **Parents → Account → Get my personal data**. Both notices described ten-minute links. These were pre-retirement options. A child who used a Bluetooth brush with Connect used the Connect data path. The [hum kids camera app](https://shop.colgate.com/pages/hum-kids-app) is outside Hum Local's Bluetooth support.

The [older Connect FAQ](https://shop.colgate.com/pages/colgate-connect) describes sync and brushing check-ups. Its pairing and sign-in instructions assumed an operating service. On December 11 a freshly signed-in Android 2.17.0 emulator displayed older sessions. That observation supports some historical retrieval at the time. It gives no assurance of access today. [Observed Journal activity and limitations](export-fields.md#history-observed-in-the-mac-guest)
