# Which handle angles fit each HE1 prompt?

[Try the Windows coach](windows-quickstart.md#try-live-angle-guidance) · [Try the iPhone coach](iphone-coach.md#check-the-handle-angle-during-guided-recording) · [How Colgate processes motion](live-zones.md#from-motion-to-a-verdict)

Both coaches can now check whether a moving handle has an angle consistent with the requested surface. They use a local table of measurements from the default **Colgate Connect Android 2.27.0 HE1** engine. The original app, an account and network access are unnecessary for coaching. This is experimental feedback. The clock still advances on motor time and the result never supplies coverage or identifies which teeth the bristles touched.

## Read the map

Each panel represents a separate question asked of the original engine. For example, at roll 0° and pitch 0° the same input passed **five prompts**. The two upper chewing prompts had exactly the same answers on all 31,860 poses in both sweeps. At pitch 0° they accepted roll samples from −48° through +48°. Pitch also matters. With roll fixed at 0°, both accepted 60° pitch and rejected 62°.

![Sixteen maps of accepted roll and pitch combinations. The two upper chewing patterns coincide.](../evidence/angle-map.svg)

The chart shows the original engine's sampled answers. The live coach withholds judgments near transitions. Here is one cross-section through the chart at **pitch 0°**, in prompt order. These are the first and last accepted nominal roll samples, in degrees, spaced 2° apart. The left and right edges join at ±180°. These values describe handle coordinates, not a suggested physical angle against the teeth.

| Prompt | Surface | Accepted roll samples at zero pitch |
| --- | --- | --- |
| 01 · `UpMolLeExt` | Upper left molars, outside | −114 to −10 |
| 02 · `UpIncExt` | Upper front, outside | −114 to −16 and 16 to 114 |
| 03 · `UpMolRiExt` | Upper right molars, outside | 4 to 120 |
| 04 · `UpMolRiOcc` | Upper right molars, chewing | −48 to 48 |
| 05 · `UpMolRiInt` | Upper right molars, inside | −82 to 42 |
| 06 · `UpIncInt` | Upper front, inside | −94 to 94 |
| 07 · `UpMolLeInt` | Upper left molars, inside | −2 to 112 |
| 08 · `UpMolLeOcc` | Upper left molars, chewing | −48 to 48 |
| 09 · `LoMolLeExt` | Lower left molars, outside | −156 to −74 |
| 10 · `LoIncExt` | Lower front, outside | −170 to −52 and 50 to 168 |
| 11 · `LoMolRiExt` | Lower right molars, outside | 74 to 156 |
| 12 · `LoMolRiOcc` | Lower right molars, chewing | −180 to −144 and 138 to 178 |
| 13 · `LoMolRiInt` | Lower right molars, inside | −180 to −86 and 176 to 178 |
| 14 · `LoIncInt` | Lower front, inside | −180 to −76 and 76 to 178 |
| 15 · `LoMolLeInt` | Lower left molars, inside | −180 to −138 and 94 to 178 |
| 16 · `LoMolLeOcc` | Lower left molars, chewing | −180 to −134 and 144 to 178 |

On the forward grid, 1,385 poses fit no prompt, 826 fit exactly one, and 13,809 fit several. Only five prompts ever had an exclusive match. The distribution describes this artificial grid. A real brushing session will spend unequal amounts of time at different angles.

## How the live check works

1. Collect 25 consecutive 50 Hz packets with a running motor and the same prompt. Reset on a switch, pause, invalid packet, lost tick, reversal of the arrival clock or more than 250 ms of silence. Allow the sensor tick to wrap. The waiting period is about half a second after a reset.
2. Estimate orientation using [six-axis motion](live-zones.md#estimate-live-handle-angles-without-the-archived-app). Withhold a verdict when gravity is unavailable throughout a window. The check uses mean roll and pitch. Yaw can drift.
3. Screen out stillness, a constant spin and isolated jolts. The local heuristic requires gyro vector RMS of at least 3°/s, RMS after subtracting the mean vector of at least 1°/s and at least five samples at or above 3°/s. Smooth motion can trigger the movement reminder. These thresholds are provisional Hum Local decisions. Colgate's supervised angle check alone can accept a stationary handle.
4. Look up **only the requested surface** at grid points surrounding the estimate. Include adjacent cells within 0.15° roll and 0.05° pitch of a grid line to cover sampling offsets. Wrap roll at ±180°. Return uncertain if the neighboring answers disagree or absolute pitch exceeds 87.95°. Otherwise display a compatible angle or an angle check cue. Any number of other prompts may also be compatible.

The [Python lookup](../hum_local/angle_guidance.py) and [Swift lookup](../ios/HumCoach/AngleMap.swift) use the same measured masks. Each forward row covers one pitch from −88° through +88°. Each run stores the exclusive column end and a 16-bit hexadecimal mask. Bit zero represents the first prompt. Column zero represents −180° roll. The [table generator](../tools/android-model-lab/angle_map_data.py) consumes forward rows only. No vendor configuration files, model weights or executable code are required to use the tables.

## How we measured and checked the regions

**December 26, 2026 · source based on `75f20c8`.** On macOS 27.3 arm64, CPython 3.14.8, JDK 21 and a fresh offline Android 16 ARM64 guest, we ran [synthetic rotations](../tools/android-model-lab/AngleSweep.java) against the original 2.27.0 build 7002. For each pitch, a stationary 25-sample window seeds orientation. The simulated handle then rolls 4°/s for 90 seconds. Each of the 16 fixed prompts starts in a fresh supervised context with empty personal calibration. We read the returned orientation and `zone_correct` flag. We require identical window timing and angles for all 16 runs. Neither a closest-zone guess nor a final score supplies the reference answers.

The forward sweep sampled 180 rolls at each of 89 pitches for **256,320 binary responses**. Actual roll and pitch were within 0.062° and 0.002° of nominal values. The independent reverse sweep used the opposite rotation, odd-degree rolls and 88 odd-degree pitches. We tested at its actual returned angles. Four additional replays compared the portable filter and map directly against the original engine, including the [previous controls](live-zones.md#compare-identical-motion-across-prompts) and a new varying-speed, varying-pitch rotation. These comparisons deliberately omit the live stillness screen and exclude any partly paused window.

| Synthetic test | Prompt checks | Agreed | Disagreed | Withheld |
| --- | ---: | ---: | ---: | ---: |
| Reverse grid | 253,440 | 249,028 | 0 | 4,412 |
| Moving | 720 | 701 | 0 | 19 |
| Stationary, all 16 prompts | 3,840 | 3,840 | 0 | 0 |
| Tilt sweep | 3,840 | 3,773 | 0 | 67 |
| Compound rotation | 3,840 | 3,776 | 0 | 64 |

[Validation report](../evidence/angle-map-validation.json) · [Replay verifier](../tools/android-model-lab/verify_angle_map.py) · [Desktop tests](../tests/test_angle_guidance.py) · [iPhone tests](../ios/HumCoachTests/AngleGuidanceTests.swift)

The report counts a false fit or false check relative to the reference, omitting zero-count keys. The two mask hashes use little-endian 16-bit values in sweep order. The comparison tests the approximation at sampled locations. It cannot establish exact continuous boundaries or characterize a personal validator. Android supplied the reference on both platforms. The iPhone app's historical angle settings remain unknown.

## Repeat without a brush

To verify the public tables and try the demo, use the [base Python setup](../CONTRIBUTING.md#component-checks) with Tk. The chart generator only needs the Python standard library.

```sh
python -B -Werror -m unittest tests/test_angle_guidance.py tests/test_live_orientation.py tests/test_surface_probe.py tests/test_coach_angles.py
python -B tools/plot_angle_map.py
python -B -m hum_local.coach --demo --angles right
```

To repeat the vendor measurements, first build the latest [diagnostic APK in a disposable offline guest](android-offline-scorer.md#run-in-a-disposable-android-emulator). Verify the serial and guest name. Use a fresh private folder and your own matching XAPK. The collector can resume from checked batches in the same folder. The second command checks both portable tables without changing them. The last command repeats the comparison and creates a new report.

```sh
python tools/android-model-lab/angle_sweep.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL --folder "$HUM_PRIVATE/angles"
python tools/android-model-lab/angle_map_data.py "$HUM_PRIVATE/angles"
python tools/android-model-lab/verify_angle_map.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL --folder "$HUM_PRIVATE/angles" \
  --output "$HUM_PRIVATE/angle-report.json"
```

For an intentional regeneration in a development checkout, add `--write` to the second command. Review the data changes and rerun the independent checks. Keep the raw batches private.

**Next for [#18](https://github.com/qayshp/hum-local/issues/18).** Run independently [observer-labeled adult HE1 trials](labeled-trials.md#record-a-trial-from-the-desktop-coach) with both correct and deliberately different surfaces. Count incorrect confirmations, missed matches, withheld judgments and feedback delay on held-out sessions. Test both hands and distinguish a change of angle from a change of teeth. The timer remains available without angle feedback.
