# Coverage from a processed brushing

Android Colgate Connect 2.27.0 can turn a compatible stored brushing into a 16-zone checkup inside its app. The computation has two distinct inputs at different stages. Predicting the zone for each interval requires a model and motion features. Calculating coverage from already assigned zone passes requires only the processed brushing and checkup settings. The second stage was exercised with the shipped ARM64 library.

## What the coverage percentage means

With the native default of five seconds per zone, sum the pass durations in each of the 16 zones and cap each zone at 100%. The overall percentage is the arithmetic mean of those 16 percentages, rounded to the nearest whole percent with halves rounded up. One fully brushed zone therefore gives 6% overall. A 2.5-second pass and a 3.5-second pass in different zones give 8%. In the same zone they give 6%.

The [native JSON fixture](../tests/fixtures/native-processed-v1.json) contains synthetic passes in the lower-left molar chewing surface and upper-front inside surface. The native calculator returned 2,500 ms at 50% and 3,500 ms at 70%. The other fourteen zones each returned zero. The reported whole-mouth coverage was 8%. The pass timings were supplied for this test. They provide no evidence about how a particular brush assigns anatomical zones.

Each of the [28 native reference cases](../evidence/native-coverage-default.json) queried all 16 zone percentages. The sixteen isolated-zone runs credited only the supplied zone. An asymmetric run spanning all zones averaged exactly 65.5% and returned 66%. The native calculator also rounded 0.5% to 1% and 2.5% to 3%.

Android's `vo0.b` passes a configurable goal to `CheckupCalculatorConfig.setGoalDurationPerZone16`. The default in `vo0.i$a` comes from `KMLModule.getDefaultGoalDurationPerZone16Milliseconds()`. Changing an input JSON zone's `expected_time` from 50 to 100 did not change the checkup that used the default configuration. Re-serialization restored 50. An archive without the account's configured goal supports a default-settings estimate.

## Input identity and time units

The native serializer's version-1 root has integer `version`, an array named `capabilities`, and 16 case-sensitive zone names. Each zone has `passes` and `expected_time`. This is an app-side format. Whether a particular emailed export includes it requires inspecting that export.

`effective_time` uses tenths of a second. The complete session timestamp and duration are separate arguments to the native JSON reader, in Unix seconds and milliseconds. Preserve the raw `pass_datetime` value in an archive. When the test supplied 60, the native pass getter returned 6,000 despite the getter name `getStartTimestampInSeconds`. A separate trial supplied 17,000,000,000, a plausible modern epoch timestamp in deciseconds. The native pass getter returned 1,700,000,000,000, and the writer serialized −179,869,184. Inferring an absolute calendar date from that field alone would be unreliable.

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

The manifest exposes the stock app UI and a system-bound companion-device service. It exposes no supported operation for another app to import an archived brushing file and request a checkup. Practical routes for future work include obtaining an independently licensed vendor SDK and compatible model, or collecting labeled motion trials and validating an independent classifier on held-out sessions. Existing processed pass data can already be scored without either dependency.
