# How Android guided brushing evaluates a mouth zone

The archived Android 2.27.0 code evaluates the prompted zone on the phone for Hum Electric (HE1) and Hum Battery (HB1). The prompt itself is an input to the algorithm. Highlighting a scheduled area provides no evidence that the user brushed it. The [offline replay](#replay-the-archived-live-model) exercised the HE1 engine on invented motion, independently of access to the retired app.

## Trace in the signed app

| Step | Observation | DEX locator |
| --- | --- | --- |
| Motion | The common driver parses 20-byte BLE raw motion samples at 50 ticks per second. It applies three scale factors, axis offsets and magnetometer calibration. | `tt0.n2.i3`, `au0.b.a`, `nu0.c` |
| Local calibration | The Android initialization queries device parameters with `43` hex and reads three consecutive little-endian float32 scale factors after the first byte, in acceleration, gyroscope, magnetometer order. It reads the magnetometer matrix columns using `42 00`, `42 01`, `42 02` and its offset triplet using `42 03`. The four latter replies place three float32 values after two bytes. The stock raw parser suppresses samples until it has a rotation matrix. | `tt0.n2.g2/h2/V2/S2/T2`, `qt0.b.j`, `au0.b.a` |
| Native input | Android converts each sample to KML `RawData(milliseconds, gyroX, gyroY, gyroZ, accelX, accelY, accelZ)`. The timestamp is the sample time in seconds multiplied by 1,000. This input omits the magnetometer triplet. | `bt0.d.a`, `bt0.d$a.a` |
| Guidance | The session starts `SupervisedBrushingAppContext16` with a callback. For each sample it calls `addRawData(raw, pauseStatus, zoneController.currentZone)`. The app supplies the target from its current guidance sequence. | `oe0.c`, `oe0.c$b`, `qe0.e.l` |
| Feedback | `SupervisedCallback16.onSupervisedResult` receives `SupervisedResult16`, which exposes a zone, correctness flag, orientation angles, and an optional performance result. Normal CoachPlus feedback credits the zone when the correctness flag is true **and** the returned zone matches the current target. | `oe0.c$a$a`, `pe0.a.e`, `com.kolibree.kml.SupervisedResult16` |
| Summary | When the native context reports sufficient data, the app obtains `ProcessedBrushing16`, a checkup and updated zone-validator state. It has an explicit insufficient-data path. | `oe0.c.G` |

The native constructor takes model-specific recurrent-network weights, angle and speed parameters, user/default zone-validator inputs, and a model flag. Some configuration resources are packaged in the APK, including protected GRU, KPI and zone-validator assets. The normal per-sample call and result callback stay within the app and its on-device KML library. The separate Android replay prototype has run this path offline with the trained HE1 model. Stock-app onboarding and anatomical accuracy remain separate tests. See `se0.k.a`, `oe0.c.G` and `libkml_jni.so`.

**Smart Rhythm (LC1) uses time-based result processing.** The model predicate in `if0.i.m` selects LC1 and Pulse Adopt. In `se0.g.a` this selects `pe0.d`, whose own string representation is `CoachPlusTimeBasedResultProcessor`. It advances through the zone schedule using ticks and durations without examining the supervised zone result in `pe0.d.c`. The signed resource `guidedBrushing_noCoverageBrush_feedback` tells the user to follow the indicated zone. HE1 and HB1 take the default result processor `pe0.a`. Share the timer interface across these models and report motion-derived credit only on a model and workflow that has been validated.

The app also has a free-brushing path. Android class `fy0.l` passes motion and pause state to `FreeBrushingAppContext.addRawData` and retrieves a 16-zone result after `processFullBrushing()`. Its factory `cy0.a` takes the same kinds of model and validator inputs. The HE1 motion subscription in `wt0.x$a.W1` resolves the raw sensor and streaming-control characteristics. The inspected code supplies no evidence of a continuously reported anatomical zone on HE1's sensor fusion or detection characteristic.

In Android 2.27.0, the raw stream setter `tt0.n2.W` (`0x3f9e38`) and encoder `E1` (`0x3f75f0`) address service 01, characteristic 04. Motor status arrives on service 04, characteristic 02, while file retrieval uses service 06. The offline retriever observes the inactive session flag through `rm0.s.c` (`0x3d5174`) and `rm0.s$a.b` (`0x3d4d7c`). The app applies a 500 ms debounce in `rm0.s.b` (`0x3d5120`), whose timer replacement is in `w81.l$b.f` (`0x38a0d4`). Those paths establish separate controls and a host scheduling stage. Whether the firmware queues a Classic file while raw streaming is enabled, and how long that takes, require the paired hardware trial. [Paired hardware trial](hardware-trial.md#capture-live-motion-during-the-same-trial)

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

## Independent offline implementation

An initial target-conditioned model could return **matches prompt**, **does not match** or **uncertain**. Acquire labeled intervals from an adult deliberately brushing both the prompted zone and selected different zones, with handedness and brush model recorded. Retain sensor ticks, gaps, raw counts and the available scale factors. Start with a smaller region set and split training and evaluation by whole session. Use a held-out person before claiming transfer to other family members. Report confusion between neighboring zones, false credit on deliberately wrong zones, and the fraction of intervals the model abstains on. Separate scheduled seconds from sensor-validated seconds in exports. This evaluates the proposed replacement independently of Colgate's proprietary model or a continued vendor service.
