# Hum Coach for iPhone

Hum Coach provides a two-minute timer with four timed area prompts. It starts counting when it observes the brush motor turn on, holds the timer during a pause, and records completed observations on the phone. The local history distinguishes brushes by their iOS Bluetooth identifiers. The coach runs without a Colgate account or service.

## Try the prototype

Open [`ios/HumCoach.xcodeproj`](../ios/HumCoach.xcodeproj) on a Mac with Xcode. Select the **HumCoach** scheme and an iPhone simulator, then run the app. Choose **Try demo** to see the area prompts, a pause and resume, and the two-minute completion screen. The demo takes about 17 seconds and has a separate practice state. History only records completed observations from a brush.

The target requires iOS 17 or later. To run on an iPhone, add your Apple account to Xcode, select a team in the app target's **Signing & Capabilities** settings, and choose your connected iPhone as the run destination. [Apple's Xcode instructions](https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices)

1. Close Colgate Connect on phones that can connect to the brush. Wake one nearby handle.
2. Select **Find nearby brushes** and grant Bluetooth access. Select the brush in the list. A short suffix helps distinguish otherwise identical names.
3. Wait for **Ready. Start your brush.** Start the motor using the brush's own button.
4. Follow the highlighted area. The schedule uses 30 seconds per area. Select **History** to see saved motor time after a completed observation.

Moving the app to the background or losing Bluetooth ends the observation as interrupted. Timing covers only the part the phone saw while connected. The highlights are timed instructions. Tooth-surface coverage still needs separate validation. [Live motion evidence](live-zones.md)

## Organize a family's history

1. Open **Family** from the coach or from **History** and add each person by name or nickname.
2. Connect one brush and check its name and short suffix. In **Family**, select a person under **Connected brush** while the motor is stopped.
3. Open **History** and use **Show brushings** to see all sessions, a person's sessions, or unassigned sessions. Use the **Person** control on a row to assign or correct it.

Multiple brushes can belong to one person. The coach records the person selected when it first sees the motor start. Change the assignment before the next brushing when a handle changes hands. Assign older observations and downloaded recordings individually after checking who used the handle at the time.

## Save a stored brushing

With a connected brush and its motor stopped, open **History → Save a stored brushing**. The app checks the Classic queue and attempts one file selection. It saves the exact received bytes after checking the file length and CRC32, then closes the file session and disconnects. The command sequence is limited to open, count, select, download, and close. Whether selection advances through the queue on a specific handle still requires a physical trial. [Classic file transfer](android-ble.md#file-transfer-for-he1-and-hb1)

Under **Saved from a brush**, a decoded Classic v2 row shows the brush's own timestamp and the motor-on time recorded in its activity flags. The app keeps other verified files with their original bytes available for analysis. Repeated bytes from the same brush count as one saved receipt. A locally timed observation and a downloaded recording can both describe the same brushing and remain visible in their named sections.

Use **Export original file** to save a copy for the desktop tools. The app suggests a `.brush` name for a decoded Classic file and `.bin` for an unfamiliar format. Original motion data can be inspected later. [Desktop archive and decoder](../README.md#read-stored-brushings)

## Bluetooth and local data

The app scans for the normal device service `04000000-a1d0-4989-b640-cfb64e5c34e0` and switches to ready after Core Bluetooth confirms the motor-status subscription on `02000004-55d0-4989-b640-cfb64e5c34e0`. The Bluetooth manager starts when you ask to find a brush. The separately selected stored-brushing transfer uses the Files service, `06000000-a1d0-4989-b640-cfb64e5c34e0`. [Motor notification format](motor.md) · [Apple's Core Bluetooth documentation](https://developer.apple.com/documentation/corebluetooth)

Completed observations go to `brushings.json` in the app's Application Support directory. Each entry contains the local brush identifier, its displayed name, the host date when motor-on was first observed, elapsed motor time, and the optional family profile ID. Demo runs and interrupted observations do not enter the completed history. Downloaded files have separate receipts in `stored-brushings`, including a SHA-256, the queue count at selection time, and the complete CRC-bearing frame. The family names, current brush assignments, and assignments for saved recordings live in `family.json` on that iPhone.

## Run tests

Choose an available iPhone simulator with `xcrun simctl list devices available`, then substitute its identifier for `SIMULATOR_ID`.

```sh
xcodebuild test -project ios/HumCoach.xcodeproj -scheme HumCoach \
  -destination 'platform=iOS Simulator,id=SIMULATOR_ID' \
  -parallel-testing-enabled NO CODE_SIGNING_ALLOWED=NO
```

Twenty-seven unit tests and two UI tests passed with Xcode 27.2 on an isolated iOS 27.2 simulator. The native suite covers live timing, brush handoffs, assignments in existing history, and family settings that survive a restart. It also checks file data arriving before the download acknowledgment, checksums, and saving the original bytes before closing the transfer. The UI tests exercise the demo and the family filters in History. An unsigned Release build succeeded for the generic iPhone destination. Physical Bluetooth discovery, notifications, and file retrieval remain unverified.
