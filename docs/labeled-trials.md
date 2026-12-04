# Label a real motion capture

## Record a trial from the desktop coach

Run the coach with the hand the adult will use to brush, a private person alias and their handle model. Use `HE1` for hum electric or `HB1` for hum battery.

```sh
python -m hum_local.coach --calibrate right --person adult-a --model HE1 --archive private/calibration
```

Select the brush and connect. An observer chooses the requested surface and separately selects the surface they see being brushed. Start the motor and select **Mark start** once the brusher is on the observed surface. Save between five and eight seconds while brushing that surface. Use **Discard interval** if the brush moves away before you save. Record each of the four outer molar surfaces in a new order on a second brushing. Select **Finish trial** at the end. The capture window closes the stream after five minutes if you leave it open. Each completed interval uses the same host clock as the original samples.

An observed motor-off message discards an open interval. The coach requires a motor-on message and a recent motion sample before it accepts a mark. The observer is still responsible for choosing the actual surface and marking the interval while the brush is running. Discard transitions and uncertain examples. Keep some deliberate wrong-surface intervals for testing whether a model falsely credits the prompt.

Each trial folder contains the raw motion packets, motor and connection events on the same clock, the observer's marks, and the labeled JSONL when valid samples intersect the saved intervals. `trial.json` also records the host UTC anchor for elapsed time zero and the half-width of its monotonic sampling bracket. That reference can help compare logs, while brush clock offset and Bluetooth delivery remain separate uncertainties. Generate a manifest after recording at least two independent brushings. The evaluator groups sessions by the local person alias you chose.

```sh
python -m hum_local.coach_calibration private/calibration private/study.csv
python tools/evaluate_hum_zones.py private/study.csv --personal
```

These controls collect calibration and validation data. They do not score the child or estimate their coverage. The ordinary desktop coach still shows timed prompts.

## Label an existing capture

Record which surface an adult actually brushes during a short observed session. An observer can keep a stopwatch aligned to the start of the IMU capture, or record recognizable markers and establish their offset to the capture's host clock. Use a separate, stable session ID for each original brushing. Begin with a few easy-to-distinguish regions. Include some deliberately different prompted and brushed surfaces if the trial will evaluate target matching.

```text
python -m hum_local imu BRUSH_ID --seconds 60 --hand right --profile blue --with-scales --out trial.jsonl
```

The annotation CSV uses seconds from the capture's `elapsed_s` field. Each interval includes its start and excludes its end. Keep intervals in time order with no overlap. Omit uncertain observations and leave gaps for transitions. Enter the observer-confirmed surface under `actual_zone`. The optional `prompted_zone` records what the person was asked to brush. In this example the observer saw the person brush the lower front while prompted to brush the upper front.

```csv
start_s,end_s,actual_zone,prompted_zone
4.20,8.60,UpIncExt,UpIncExt
11.40,15.80,LoIncExt,UpIncExt
```

| Region | Upper codes | Lower codes |
| --- | --- | --- |
| Left molars | UpMolLeOcc, UpMolLeExt, UpMolLeInt | LoMolLeOcc, LoMolLeExt, LoMolLeInt |
| Right molars | UpMolRiOcc, UpMolRiExt, UpMolRiInt | LoMolRiOcc, LoMolRiExt, LoMolRiInt |
| Front teeth | UpIncExt, UpIncInt | LoIncExt, LoIncInt |

`Occ` means chewing surface, `Ext` outer and `Int` inner. Left and right refer to the person brushing.

```text
python -m hum_local.labels trial.jsonl observer.csv --session blue-trial-01 --out trial-labeled.jsonl
```

The new JSONL contains one `sample` row per valid 20-byte packet inside a confirmed interval. Each row carries profile, session, interval number, segment number, host time, brush tick, and the three raw XYZ vectors. Source packet bytes determine the numeric values. If the capture includes scale metadata, a leading `sensor_scales` row preserves the factors and hand. Multiplying counts by sensitivity omits offset and orientation corrections. Captures without scale metadata still support labeling.

Build motion windows only within one `(profile, session, interval, segment)`. A new segment starts at each interval, brush-tick discontinuity, intervening unknown packet, or host delay over 250 milliseconds. A normal 16-bit tick wrap preserves the segment. Host delays can reflect batched delivery. The tool neither interpolates samples nor counts the annotated span as measured brushing time. An `interval_summary` row lists the observed sample count, segment count, unknown packets, and first and last observed times. Empty intervals are recorded if at least one other interval has samples. If all intervals are empty, the command reports the mismatch and produces no labeled file.

For accuracy estimates, hold out entire sessions. To assess transfer between people, hold out the person as well. Use only sensor-derived features as classifier inputs and use `actual_zone` for evaluation. Compare results with `prompted_zone` separately to see whether a model grants false credit on mismatched trials.

## Label a Hum Coach iPhone recording

