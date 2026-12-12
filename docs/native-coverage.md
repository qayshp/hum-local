# Coverage from a processed brushing

If you have **processed surface data** from a saved session, Hum Local can read its recorded times offline. For a complete version-1 session with all 16 zones, it can also calculate a percentage using the Android default goal. The calculation needs no Colgate account or app. Keep the original score separately. Your settings and the app's displayed score may differ.

A **raw Classic recording** contains motion features and activity flags. Assigning zones requires a model. An offline ARM64 Android lab ran the trained HE1 model from archived Colgate Connect 2.27.0 on synthetic recordings. Earlier comparisons used the 2.16.0 and 2.27.0 native engines with invented model inputs. Neither experiment establishes accuracy on real teeth. [Replay with the archived model](android-offline-scorer.md) · [Comparison with invented inputs](native-replay-coverage.md#run-the-complete-native-scorer-on-an-invented-recording)

## What the coverage percentage means

With the native default of five seconds per zone, sum the pass durations in each of the 16 zones and cap each zone at 100%. The overall percentage is the arithmetic mean of those 16 percentages, rounded to the nearest whole percent with halves rounded up. One fully brushed zone therefore gives 6% overall. A 2.5-second pass and a 3.5-second pass in different zones give 8%. In the same zone they give 6%.

The [native JSON fixture](../tests/fixtures/native-processed-v1.json) contains synthetic passes in the lower-left molar chewing surface and upper-front inside surface. The native calculator returned 2,500 ms at 50% and 3,500 ms at 70%. The other fourteen zones each returned zero. The reported whole-mouth coverage was 8%. The pass timings were supplied for this test. They provide no evidence about how a particular brush assigns anatomical zones.

Each of the [28 native reference cases](../evidence/native-coverage-default.json) queried all 16 zone percentages. The sixteen isolated-zone runs credited only the supplied zone. An asymmetric run spanning all zones averaged exactly 65.5% and returned 66%. The native calculator also rounded 0.5% to 1% and 2.5% to 3%.

Android's `vo0.b` passes a configurable goal to `CheckupCalculatorConfig.setGoalDurationPerZone16`. The default in `vo0.i$a` comes from `KMLModule.getDefaultGoalDurationPerZone16Milliseconds()`. Changing an input JSON zone's `expected_time` from 50 to 100 did not change the checkup that used the default configuration. Re-serialization restored 50. An archive without the account's configured goal supports a default-settings estimate.

## Input identity and time units

The native serializer's version-1 root has integer `version`, an array named `capabilities`, and 16 case-sensitive zone names. Each zone has `passes` and `expected_time`. Look for these data in a [recovered iPhone row](ios-local-history.md) or [saved Android database](timeline-android-room.md). The [account PDFs examined](export-fields.md) contained no brushing sessions.

`effective_time` uses tenths of a second. The complete session timestamp and duration are separate arguments to the native JSON reader, in Unix seconds and milliseconds. Preserve the raw `pass_datetime` value in an archive. When the test supplied 60, the native pass getter returned 6,000 despite the getter name `getStartTimestampInSeconds`. A separate trial supplied 17,000,000,000, a plausible modern epoch timestamp in deciseconds. The native pass getter returned 1,700,000,000,000, and the writer serialized −179,869,184. Inferring an absolute calendar date from that field alone would be unreliable.

In Android 2.27.0's native pass-construction routine, an assigned range beginning at sample 6 produces `pass_datetime: 30` (3 seconds into the supplied half-second sample sequence). The result carries the session's epoch timestamp separately. The converter assigns durations from the half-open sample ranges. Repeated visits to one zone remain separate passes. The test starts after classification with synthetic assignments. It establishes the origin for this construction path and leaves the origin of older imported payloads and alignment with pauses in the original raw file open. [Native pass timing comparison](native-replay-coverage.md#reproduce-the-timing-of-assigned-passes)

Use `--passes` to keep the saved values from a supported processed session or iPhone Realm row. Supply one JSON object per file. The CSV groups passes by zone, gives each pass its saved position within that zone, preserves the original integer `pass_datetime`, and converts `effective_time` to milliseconds. Try the synthetic fixture below for an 8% default checkup.

```sh
python -m hum_local.surfaces tests/fixtures/native-processed-v1.json --checkup
python -m hum_local.surfaces private/session.json --passes > private/passes.csv
```

## Replaying the calculator

Run the repository's [native comparison tool](native-replay-coverage.md) to repeat all 28 cases and check the exact serialized fixture against your own local copy of the signed release.

The experiment used Unicorn 2.1.4 and pyelftools 0.33 to execute the ordinary serializer, reader and calculator functions in the same Android 2.27.0 ARM64 library identified in [the stored-file study](stored-files.md). A supplied session start of 1,700,000,000 and duration of 120,000 ms came back through the public checkup getters unchanged. No sensor classifier was invoked. These are the equivalent Java calls in an environment where the vendor's matching native library and Java API are already available.

```java
ProcessedBrushing parsed = ProcessedBrushing.fromJSON(json, 1700000000L, 120000L);
String serialized = parsed.toJSON();
CheckupCalculatorConfig config = new CheckupCalculatorConfig();
CheckupCalculator calculator = new CheckupCalculator(config);
Checkup checkup = calculator.computeCheckup(parsed);
int wholeMouth = checkup.getCoverage().value();
for (MouthZone16ZoneCheckupPair pair : checkup.getCheckupByZoneVector()) {
    MouthZone16 zone = pair.getFirst();
    ZoneCheckup value = pair.getSecond();
    System.out.println(zone + " " + value.getCoverage().value()
            + "% " + value.getDurationInMilliseconds() + " ms");
}
```

To reproduce the fixed cases, start with a serialized empty 16-zone brushing, or clear each zone's pass array in the fixture. For the standard trials, append each pass from `passes_ds` to its named zone with its supplied duration and a synthetic `pass_datetime` of 60 times the zero-based pass index. For `custom-expected`, also set the first zone's `expected_time` to 100. The `unix-seconds` and `decisecond-epoch` probes instead use 1,700,000,000 and 17,000,000,000 for their single pass timestamp. Use the same default config and external session times for every case. Compare all zone getter percentages to `nonzero_zone_percent`, with absent entries treated as zero.

The native calls used the 16-zone constructor at `0x230368`, `ProcessedBrushing16.toProcessedBrushing` at `0x1afdc8`, `ProcessedBrushing::toJSON` at `0x49722c`, `ProcessedBrushing::fromJSON` at `0x496b60` and the SWIG calculator entry at `0x1dc00c`. The compact fixture is the byte-for-byte output of the native writer after reading the two-pass synthetic input, with a final newline added for storage.

## Where the raw-file path still depends on Colgate

The recorded-file reader in `yt0.z$i.d` passes header and payload bytes to `StoredBrushingProcessor.processBrushing`. Factory `ut0.a.b` requires the model-specific RNN weight vector, angle configuration, KPI speed configuration and zone validator. The Android implementations `zu0.l`, `wo0.b`, `zu0.i` and `zu0.s` obtain their inputs through the app's KolibreeGuard and Android context. The application checks for missing providers. Classifier output is available through `ProcessedStoredBrushing.getProcessedBrushing()`, `ProcessedBrushing16.getBrushingPass(MouthZone16)`, and the serializer used above.

The manifest exposes the stock app UI and a system-bound companion-device service. An independently built lab APK can process an original file with the archived trained model in its own sandbox. It uses the original app's packaged Java and native code through ordinary Android file and resource loading, and requires a local copy of the pinned release. An independent scorer would still require compatible model resources or labeled motion trials and held-out evaluation. [Offline stored-brushing scorer](android-offline-scorer.md)

In the stock 2.27.0 path, the reader validates the trailing CRC separately, then loads the file header and payload into the `ShortVector` accepted by `processBrushing`. The Java byte-to-short conversion sign-extends each byte. A stock-app interoperability test could reproduce that transfer using an isolated virtual HE1 peripheral and Android's emulator Bluetooth transport. It requires reaching the stock app's ordinary brush setup and sync screen. A successful transfer followed by a uniquely dated check-up would establish that the app can process the synthetic file offline. Establishing anatomical accuracy would require independent observations of a real brushing. [Reader and file framing](stored-files.md) · [Bumble's Android emulator transport](https://google.github.io/bumble/platforms/android.html)

The English enrollment resources across all 38 archived forms state that brushing statistics require an email address. The visible skip options traced in later builds refer to shopping or connecting the brush later. Signed 2.16.0 and 2.27.0 reached onboarding in fresh offline Android guests before the retirement screen took effect. The 2.16.0 welcome and email screens led only to the account path in the controls exercised. With a simulated local date of December 12, 2026, 2.27.0 showed the retirement screen and cleared local app data on Back. Access to sync on an already signed-in installation after retirement remains unverified. The synthetic HE1 fixture passed discovery and complete file transfer over Google's Netsim with a test client as the receiving central. [Emulator observations](android-retirement-test.md#observed-launches) · [Stock Android replay fixture](bluetooth-lab.md#stock-android-replay-fixture)

### Model resources in the Android archives

In signed 2.27.0, provider `zu0.l` selects the bundled CE2 GRU 3.0.6 resources for both HE1 (Hum Electric) and HB1 (Hum Battery). The stored-brushing factory calls `zu0.s.b`, which supplies the packaged e2 variant of the 1.8 zone validator. The other inputs are the packaged KPI angle and speed configurations. Resource provider `p21.b.e` opens two Android `Resources.openRawResource` streams in `classes4.dex`, at `0x342488` and `0x3424ae`, and `p21.b.f` reads application string resources. The traced constructors receive application context and use these resources, with no network or account-token dependency in that chain. The separate live factory `se0.k.a` can read a locally stored user validator through `zu0.o.b` and accepts an empty value when the file is absent. The stock Android 2.27.0 launcher still diverted to the retirement screen in a disposable offline emulator at the cutoff. A route from a stock installation through that screen to the local scorer remains unverified. [Android native library fingerprint](android-releases.md) · [Android resource API](https://developer.android.com/reference/android/content/res/Resources#openRawResource(int)) · [Android retirement test](android-retirement-test.md)

All 38 archived Android delivery forms contain byte-identical copies of the CE2 GRU pair and the angle and speed configuration pairs. The earliest 13 forms, through version 2.5.0, contain the 1.6 e2 and 1.7 restricted validator pairs. The 25 forms from 2.6.0 onward contain both 1.8 validator pairs. The M1 GRU pair appears in the first 20 forms, through 2.11.0. The inventory checks each package against the previously verified archive digest and records the resource names, lengths, and SHA-256 values. [Resource fingerprints](../evidence/android-model-assets.json) · [Signature-verified archive inventory](android-archive-inventory.md)

```sh
python tools/inventory_android_models.py PATH_TO_ARCHIVES --json evidence/android-model-assets.json
```

### Training examples in the Android archives

A separate ZIP inventory covered the 38 base APKs and 369 configuration splits in the same collection. It searched member names for training, dataset, ground truth, labels, telemetry and motion-sample terms and common data formats, including CSV, JSONL, NumPy, SQLite and TFRecord. The four entries with matching data-file suffixes contain Unity metadata, .NET resources or time-zone data. Of the 33 distinct JSON paths in `assets/` and `res/raw/`, 31 held animation data, one held game version numbers and one was empty. One version of an animation file was also empty. The scan also reviewed raw resources and extensionless files in those directories. It found no identifiable labeled brushing trials. The result covers identifiable files and readable formats. [Android archive inventory](android-archive-inventory.md)

### Public SDK availability

Kolibree announced a developer SDK beta in 2015. A 2017 game-jam repository shows its use with the earlier Ara brush. Its source establishes no compatibility with HE1 or HB1. Searches of the public Android and iOS package registries found no supported distribution of the Hum CE2 model or compatible local SDK. Baracoda describes its role in developing Hum and provides a partnership inquiry. Whether that route can provide an SDK for independent local use remains unverified. [Kolibree's SDK announcement](https://kommunikasjon.ntb.no/pressemelding/6200941/kolibree-announces-that-its-application-program-interface-is-open-to-third-party-developers?publisherId=90063) · [Ara example](https://raw.githubusercontent.com/cl4nk/Kolibree_Game_Jam/master/Assets/KolibreePlugin/Examples/Scripts/AraController.cs) · [Baracoda's Hum case study](https://baracoda.com/resources/customer-stories/colgate)

### Comparison with iPhone and Watch packages

Every file in the `ConfigFiles` and `GRUWeightFiles` folders of the iPhone and Watch `KLKML.framework` packages across the 71 archived iOS deliveries uses an `.enc` or `.iv` suffix. Comparing the packaged ZIP entries by byte length and SHA-256 yielded no exact match for any of the 16 Android 2.27.0 model or configuration files. The CE2 3.0.6 model file is 328,560 bytes on each platform. In Android 2.27.0 it hashes to `0306ade489afbd8fd9003c2fd75105b2363290ab043f7e60def59e8f5fc32822`. On iPhone it hashes to `a958b9269b724bc244f5f2113893ff03327918c9c29f6858a6e7da73c5ea23e3` across 66 deliveries from 1.2 through 2.20.0. The companion files also differ. The comparison establishes distinct packaged bytes. Equality of the underlying trained weights remains unverified. [iPhone archive inventory](ios-release-history.md) · [iPhone framework resources](ios.md)

Hum Coach can record guided iPhone motion for offline replay through the archived Android model. A synthetic iPhone capture spanning all 16 prompts was replayed through the original Colgate Android engine. The replay provides the model's guesses and feedback for comparison with independent observations of which surfaces were actually brushed. A native reuse path for the Colgate iPhone model remains unverified. [Replay an iPhone capture](live-zones.md#replay-a-guided-iphone-capture)
