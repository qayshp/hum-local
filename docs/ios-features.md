# iPhone features across the Colgate Connect archives

The 71 US iPhone archives for `com.colgate.hum` contain three generations of Apple Watch brushing records, a HealthKit toothbrushing integration dating back to the earliest package, and a new local-data wipe interface in the last package. This survey used the delivered manifests, English resources, and readable native imports, exports and method names. Each version below comes from the app's own manifest. Several external IDs share a version and build. [Per-archive feature evidence](../evidence/ios-features.tsv) · [Release and fingerprint index](ios-release-history.md)

## Retirement and retrieving history

**2.20.0 (69065) is the only inspected build whose iPhone executable imports a local-data wipe method.** In `Payload/Colgate.app/Colgate`, the imports name `KLFoundation.AppDecommissionLocalDataWiper.wipe()`, its initializer taking an optional app-group identifier, and `AppDecommissioning.date`, `isDecommissioned()`, `latch()` and `isLatched`. The iPhone's `Frameworks/KLFoundation.framework/KLFoundation` exports those interfaces. This gives 2.20.0 a local mechanism relevant to preservation even if a phone is offline. The date used by the code, the conditions for calling it, the files affected and the result on any device remain unverified. The 2.19.0 listing announces a decommissioning message, and 2.20.0 announces a reminder. [Per-build symbol checks](../evidence/ios-features.tsv) · [Publisher's US release history](https://apps.apple.com/us/app/colgate-connect/id1505852279)

Every package has an English settings key for requesting data. Its label changes from **Get my data** to **Email Me My Data** in 2.0.2 (41097). The 2.20.0 English table also explains that the emailed link lasted ten minutes. **The US deadline to request data before December 11, 2026 has passed.** The [PDFs checked before retirement](export-fields.md#what-the-emailed-request-returned) contained account and profile details without session history. Preserve a [computer backup](ios-local-history.md) first and reserve app launch experiments for disposable data. [Official instructions and deadline](retirement.md)

The signed 2.20.0 main executable imports `BrushingSessionInfoProvider.checkupBrushingSession(withKey:)`, `KLProfile.dateOrderedBrushingsUntilNow`, and a 3D checkup view. `KLCore` exports the provider's initializer taking an `RLMRealmConfiguration` and `CheckupBrushingSession.surfacePerZone`. `KLKML` separately exports `computeZone16Checkups`. These interfaces establish a local data path for a saved checkup. The main executable and relevant frameworks have encrypted code segments in the delivered IPA. They supply no verified route from launch to the checkup without an account or after retirement. Android's observed cleanup behavior applies to the tested Android release. [Local iPhone database recovery](ios-local-history.md) · [Android retirement test](android-retirement-test.md)

## Apple Health, Apple Watch and the widget

| First inspected version and build | Package evidence | What can be established |
| --- | --- | --- |
| 1.0.2 (2) | `en.lproj/InfoPlist.strings` supplies `NSHealthShareUsageDescription` and `NSHealthUpdateUsageDescription`. The iPhone's `KLSDKCore` and `KLSDKFoundation` import `HKCategoryTypeIdentifierToothbrushingEvent`. | All 71 archives ship the English read/write purposes and link to Apple's toothbrushing category. The keys first also appear in the main `Info.plist` in 1.15.2 (28510). Inspecting only that manifest would miss the earlier evidence. |
| 1.4 (7653) | An iPhone `PlugIns/*.appex/Info.plist` declares `com.apple.widgetkit-extension`. | The first packaged WidgetKit extension predates the first Watch companion in this set. It is present in 63 archives through 2.20.0. |
| 1.5.2 (9211) | The `Watch/*.app/Info.plist` names the iPhone bundle as its companion. Its WatchKit extension imports `WCSession`, `HKCategoryTypeIdentifierToothbrushingEvent` and a `surfaceMetadataKey` from the app's foundation framework. | All 61 Watch-bearing archives include interfaces for phone communication and the toothbrushing event. The key name does not specify its value or which surface data a session writes to Health. The first 34 Watch packages require watchOS 6.0. The remaining 27 require watchOS 8.0 starting at 2.3.2 (55090). |

A HealthKit import establishes the event the app can address. An actual Health record depends on user authorization and a processed session. Colgate says that brushings performed after enabling the integration are eligible. [Apple Health and brushing exports](apple-health.md) · [Colgate Connect FAQ](https://shop.colgate.com/pages/colgate-connect)

## How the phone and Watch represent a brushing

Every inspected iPhone package contains a WebServices framework (`WebServicesSDK` or `KLWebServices`) with a Realm query for the last brushing for a game. Its exported Swift interface takes an `RLMRealm`. The same executable has the Objective-C methods `+[KLBrushing allMouthZoneNames]`, `-[KLBrushing durationMs]`, `-[KLBrushing healthKitUUID]` and `-[KLBrushing kmlJson]`. This ties the iPhone's brushing model to a specific local query and gives identifiable fields for matching a brushing to Health. Runtime access, field population, synchronization and recovery from a particular backup still depend on the actual device data.

The Watch extension carries a separate compiled Core Data model under its embedded WebServices framework. The table follows `NSManagedObjectModel_CurrentVersionName` in `WebServicesSDKLite.momd/VersionInfo.plist` and reads the properties of the `KLCDBrushing` entity in the corresponding `.mom`. These are shipped schema definitions, with no user records involved. [Complete property lists by build](../evidence/ios-features.tsv)

| First inspected version and build | Current Watch model | Brushing record evidence |
| --- | --- | --- |
| 1.5.2 (9211) | `WebServicesSDKLite_1` | Includes `date`, `duration`, `goalDuration`, `game`, `healthKitUUID`, `jsonData`, `isRemoteBrushing` and `rawUploadStatus`. |
| 1.15.2 (28510) | `WebServicesSDKLite_2` | Adds fields for the toothbrush model, serial and Bluetooth address. |
| 2.9.1 (62272) | `WebServicesSDKLite_3` | Replaces the `date` field with `createdByUserAt` and `endDate`. The Watch package still includes this model in 2.20.0. |

## Coaching, devices, rewards and feature removals

| Observed transition | Evidence and interpretation |
| --- | --- |
| 1.0.2 (2) | The iPhone bundles `KLSDKGuidedBrushing`, `KLSDKStats` and `KLSDKShop`. Its English resources name tilt and speed feedback, a weekly review, and applying smile points at checkout. The pairing screen text names E1, E2, Plaqless Pro and CM1. These are device names in shipped UI resources. Physical pairing and model-specific capabilities require a device test. |
| 1.0.5 (18) and 1.1 (23) | 1.0.5 is the first package with the measured Amazon Alexa linking prompt. 1.1 is the first with separate English labels for average **offline** brushing coverage and duration. The CM1 pairing subtitle drops out of the measured English table at 1.1. A localization change alone leaves device compatibility open. |
| 1.13.0 (23614) to 2.0.2 (41097) | A dental-visit Journal reminder appears in 1.13.0. By 2.0.2 the iPhone ships separate `KLSDKJournal` and `KLSDKWhitening` frameworks and an English whitening reminder. The main app display name changes from **hum by Colgate** to **Colgate hum** in 1.16.2 (34985), then to **Colgate** in 2.0.2. |
| 2.2.0 (53266) to 2.4.2 (56649) | The 2.2.0 release notes introduce multiple brushes per profile. The app's `Metadata.appintents/extract.actionsdata` begins listing `AddSymptomIntent` and `StartGuidedBrushingIntent` in 2.2.0. Colgate announced the at-home whitening LED kit experience in 2.3.2, then Pulse pressure feedback and whitening rewards in 2.4.2. The 2.4.2 package contains English feedback text for total overpressure. |
| 2.7.2 to 2.9.1 | The publisher describes improved Pulse pressure feedback in 2.7.2. In 2.8.0 (61031) it announces the notification center and home-screen streak tracking. That package adds `KLSDKNotificationsCenter` and has explicit English names for Pulse and Pulse Series 2. The selected SDK frameworks switch from `KLSDK…` to `KL…` names in 2.9.1. |
| 2.13.2 (66135) to 2.20.0 (69065) | The publisher removes enrollment of whitening devices for new accounts in 2.13.2, then removes Journal and whitening reminders in 2.15.0 (66807). The corresponding frameworks, Journal reminder text and whitening reminder text persist through 2.20.0. Both App Intent identifiers also persist. Their presence alone cannot tell an owner which screens or actions remain usable. |

The publisher dates in this section come from the version-specific release notes. A bundled string or framework can precede a feature announcement and can survive a feature removal. [Colgate's US version history](https://apps.apple.com/us/app/colgate-connect/id1505852279) · [Bluetooth and brush families](ios-bluetooth-history.md) · [Games and interactive activities](ios-games.md)

## Reproduce

On a Mac with Xcode command-line tools and Python 3.9 or later, run the following from the repository root with the licensed IPAs in a private directory. The tool uses each bundle's `CFBundleExecutable`, `xcrun dyld_info` and `plutil`. A dash means the specified check found no matching evidence. The exact English localization keys are listed in `TEXT_MARKERS`, and the TSV names the resource tables checked for each release. Only the public build identifier is used from `iTunesMetadata.plist`. [Feature inspector](../tools/inspect_ios_features.py)

```sh
: "${IPA_DIR:?Set your private archive directory}"
python3 tools/inspect_ios_features.py "$IPA_DIR"/*.ipa > features.tsv
cmp features.tsv evidence/ios-features.tsv
```