Save a **Surfaces → Record guided motion** recording or a **Brush details → Motion trial** recording from a Hum Electric HE1. Give the original brushing its own session ID and the handle a private alias. An observer should record which surface was actually brushed and align their notes to a recognizable event, such as the first motor start. Leave uncertain boundaries unlabeled. In the JSON, `elapsed_ms` records when the phone received each packet. The clock starts just before the phone requests the motion stream. Convert these times to seconds for the CSV. The annotated file also keeps `sensor_elapsed_ms`, which follows the brush's nominal 20 ms tick and can differ from callback time. Keep the original file to preserve both clocks and the motor notifications. [Record and export iPhone motion](iphone-coach.md#record-a-motion-trial)

```sh
python -m hum_local.labels private/iphone-motion.json private/observer.csv \
  --session he1-trial-01 --profile blue --out private/iphone-labeled.jsonl
```

In a guided recording, the app's displayed prompt becomes `prompted_zone`, and the observer-confirmed surface becomes `actual_zone`. Leave the CSV's optional `prompted_zone` blank to use the phone's prompts. If you supply that column, a value must match the recorded prompt throughout the labeled motor-on portion of the interval. In a version 1 single-surface recording, the optional CSV column is the source of the prompt. A motor-on interval without a prompt can still contribute observed surface samples.

The join includes packets only while the iPhone observed an active motor. It starts a new segment across a motor transition, tick gap, host delay over 250 ms, new observer interval, or change of recorded prompt. A normal 16-bit tick wrap and receipts with the same host time preserve their order. Exported scales and raw motion counts feed the existing evaluator. The metadata keeps the original file's SHA-256 and whether the phone confirmed stopping the stream.

In a software test, the join preserved 1,102 selected packets from a Swift-generated guided recording. It kept deliberately mismatched prompts and observer labels separate and split windows at motor, tick, and prompt changes. Four invented trials exercised both kinds of holdout. An attempt to use disjoint labels from the same original on both sides was rejected. The Android replay converter emitted identical input bytes and provenance before and after sharing the capture reader on the existing one-surface and 16-surface fixtures.

## Evaluate the household recordings

The local evaluator learns and tests on the selected Hum recordings. It takes the sensitivity-scaled accelerometer and gyro readings from `--with-scales` captures, forms non-overlapping windows of 50 consecutive samples, and discards partial windows at a gap or label boundary. Only the six motion axes supply classifier features. It uses the same statistical features and classifier as the [public-data benchmark](independent-zones.md), with a freshly trained model in each fold. A Hum's scale factors and axis orientation may differ from a research sensor's.

Use Python 3.12 for these optional research tools. Make a CSV manifest in a private folder. Each row refers to one **original** brushing, with the path to its labeled file relative to the manifest. Give each person a stable alias, even if they use another brush for a trial. Keep one handle model in a study. All groups must include each surface you choose to compare. You can start with two surfaces.

```csv
subject,model,file
adult-a,HE1,a-first-labeled.jsonl
adult-a,HE1,a-second-labeled.jsonl
adult-b,HE1,b-first-labeled.jsonl
adult-b,HE1,b-second-labeled.jsonl
```

```sh
python -m pip install numpy==2.5.5 scikit-learn==1.8.0
python tools/evaluate_hum_zones.py private/study.csv
```

This holds out each person's complete set of recordings. For a pilot with **one** adult and at least two separate brushings, use a one-person manifest and add `--personal` to hold out each whole brushing in turn. Vary the order of the observed surfaces between trials. The evaluator checks for repeated selected motion and rejects multiple files with the same original iPhone capture fingerprint, even if their observer intervals are disjoint. Keep each original brushing together when building the study. Both modes print the number of complete windows, held-out results, a majority-class comparison, and counts of one-second windows that correctly or incorrectly matched the prompt. A zero denominator means that kind of trial was absent. The output is an offline evaluation of an anatomical prediction against an observer's label. Family accuracy and useful feedback for a child require evidence on the intended users and their actual brushes.

## Try a locally trained model

After evaluating an adult's recordings, select their labeled calibration sessions in a private manifest. The experimental tool fits a fresh model from those recordings. Use a separate original `imu --with-scales` capture for replay or select a known handle for a bounded live test. Run these commands in the same environment as the local evaluator, with the hum-local package installed.

```sh
python tools/try_hum_zone_model.py private/calibration.csv --personal --replay private/new-brushing.jsonl
python tools/try_hum_zone_model.py private/calibration.csv --personal --identifier BRUSH_ID --hand right --seconds 30
```

Each complete 50-sample window produces an experimental zone estimate. The model can choose only among surfaces represented in its calibration. Holding the brush still, moving it between teeth or brushing an untrained surface can produce a plausible-looking label. Interpret guesses only during independently observed brushing. The tool writes to the terminal, discards partial windows at packet gaps, and keeps the timed children's coach independent of these estimates.

