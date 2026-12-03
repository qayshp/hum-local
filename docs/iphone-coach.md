# Hum Coach for iPhone

Hum Coach provides a two-minute timer with four timed area prompts. It starts counting when it observes the brush motor turn on, holds the timer during a pause, and records completed observations on the phone. The local history distinguishes brushes by their iOS Bluetooth identifiers. The coach runs without a Colgate account or service.

## Try the prototype

Open [`ios/HumCoach.xcodeproj`](../ios/HumCoach.xcodeproj) on a Mac with Xcode. Select the **HumCoach** scheme and an iPhone simulator, then run the app. Choose **Try demo** to see the area prompts, a pause and resume, and the two-minute completion screen. The demo takes about 17 seconds and has a separate practice state. History only records completed observations from a brush.

The target requires iOS 17 or later. To run on an iPhone, add your Apple account to Xcode, select a team in the app target's **Signing & Capabilities** settings, and choose your connected iPhone as the run destination. [Apple's Xcode instructions](https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices)

1. Close Colgate Connect on phones that can connect to the brush. Wake one nearby handle.
2. Select **Find nearby brushes** and grant Bluetooth access. Select the brush in the list. A short suffix helps distinguish otherwise identical names.
3. Wait for **Ready. Start your brush.** Start the motor using the brush's own button.
4. Follow the highlighted area. The schedule uses 30 seconds per area. Select **History** to see saved motor time after a completed observation.

Moving the app to the background or losing Bluetooth ends the observation as interrupted. Timing covers only the part the phone saw while connected. The highlights are timed instructions. Coverage tracking and reading the brush's stored backlog still require separate validation and implementation on iPhone. [Live motion evidence](live-zones.md) · [Stored history tools](android-ble.md#keep-a-durable-archive)

## Bluetooth and local data

The app scans for the normal device service `04000000-a1d0-4989-b640-cfb64e5c34e0` and switches to ready after Core Bluetooth confirms the motor-status subscription on `02000004-55d0-4989-b640-cfb64e5c34e0`. It sends no brush configuration or file commands. The Bluetooth manager starts when you ask to find a brush. [Motor notification format](motor.md) · [Apple's Core Bluetooth documentation](https://developer.apple.com/documentation/corebluetooth)

Completed observations go to `brushings.json` in the app's Application Support directory. The file contains the local brush identifier, its displayed name, the host date when motor-on was first observed, and elapsed motor time. Demo runs and interrupted observations do not enter the completed history.

## Run tests

Choose an available iPhone simulator with `xcrun simctl list devices available`, then substitute its identifier for `SIMULATOR_ID`.

```sh
xcodebuild test -project ios/HumCoach.xcodeproj -scheme HumCoach \
  -destination 'platform=iOS Simulator,id=SIMULATOR_ID' \
  -parallel-testing-enabled NO CODE_SIGNING_ALLOWED=NO
```

Nine unit tests and one UI test passed with Xcode 27.2 on an isolated iOS 27.2 simulator. The unit tests cover packet decoding, quadrant boundaries, pause and resume, interrupted sessions, and persistence for two brushes with the same name. The UI test exercised the actual demo and history screens. An unsigned Release build also succeeded for the generic iPhone destination. Physical Bluetooth discovery and notifications remain unverified.
