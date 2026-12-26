# How Android guided brushing evaluates a mouth zone

**CoachPlus asks whether the handle angle fits the requested surface.** In Android 2.27.0 the returned zone is the most frequent prompt in the last 25 motion samples. Even when the angle fails, the callback names that prompt. The app can ask someone to check their position without knowing where the brush actually is. This path applies to Hum Electric (HE1) and Hum Battery (HB1) in the app. The [controlled replays](#compare-identical-motion-across-prompts) exercised HE1 only.

[Try the local HE1 angle check](angle-map.md) on desktop or iPhone. The [16 measured regions](angle-map.md#read-the-map) reproduce the Android defaults at sampled angles. The local coaches also screen for movement and withhold uncertain judgments.

## Trace in the signed app

| Step | Observation | DEX locator |
| --- | --- | --- |
| Motion | The common driver parses 20-byte BLE raw motion samples at 50 ticks per second. It applies three scale factors, axis offsets and magnetometer calibration. | `tt0.n2.i3`, `au0.b.a`, `nu0.c` |
| Local calibration | The Android initialization queries device parameters with `43` hex and reads three consecutive little-endian float32 scale factors after the first byte, in acceleration, gyroscope, magnetometer order. It reads the magnetometer matrix columns using `42 00`, `42 01`, `42 02` and its offset triplet using `42 03`. The four latter replies place three float32 values after two bytes. The stock raw parser suppresses samples until it has a rotation matrix. | `tt0.n2.g2/h2/V2/S2/T2`, `qt0.b.j`, `au0.b.a` |
| Native input | Android converts each sample to KML `RawData(milliseconds, gyroX, gyroY, gyroZ, accelX, accelY, accelZ)`. The timestamp is the sample time in seconds multiplied by 1,000. This input omits the magnetometer triplet. | `bt0.d.a`, `bt0.d$a.a` |
| Guidance | The session starts `SupervisedBrushingAppContext16` with a callback. For each sample it calls `addRawData(raw, pauseStatus, zoneController.currentZone)`. The app supplies the target from its current guidance sequence. | `oe0.c`, `oe0.c$b`, `qe0.e.l` |
| Feedback | `SupervisedCallback16.onSupervisedResult` receives `SupervisedResult16`, which exposes a zone, correctness flag, orientation angles, and an optional performance result. Normal CoachPlus feedback credits the zone when the correctness flag is true **and** the returned zone matches the current target. | `oe0.c$a$a`, `pe0.a.e`, `com.kolibree.kml.SupervisedResult16` |
| Summary | When the native context reports sufficient data, the app obtains `ProcessedBrushing16`, a checkup and updated zone-validator state. It has an explicit insufficient-data path. | `oe0.c.G` |

The constructor in `se0.k.a` takes recurrent-network weights, angle and speed parameters, user/default zone-validator inputs and a model flag. Constructor arguments alone overstate the role of the neural network in guided brushing. The [native branches](#from-motion-to-a-verdict) separate guided from free brushing.

**Smart Rhythm (LC1) uses time-based result processing.** The model predicate in `if0.i.m` selects LC1 and Pulse Adopt. In `se0.g.a` this selects `pe0.d`, whose own string representation is `CoachPlusTimeBasedResultProcessor`. It advances through the zone schedule using ticks and durations without examining the supervised zone result in `pe0.d.c`. The signed resource `guidedBrushing_noCoverageBrush_feedback` tells the user to follow the indicated zone. HE1 and HB1 take the default result processor `pe0.a`. Share the timer interface across these models and report motion-derived credit only on a model and workflow that has been validated.

The app also has a free-brushing path. Android class `fy0.l` passes motion and pause state to `FreeBrushingAppContext.addRawData` and retrieves a 16-zone result after `processFullBrushing()`. Its factory `cy0.a` takes the same kinds of model and validator inputs. The HE1 motion subscription in `wt0.x$a.W1` resolves the raw sensor and streaming-control characteristics. The inspected code supplies no evidence of a continuously reported anatomical zone on HE1's sensor fusion or detection characteristic.

In Android 2.27.0, the raw stream setter `tt0.n2.W` (`0x3f9e38`) and encoder `E1` (`0x3f75f0`) address service 01, characteristic 04. Motor status arrives on service 04, characteristic 02, while file retrieval uses service 06. The offline retriever observes the inactive session flag through `rm0.s.c` (`0x3d5174`) and `rm0.s$a.b` (`0x3d4d7c`). The app applies a 500 ms debounce in `rm0.s.b` (`0x3d5120`), whose timer replacement is in `w81.l$b.f` (`0x38a0d4`). Those paths establish separate controls and a host scheduling stage. Whether the firmware queues a Classic file while raw streaming is enabled, and how long that takes, require the paired hardware trial. [Paired hardware trial](hardware-trial.md#capture-live-motion-during-the-same-trial)

## From motion to a verdict

The following addresses are virtual offsets in the ARM64 `libkml_jni.so` pinned by [the replay loader](../tools/android-model-lab/replay.py). They describe this build. The lab uses the packaged defaults with empty user calibration. It does not exercise every configuration that may have reached a phone.

1. **Estimate the handle pose.** At 50 Hz the processor builds non-overlapping windows of 25 samples. The first 15 accelerations seed tilt relative to gravity. A Mahony filter combines gyro rotation and gravity feedback, carrying state across windows. It unwraps Euler angles before averaging. Yaw is relative and can drift. See `FeatureProcessor` at `0x2475e4`, initialization at `0x247b80`, update at `0x2485b4` and window builders at `0x25d384` and `0x24bf84`.
2. **Select the prompt.** `SupervisedBrushingProcessor<MouthZone16>::addWindow` at `0x25c434` calls `generateResult` at `0x25c0e0`. A histogram of the 25 supplied targets sets the result zone before validation. The highest count wins, favoring the lower numeric ID in a tie. The last pause status controls validation. A prompt change can therefore leave a valid match for the preceding zone.
3. **Check that one candidate.** `convertToZones16` at `0x4942ac` supplies a single zone. `ZoneAngleProcessor::compute` at `0x26cfb0` and `0x26c950` compares the mean roll and, where configured, pitch against that zone's reference points. It wraps angular differences across ±180°, scales each by the point's tolerances and tests the distance against a threshold. A point with no usable pitch scale checks roll alone. A match permits separate performance feedback. Yaw, correct speed and evidence of tooth contact are absent from this angle test.
4. **Build the saved passes.** The guided constructor at `0x25bda8` selects builder type 0. `BrushingBuilder::build` at `0x2400a0` removes pauses and clusters supervised features. Free brushing selects type 3 at `0x22b2a0` and takes the recurrent path through `GRU::guessMouthZones` at `0x264088` with 26-feature inputs and 16 scores. The guided callback and its normal whole-session branch bypass this inference. Guided processing at `0x25c6f0` can update personal angle references when the correct fraction among evaluated windows exceeds 70%. The lab discards updates between runs.

**What the screen counts.** In DEX 3, `qe0.d.b` orders 16 surfaces, starting outside the upper-left molars. `re0.d.l` and `qe0.f$b` divide the profile goal by the number of prompts, giving 7.5 seconds each for a two-minute goal. `oe0.c$a$a` retains the latest result. While playing, `CoachPlusViewModel.v9` and `oe0.c.d` can reuse that result on a 25 ms UI tick. A tick supplies no new sensor observation. `pe0.a` and `pe0.b` keep accepted and failed time separately. An initial mismatch can look good for up to one second with zero accepted time. The next area can appear after rounded progress exceeds 60% or total time exceeds the goal. Accepted time reaching the goal advances the prompt. A failed tick can also advance it after total time exceeds the goal by five seconds. `oe0.c.G/H` saves the processed checkup separately. A displayed highlight, UI time, callback match and saved pass can all differ.

**A separate closest-angle operation.** Android's `i00.a.a` constructs `AnglesAndSpeedAppContext` with default validator, angle and speed resources. `h00.g.m/h` supplies a candidate vector. The inspected exercises consume orientation and quality. No stock caller of `getOptionalClosestZone` was identified. At `0x2341d8` and `0x26d204` this operation looks only among the supplied zones and keeps the first minimum distance, including ties, without rejecting a poor fit. Supplying all 16 in two opposite orders tests that ambiguity. An unchanged answer still has no confidence guarantee.

**iPhone evidence.** In all [71 preserved iPhone deliveries](ios-release-history.md) from 1.0.2 (2) through 2.20.0 (69065), the arm64 symbol tables of the guided and test frameworks distinguish supervised raw input with a prescribed zone from free brushing. KLKML exposes `isZoneCorrect` and `mouthZone` separately. Starting with 1.10 (17705), 53 deliveries expose profile-specific zone-validator storage and enablement methods. The 2.20.0 English resources distinguish wrong-zone feedback from a timed instruction on brushes without coverage sensing. These are static observations from the main app's frameworks and localization. Profile enablement, the exact algorithm, timing and credit in the original iOS app remain unverified.

## Compare identical motion across prompts

Build the current [diagnostic APK in a disposable offline guest](android-offline-scorer.md#run-in-a-disposable-android-emulator). Use the same local verified archive, isolated serial and private output folder as for [ordinary replay](#replay-the-archived-live-model). The extra flag runs only on replayed motion. No Bluetooth, account or preserved installation is needed.

```sh
python tools/android-model-lab/live.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL \
  --fixture moving --compare-surfaces --output "$HUM_PRIVATE/moving-comparison.json"
```

The [probe](../tools/android-model-lab/SurfaceProbe.java) replays the same input under the supplied schedule and under each of 16 fixed prompts with fresh contexts. It checks that callback indices and orientations agree and that each fixed run returns its own zone. It also passes motion without prompts to two closest-angle contexts with opposite candidate order and to the whole-session free processor. The [host](../tools/android-model-lab/live.py) checks the input hash, ticks, feedback and all window boundaries. Inspect `updates[].angle_matches`, `nearest`, `nearest_reversed`, the processed data under `comparison` and the derived `surface_summary`. Use a new output filename for each run. Keep personal reports private.

**December 26, 2026.** Android 16 ARM64 on an Apple Silicon Mac, Android 2.27.0 (7002), Python 3.14.8, JDK 21 and lab changes based on `57c0646`. [Input hashes and aggregate observations](../evidence/live-surface-controls.json) cover seven synthetic controls. The final two columns apply [the same five-second calculation](native-coverage.md#what-the-coverage-percentage-means) to each processor's saved passes. Free processing here receives live raw packets without prompts. It is a different input path from decoding an offline Classic file.

| Fixture | Callbacks | Native correct / lab prompt credit | Compatible prompts per fully running window | Nearest changed on reversal | Guided | Free |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `moving` | 48 | 26 / 26 | 4–7 | 43/45 | 15% | 18% |
| `retargeted` | 48 | 0 / 0 | 4–7 | 43/45 | 0% | 18% |
| `boundary` | 48 | 23 / 0 | 4–7 | 43/45 | 6% | 18% |
| `stationary` | 48 | 22 / 22 | 5 | 45/45 | 13% | 0% |
| `paused` | 48 | 0 / 0 | unavailable | no running windows | unavailable | unavailable |
| `still-guided` | 240 | 75 / 75 | 5 | 240/240 | 31% | 0% |
| `tilt-sweep` | 240 | 63 / 63 | 3–8 | 18/240 | 34% | 14% |

- **Every one of 720 callbacks named a most frequent prompt.** In the first three runs only the targets changed. All fixed-target results, nearest choices and free processed data agreed across those runs. The boundary control alternated splits of 13/12 and 12/13 samples. In 24 windows the reported zone differed from the final prompt. All 23 correct results belonged to the earlier prompt, earning no end-of-window lab credit. The guided summary still counted 11.5 seconds on the upper front inside.
- **Ambiguity varies with pose.** The tilt sweep used four complete rolls and three pitch cycles between ±35° over 120 seconds. All 16 prompts passed somewhere. No window singled out one surface. In the still two-minute control, five upper surfaces each accumulated 7.5 seconds, with underspeed on every accepted callback. The schedules are imposed by the test. The stock UI could extend a prompt, so these percentages describe the engine under the supplied schedules.
- **Pause handling matters.** Histograms and order comparisons exclude windows containing any pause. The four short partly paused fixtures each have 45 fully running, two fully paused and one mixed window. The all-paused engine indicated readiness but free processing threw after removing pauses. The probe now skips final processing without a running callback and reports unavailable. A zero score requires actual processed data.

The original four ordinary replays retained their callback fields and metadata. Windows 11 ARM64 with CPython 3.12.10 reproduced all seven input hashes. The payload hash excludes nothing. For the motion-only comparison, remove `target_zone` from each sample and hash the ordered list as compact sorted-key UTF-8 JSON. [Synthetic regression tests](../tests/test_surface_probe.py) repeat both checks. No real brushing accuracy follows from these controls.

## Replay the archived live model

Build the [Android lab APK](android-offline-scorer.md#run-in-a-disposable-android-emulator) from the current source. Keep `HUM_PRIVATE` set to the same directory as in that build. Replace `SERIAL` throughout with the disposable guest verified in that setup. In the same offline ARM64 emulator, run the live replay with your local original 2.27.0 XAPK. The default fixture is an invented stream of 1,200 packets at 50 Hz. The replay feeds samples in order and records the feedback the original engine emits as it processes each window. The JSON report is written after the replay completes.

To exercise the input path through Android's Bluetooth stack and see cues during the test session, use the [Android Bluetooth coaching lab](android-bluetooth-coach.md).

```sh
python tools/android-model-lab/live.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL --output "$HUM_PRIVATE/live-replay.json"
```

The first result arrived on sample 25, at 480 ms on the supplied input timeline. The runtime then returned one result every 25 samples. In all four tests below, the reported zone followed the supplied target. Changing only the target changed the native correctness verdict for 26 results. The callback provides target-conditioned feedback. Anatomical zone detection still requires validation against observed brush positions.

| Fixture | Input | Feedback updates | Updates earning prompt credit |
| --- | --- | ---: | ---: |
| `moving` | Invented motion, four targets and a 1.4-second pause | 48 | 26 |
| `retargeted` | Same motion and pause, one different target | 48 | 0 |
| `stationary` | Constant acceleration and zero gyro, same targets and pause as `moving` | 48 | 22 |
| `paused` | Same moving packets, with pause set on every sample | 48 | 0 |

Pass any of the fixture names with `--fixture`. `prompt_credit` is the conjunction of the supplied running state, the returned correctness flag and agreement between the target and reported zone. All 22 credited stationary updates reported `Underspeed`. The archived scorer also reported a full result available in the all-paused trial. The brush's motor notifications supply separate evidence of whether it is running. The replay passes motion and pause state to the scorer, whose quality output includes a pressure flag even with no measured pressure input.

For a supplied input, pass `--motion` with version 1 JSON containing `accelerometer_scale`, `gyroscope_scale` and a `samples` array. Each sample contains the original 20-byte `raw_hex`, its `elapsed_ms` on a normalized motion timeline, a `paused` boolean and the prompted `target_zone` enum name. Use scale factors from the same handle. A Bluetooth capture or Windows motion log needs to be converted to this format with explicit target and pause information. In the invented fixture, the 16-bit sensor tick wraps while the supplied timeline continues in 20 ms steps. This verifies that the report retains the wrapped tick and input timestamp. It leaves the stock app's live clock handling and Windows receipt-time alignment unverified. [Capture original live packets](att-trace.md#save-live-motor-and-motion-evidence-from-an-existing-capture) · [Motion and calibration fields](clock-calibration.md#read-a-handles-motion-calibration)

The lab loads the original default HE1 providers and the standard E2 and restricted validators. Its empty personal calibration vector represents a fresh profile. A small callback class compiled against signature declarations receives the live results. The runtime loads the original SDK classes and the lab's callback implementation. It copies the feedback before releasing the native objects. A stock app installation, account and network connection were absent from the verified emulator. [Android in-memory class loader](https://developer.android.com/reference/dalvik/system/InMemoryDexClassLoader)

## Replay an iPhone motion capture

Use **Brush details → Motion trial** in Hum Coach to export a short trial on a single known tooth surface. Give the replay the actual surface used in that trial. For example, `UpIncExt` is the outside of the upper front teeth. Use the offline Android emulator and local XAPK from the scorer setup. [Record a motion trial on iPhone](iphone-coach.md#record-a-motion-trial) · [Offline emulator setup](android-offline-scorer.md#run-in-a-disposable-android-emulator)

```sh
python3 tools/android-model-lab/live.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL \
  --iphone-motion "$HUM_PRIVATE/hum-motion-capture.json" --target-zone UpIncExt \
  --output "$HUM_PRIVATE/motion-trial-replay.json"
```

The replay uses the original 50 Hz sensor ticks, including wraps and missing-sample gaps. It applies motor notifications in the order the iPhone received them and treats the brush as paused until the capture includes a motor-on notification in an active session. The report records the original capture's SHA-256, the chosen target, and whether the capture confirmed stopping the stream. This compares the archived model's output against a trial with a known target.

The production Swift encoder generated a synthetic capture with 1,200 motion packets, a wrapped sensor tick, one missing tick, and four motor transitions. The archived model in the MacBook's offline Android emulator replayed the file with 70 paused samples and returned 48 callbacks. The capture fingerprint in the replay report matched the original file. A physical HE1-to-iPhone motion trial remains pending.

## Replay a guided iPhone capture

For a recording made with **Surfaces → Record guided motion**, supply the capture file directly. The recorder includes the prompt that was active for each labeled motion sample. The replay uses those targets and drops only unlabeled packets at the start or end. The original capture still contains those packets. [Use surface-by-surface cues on iPhone](iphone-coach.md#use-surface-by-surface-cues)

```sh
python3 tools/android-model-lab/live.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL \
  --iphone-motion "$HUM_PRIVATE/hum-motion-capture.json" \
  --output "$HUM_PRIVATE/guided-motion-replay.json"
```

The report lists the recorded target transitions separately from the model's feedback. It keeps the capture fingerprint, motor pause state, and gaps between observed sensor ticks. Use a separate record of the surface you actually brushed when evaluating how accurately the classifier follows the prompts.

The production Swift encoder generated a synthetic guided capture with all 16 prompts. The offline Mac emulator replayed 6,074 labeled packets, including 75 paused samples, and returned 242 callbacks. The replay removed 12 unlabeled packets at the edges of its input, preserved a wrapped sensor tick and one missing tick, and retained all recorded target transitions and the original capture fingerprint. The single-surface replay still produced a byte-identical report for its earlier fixture.

Repeating that synthetic capture with `--compare-surfaces` on December 26 returned the most frequent prompt in all 242 windows. At 15 transitions the preceding prompt occupied 24 of 25 packets. Five were still judged correct for that earlier prompt. The lab credited 67 of 72 correct callbacks to the prompt active at the end of the window. Each fully running window matched between four and seven fixed targets. This was Android processing of a Swift-generated input. It does not establish the stock iPhone app's behavior.

## Estimate live handle angles without the archived app

The [portable estimator](../hum_local/live_orientation.py) needs only the raw handle counts and two sensitivity factors. It uses no Colgate assets or prompts. Create one `estimator = LiveOrientation(accel_scale, gyro_scale)` per continuous stream. Call `estimator.add(sample)` for each [ImuSample](../hum_local/sensors.py). Use mg/count and millidegrees per second per count. Call `estimator.reset()` on disconnect and when excluding pauses. A duplicate, missing or backward tick resets the filter. A normal 16-bit wrap preserves it. Zero initial gravity yields no estimate. The archive continues counting packets through gaps, so the comparison reports angular differences only until the first discontinuity.

For an authorized HE1 capture, review [motion streaming](../README.md#motion-and-scoring-experiments) and use a new private output path. The optional flag reads sensor sensitivity, starts the normal temporary motion stream and reports roll, pitch and relative yaw every 25 consecutive samples. An unknown packet breaks the window. Each estimate appears on its final packet in the JSONL file and on standard output with the first and last ticks. This command does not track the motor, select a recording or award brushing seconds.

```sh
python -m hum_local imu BRUSH_ID --hand right --profile trial --seconds 15 --orientation --out private/angles.jsonl
```

On the 240-window tilt sweep the maximum absolute angular difference from Android across all three axes was below 0.0001°. The earlier Swift fixture had only four directly aligned windows before the missing tick. Matching computed angles does not measure physical accuracy. Windows 11 ARM64, CPython 3.12.10 passed 55 focused tests including a simulated stream. The Mac passed 29 orientation, comparison and iPhone replay tests on CPython 3.14.8. Both Android variants built and verified locally. Physical streaming with this flag remains untested.

```sh
python -B -Werror -m unittest tests/test_live_orientation.py tests/test_surface_probe.py tests/test_iphone_motion_replay.py tests/test_surfaces.py tests/test_calibration.py tests/test_protocol.py
```

## Independent offline implementation

For [#18](https://github.com/qayshp/hum-local/issues/18), keep the timer as a fallback. Reuse the angle estimator, motor checks and [observer-labeled trial tools](labeled-trials.md#record-a-trial-from-the-desktop-coach). The existing Android lab can compare a proposed cue with the archived engine. Keep the vendor files local. The [personal model](labeled-trials.md#run-a-personal-surface-model-on-the-iphone) can generate a separate target-independent estimate.

First test an adult brushing the four outside molar surfaces in different orders over separate sessions. Hold the actual surface fixed while changing the prompt, then hold the prompt fixed while changing the observed jaw or side. Include still, paused and transition intervals as negative controls. Record the hand, handle, scales and ticks. Reserve entire sessions for evaluation and a different person before claiming transfer. Report the false-credit rate on deliberate mismatches, recall on matches, abstentions and response delay. Compare broad regions with exact surfaces. A rejected prompt alone never identifies the alternative. Keep the actual location unknown without independent evidence and preserve scheduled, estimated and saved seconds separately.
