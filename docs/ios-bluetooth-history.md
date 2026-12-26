# Bluetooth interfaces across the Colgate Connect iPhone releases

The survey covers all 71 external version IDs listed by the US account on December 2, 2026. The delivered packages span 62 version/build pairs from 1.0.2 (2) to 2.20.0 (69065) and 62 distinct Bluetooth SDK executable fingerprints. Every inspected SDK has an arm64 slice with encryption flag `cryptid=1`. All 71 contain readable names for file retrieval, record retrieval, raw motion and local stored-brushing processing. Each external ID has its own row in the evidence. [Per-download Bluetooth inventory](../evidence/ios-bluetooth.tsv) · [Firmware downloads and recovery](firmware.md)

## Changes visible in the delivered SDKs

These milestones use the marketing version and build from the delivered iPhone payload. Each row identifies the first observed build with the listed change in this collection.

| Delivered version (build) | Change visible in the iPhone package |
| --- | --- |
| 1.0.2 (2) | The earliest delivered payload already contains the file and record retrieval interfaces, raw sensor and control characteristic getters, and a local stored-brushing processor. `NRFToothbrushConnection` has file and record characteristics. `KLTB002ToothbrushConnection` has record notification and pop characteristics. |
| 1.1 (23) | `KLBLEStoredBrushingFileRetriever` gains the named method `isBrushingCorrupted:`. `NRFToothbrushConnection` gains `ping:`. The names leave the validation algorithm and ping command bytes unresolved. |
| 1.2 (3870) | The stored-file retriever’s initializer changes from `initWithFilesServiceController:fileType:weightFile:` to `initWithFilesServiceController:brushingSession:fileType:weightFile:`. The latter explicitly accepts a brushing session along with a weight file. |
| 2.0.8 (50715) | `SLToothbrushConnection` appears alongside the existing PQL and NRF paths. It subclasses `KLBLEToothbrushConnection` directly and implements its own characteristic-discovery callback and `fileDataCharacteristic` getter. |
| 2.4.2 (56649) | `NRFToothbrushConnection` adds named uptime and streak requests and a streak subscription. The archive identifies the interface but supplies no measured hardware responses for these requests. |
| 2.6.1 (58590) | `NSBluetoothAlwaysUsageDescription` appears in the main `Info.plist`. Earlier releases already package both the Always and Peripheral descriptions in localized `InfoPlist.strings` and declare the `bluetooth-central` background mode. |
| 2.9.1 (62272) | The transport executable moves from `ToothbrushSDK.framework/ToothbrushSDK` to `KLToothbrush.framework/KLToothbrush`. Its file, record and sensor interfaces are present on either side of this change. |
| 2.11.1 (65001) | The preceding 2.10.3 package includes `PQLToothbrushConnection`, its NRF superclass and its discovery callback. These PQL labels drop out of the surveyed transport image. The NRF and SL paths continue through 2.20.0. |

## Stored sessions and live motion

