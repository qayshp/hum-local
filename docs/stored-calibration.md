# Align a Classic record with a witnessed brushing

The Classic file preserves one feature sample every half second. Each sample has three quantized angles and five acceleration-variability features. The live sensor stream carries 50 raw accelerometer, gyroscope and magnetometer samples per second. The current live classifier expects statistics from that live stream. Training a model for Classic data requires labeled Classic files because the recorded axes, filtering and units are unverified against live observations. Android's native processor uses the stored fields for a location model. An independently fitted model still needs a held-out accuracy test. [Stored features](stored-activity.md) · [Live calibration](labeled-trials.md)

For a calibration trial, preserve a newly queued Classic file and the observer marks for **the same original brushing**. Use the [paired hardware trial](hardware-trial.md#capture-live-motion-during-the-same-trial) on an initially empty spare to check whether a handle produces a file under raw streaming. It saves both live channels and tries to retrieve two identical copies of the queued record. A physical paired run is still pending. For anatomical calibration, preserve independent observer marks, and compare the device timestamp, duration, and distinctive transitions. The Classic record uses a one-second device timestamp and implicit half-second intervals. Use independently observed timing to bound where those intervals fit on the host clock. If the plausible origin remains unknown, leave the record unlabeled.

## Compare internal pauses before choosing label offsets

`stored_alignment` compares a trial's raw motor transitions with the activity bits in its CRC-verified Classic file. It considers complete pauses followed by a resume in each recording. It leaves out the leading and trailing edges of the Classic file, and any final motor-off period that leads only to session end. Those edges can reflect where recording stopped. Equal active durations alone cannot establish the alignment.

```sh
python -m hum_local.stored_alignment private/paired-trial/history/first.brush private/paired-trial/motor.jsonl \
  --max-host-delay 0.20 --stored-edge-uncertainty 0.50
```

The example bounds are illustrative. Set `--max-host-delay` to a supported upper bound on the delay between the motor transition and the logged host arrival. The symmetric `--stored-edge-uncertainty` must cover uncertainty in placing the Classic boundary, drift over the recording, and any timestamp rounding. The passive recorder rounds host arrivals to milliseconds. Supply `--origin-window MIN MAX` only if you have independent bounds for the beginning of the first stored half-second interval on the same host elapsed clock.

For a host arrival at `h`, a stored boundary at `s`, a delay limit `d`, and edge uncertainty `u`, the corresponding time shift must lie in `[h − d − s − u, h − s + u]`. The report intersects those ranges and any independent origin window. It lists the input transitions and the SHA-256 of the stored file. A `compatible` range means the pauses can fit under those stated assumptions. `incompatible` means the intervals share no possible offset. `unmatched_pauses` means the two streams disagreed on the pause sequence. `underdetermined` means neither stream supplied an internal pause. The last three results return no offset range.

The relationship between the brush's stored activity flags and its live motor-state flags remains unverified on a physical Hum. In a [deliberately mismatched unit test](../tests/test_stored_alignment.py), both sources report 35 active seconds, but the stored frame has continuous activity and the live motor log has an internal pause. The comparison returns `unmatched_pauses`. The separate [virtual Bluetooth trial](bluetooth-lab.md#paired-motor-and-motion-checks) used a fixture with matching pauses. Use independent observations before treating a compatible range as a bound for anatomical labels.

## Assign observed labels with a reviewed alignment

Use the existing observer CSV with its original host-time basis. Supply the earliest and latest plausible host times for the beginning of the first stored half-second interval. Negative seconds are allowed if the stored session could have started before the host time origin. Use bounds that also cover possible drift over the session. The bounds below are an example.

```sh
python -m hum_local.stored_labels private/test-brushing/first.brush private/calibration/TRIAL/observer.csv --offset-min 2.10 --offset-max 2.40 --guard 0.25 --out private/test-brushing/stored-labeled.jsonl
```

For sample index `j`, every allowed alignment must fit inside one observer-confirmed interval. The join tests the whole possible span from the minimum offset plus `j × 0.5` seconds to the maximum offset plus `(j + 1) × 0.5` seconds. The optional guard excludes the specified margin from both edges of each observer interval. A paused sample stays paused. An active sample whose possible span crosses an observed boundary or guard is ambiguous. An active sample with no overlap is unobserved. The output preserves all three kinds of unassigned time and the SHA-256 of the original CRC-bearing frame. The requested surface remains separate from the observed one.

## Evaluate a model on whole brushings

Make a private CSV manifest with one row per original brushing. Use one person and the same physical handle for this study. The alias helps keep the files together. A Classic file has no verified handle identifier that the tool can use to check the alias. Each brushing needs observer-confirmed samples for the same two or more surfaces. Vary their order between sessions.

```csv
profile,frame,labels
adult-blue,first.brush,first-labeled.jsonl
adult-blue,second.brush,second-labeled.jsonl
```

Paths are relative to the manifest. Use the same Python 3.12 environment with NumPy and scikit-learn as the [live motion evaluator](labeled-trials.md#evaluate-the-household-recordings). Install Hum Local in that environment with `python -m pip install .` from the repository root so the tool can import the stored-file decoder.

```sh
python tools/classic_coverage.py private/classic-study.csv
python tools/classic_coverage.py private/classic-study.csv --estimate private/new-session.brush
```

The tool checks each label file against the original frame's SHA-256 and rejects repeated motion, even if a copy was given a new timestamp. The model uses only orientation and acceleration variability. It encodes angles as sine and cosine so that values on opposite sides of the ±180° boundary remain close. For each holdout, it trains on all the other brushings, then measures surface accuracy against the held-out observer marks. The report keeps ambiguous, unobserved, and paused time visible and counts when the model credits a deliberately wrong requested surface.

Use `--estimate` on a separate original recording. The output accounts for active time as estimated seconds per calibrated surface plus withheld seconds. The default vote rule requires a vote share of at least 0.65 and a 0.15 lead over the runner-up. Set `--min-vote-share` and `--min-vote-margin` to evaluate a different rule. Both values are model scores. They cannot establish that an estimate is accurate on a new brush or person. Surfaces absent from calibration cannot be identified. Tests with generated Classic frames verify attribution and time accounting. Accuracy on a real Hum and comparison with Colgate's displayed coverage remain open. [Why high votes can be wrong](independent-zones.md#does-a-strong-vote-survive-the-change-in-recording-setup)