## Run a personal surface model on the iPhone

Use the same Python 3.12 environment and observer-labeled study. The iPhone exporter uses one person's Hum Electric HE1 calibration, one brushing hand, and at least two complete independently recorded sessions per selected surface. Evaluate whole-session holdouts before exporting. Choose vote thresholds from those results and check them on fresh sessions. These numbers are an example for a trial. [Evaluate the recordings](#evaluate-the-household-recordings) · [Test abstention thresholds](#test-when-to-withhold-feedback)

```sh
python tools/export_iphone_zone_model.py private/calibration.csv private/surface-model.json \
  --min-vote-share 0.65 --min-vote-margin 0.15
```

On the iPhone, connect the HE1 that was used for calibration. Open **Surfaces → Import surface model for this brush**, select the JSON from Files, and choose the hand used for calibration. Select **Record experimental estimate trial** and wait until the motion recording is ready before starting. While the motor runs, Hum Coach shows a candidate from the model's trained surfaces or **Surface uncertain**. A pause, a change of timed prompt, a missed packet or stale data clears the current estimate until there is another continuous window. The same trial saves the original motion so you can compare estimates against another observer.

The app stores the imported model locally under the connected brush's iPhone Bluetooth identifier. Importing again for that brush replaces its saved model. Keep the model private with the training files. The model export includes tree parameters, brushing hand, surface classes and vote thresholds. It omits names, file paths and individual recordings. The standard timed cues and rewards continue to follow the observed motor timer. Surface estimates remain a separate trial readout.

In a software comparison against scikit-learn, the Swift evaluator matched the desktop model on 160 held-out synthetic windows at three pairs of vote thresholds. Both direct inference and inference from the original motion packets agreed on surface estimates and abstentions. The comparison exercises the same calculation on both platforms. Accuracy on observed human brushings still needs separate trials.

## Audit the iPhone's recorded surface decisions

After **Record experimental estimate trial**, choose **Export latest motion recording**. The JSON retains the raw packets, the model fingerprint and thresholds, and each completed 50-packet window's votes and candidate surface. An uncertain window saves an explicit null estimate. Give a separate observer the brushing task and use the same [interval CSV](#label-an-existing-capture) to record the surfaces they see. Use the iPhone capture's receipt clock to line up the notes. Only windows fully inside a single observer interval receive an actual surface label.

```sh
python -m hum_local.iphone_feedback private/iphone-motion.json private/observer.csv \
  --model private/surface-model.json > private/iphone-feedback.json
```

The report keeps the shown prompt, the observer's surface, and the model's estimate separately. Read the counts of uncertain and unobserved windows alongside right and wrong estimates. When someone brushes a different surface from the prompt, a model estimate equal to the prompt counts as a false prompt match. Results for surfaces outside the calibration remain identifiable. These are counts of completed estimator windows. How long an estimate stayed visible and overall brushing coverage require separate measurements.

With `--model`, the audit checks the original model's SHA-256, brushing hand, trained classes, and thresholds. It also verifies that each saved window points to contiguous motor-on packets with one prompt and that its recorded decision matches its recorded votes. Keep the original model and recording to reproduce the trial. Earlier guided-motion recordings can still be replayed or observer-labeled. Create a recording with **Record experimental estimate trial** to collect these on-phone decisions.

## Test when to withhold feedback

Add `--feedback` to compare fixed vote thresholds on the same held-out groups. For each threshold the report counts when the model gave a prediction, when it abstained, and how often it would have credited a deliberately wrong surface. Read the per-group counts as well as the aggregate. An empty result for issued feedback means the filter suppressed every estimate. It provides no measure of accuracy. Vote share is the fraction assigned by the forest and the margin is its difference from the second-highest share. Neither is a calibrated probability that the brushing was correct.

```sh
python tools/evaluate_hum_zones.py private/study.csv --personal --feedback
python tools/try_hum_zone_model.py private/calibration.csv --personal \
  --replay private/new-trial/motion.jsonl --motor-events private/new-trial/events.jsonl \
  --min-vote-share 0.65 --min-vote-margin 0.15
```

Use matching motion and events files from the same trial, and an original brushing outside the calibration manifest for replay. The replay and live modes emit a null surface if the vote rule abstains. The replay leaves estimates off until the recorded motor switches on and discards partial windows at each motor stop. Use `--motor-only` in a live terminal trial for the same behavior with brush notifications. The printed thresholds are examples for testing. If you choose one using these results, check it again on fresh sessions before interpreting its accuracy. [Cross-study transfer check](independent-zones.md)

Readings from stored Classic files need a different model because they have half-second orientation and acceleration summaries. The stored-label joiner creates a separate calibration dataset when you can line up the same brushing with the observer timeline. [Classic calibration](stored-calibration.md)