Function-start labels in the arm64 Bluetooth SDKs from 1.0.2 (2) and 2.20.0 (69065) identify separate `KLBLEToothbrushConnection` sensitivity and magnetometer-calibration methods, `KLBLESensorsServiceController.calibrationMatrix`, and `KLBLEStoredBrushingFileRetriever.processBrushingFromFile:`. The later image also names `getUptimeWithCompletion:failure:`. These labels distinguish the live configuration and stored file paths. Their relationship to a shared clock remains unverified. [Host timing and paired capture](hardware-trial.md#capture-live-motion-during-the-same-trial)

The iPhone transport SDK contains two ways to retrieve stored brushings. In the file interface, `KLFilesRetrieverService` has separate methods named `countFiles`, `selectNextFile`, `retrieveSelectedFile`, `createFileFromChunks` and `eraseSelectedFile`. The record interface has two protocol classes. Both `KLBLEStoredBrushingProtocolV1` and `KLBLEStoredBrushingProtocolV2` name operations to get and pop the next stored brushing. V1 has `sendGetNextChunkCommand`. V2 has `sendGetNextPacketCommand`. The independent names for retrieval and removal make queue consumption a testable behavior. Method names alone leave the order of those operations, the bytes on the wire and the brush's response open. [Per-download Bluetooth inventory](../evidence/ios-bluetooth.tsv)

Across all 71 deliveries, the readable method names in `KLFilesRetrieverService`, `KLFilesServiceController`, and the `KLBLECommand` file category have the same file interfaces. They include `selectNextFile:characteristic:completion:`, `getSelectedFileWithCharacteristic:completion:`, `eraseSelectedFileWithCharacteristic:completion:`, and a separate erase-all operation. The readable labels yielded no alternate skip, seek, or indexed file selector. The no-argument method `startRetrievingNextFile` names another retrieval cycle. The [physical Windows run](android-ble.md#physical-he1-transfer-on-windows) repeated the same file. What happens under the stock iPhone sequence remains unverified. The shipped packages yielded no identifiable brush firmware image. [Android command bytes and two-record trial](android-ble.md#checking-whether-selection-can-reach-a-second-record)

| Interface in the iPhone SDK | Relationship to the existing Android and hardware evidence |
| --- | --- |
| Raw-data, detection, stream-control and calibration-data characteristics | Android service 01 covers motion and streaming. To test whether iOS uses the same stream, compare the UUID of the subscribed characteristic, the write that starts streaming and the resulting sample layout during one guided brushing. |
| Versions, parameters and connection-interval characteristics | Android service 04 exposes device information. The existing Windows client read firmware 2.0.18 and hardware 3.2 on [four HE1 handles](bluetooth.md#four-he1-handles-on-windows). An iPhone trace can match those transactions to the actual discovered UUIDs. |
| Record-status, record-notification and pop-record characteristics | Android service 05 has a legacy count, indication and command interface. Both iOS record variants name a pop operation. Neither the names nor the Android layout establishes which record variant an iPhone selects for a given firmware. |
| File-command and file-data characteristics | Android service 06 separates commands/replies from file data. The iPhone SDK exports separate getters on `NRFToothbrushConnection` for these two characteristics and for the legacy record-notification characteristic. The delivered SDK links `KLBLEStoredBrushingFileRetriever` to a local brushing-processing framework through an import of `KLKMLStoredBrushingProcessor`. |

Apple's Objective-C class metadata identifies `NRFToothbrushConnection` as the superclass of both `NRFElectricToothbrushConnection` and `NRFBatteryToothbrushConnection`. This puts both file and record interfaces in the shared class hierarchy. Connecting a specific retail model, observing service discovery and capturing its sync would establish which implementation iOS actually uses. [Android protocol trace](android-ble.md) · [Windows handle observations](bluetooth.md)

## Verification on a handle

This is a proposed test of the original Colgate app. Its [US account deadline](retirement.md) has passed, so a sync may no longer be possible. Use a spare device with disposable data. For everyday use and local clients, see [setting up a new or previously used brush](brush-setup.md).

Use a known handle with an empty queue and record one disposable phone-free brushing. Verify the count first, disconnect the existing local reader, then let the official iPhone app sync. Capture service discovery, notification subscriptions, command bytes and the timing of any pop or erase. Read the count again after the phone disconnects. Comparing the count and the first queued item before and after a sync tests whether firmware retained the record. Keep the capture and radio identifiers private. A separate guided trial can compare the raw-data subscription and stream-control writes with the Android motion trace. [Existing count and file readers](bluetooth.md) · [Android live scoring](live-zones.md)

Use the offline trace reader to identify file commands, match a captured transfer with a saved file by digest, and separate motor state from raw motion packet counts. [PacketLogger and Android snoop log workflow](att-trace.md)

## Reproduce the survey

This survey used Python 3.9.6 and the command-line tools from Xcode 27.2 (27B52) on macOS. Supply the locally acquired iPhone IPAs. The analyzer reads the external version ID from the archive’s Store metadata and the version and build from the main app’s `Info.plist`. Different Store IDs can identify packages with identical version and build labels. [Bluetooth inspection script](../tools/inspect_ios_bluetooth.py)

```sh
python3 tools/inspect_ios_bluetooth.py "$ARCHIVE_DIR"/*.ipa \
    "$FIRST_THREE"/ColgateConnect-*.ipa \
    > ios-bluetooth.tsv
```

Each TSV row identifies the binary path inside the IPA. The script resolves its bundle's `CFBundleExecutable`, selects the arm64 slice where available and fingerprints the selected slice. `xcrun dyld_info -function_starts -imports` supplies local Objective-C method labels and external dependencies. `xcrun otool -oV` supplies class and superclass pointers. `xcrun otool -l` identifies the encrypted range. The literal UUID check searches the rest of that one transport executable for the Android UUID node `cfb64e5c34e0` as ASCII, UTF-16 or six bytes in either order. A zero means that check found no match. All 71 checks returned zero. The check cannot resolve a UUID built at runtime or stored inside an encrypted range. The names in the table are exact readable methods or properties, and a dash denotes no matching label in the inspected image. [Android UUID family](android-ble.md)
