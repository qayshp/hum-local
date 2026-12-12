# Can an independent model recognize brushing surfaces?

These studies used research sensors. The percentages below measure classification accuracy on labeled windows from those studies. They describe neither a user's coverage nor the accuracy of Hum Coach or Colgate's model on a physical Hum.

On a public electric-toothbrush dataset, a motion-only classifier recognized the full 16-way mouth zone with **49.0% mean balanced accuracy** when it encountered a new person. A 25 Hz version trained on the same recordings and tested on a different study yielded **0.42%** with the published sensor axes and **36.88%** after a correction suggested by the authors' mounting diagrams. Within the second study, training on three sessions from the person being tested yielded **45.96%** on later sessions. The household coach provides timed prompts, and an experimental tool can estimate surfaces from an adult's own labeled Hum trials.

## Experiment

Zawar Hussain, David Waterworth, Murtadha Aldeer, Wei Emma Zhang and Quan Z. Sheng released *Dataset: Toothbrushing Data and Analysis of its Potential Use in Human Activity Recognition Applications* in 2020. We used their 16 annotated regions and only the accelerometer and gyroscope attached to the handle. Subjects followed a specified brushing order. The timestamps, position in the routine, wrist sensors, demographics and participant IDs were excluded from the classifier's inputs. [Dataset and CC BY 4.0 license](https://doi.org/10.5281/zenodo.4118900) · [Paper](https://doi.org/10.1145/3419016.3431489) · [Authors' session labels and code](https://github.com/icl-mq/toothbrushing-dataset/tree/9bf87cec21ae2bb15baeb56366261b250dc28b74)

The benchmark aligns the two sensors on time, averages each axis within 20 ms bins, and keeps whole non-overlapping one-second windows inside a single labeled interval. It drops incomplete windows. A window yields 24 features across six axes using the mean, population standard deviation, and 10th and 90th percentiles. A fixed 96-tree Extra Trees classifier trains on all eligible participants except the person being tested. For each person the score averages recall across the zones present in their test set. The final score weights people equally.

| Training and testing population | People | Labeled sessions | Usable windows | Held-out 16-zone balanced accuracy | Training-set majority rule |
| --- | ---: | ---: | ---: | ---: | ---: |
| Electric brushes | 3 | 14 | 1,508 | 49.0% | 6.25% |
| Manual brushes | 12 | 30 | 3,256 | 38.7% | 6.28% |
| Both types pooled | 15 | 44 | 4,764 | 41.6% | 6.28% |

Each participant used one brush type in this labeled subset. The rows describe different training and testing populations. The three electric-brush held-out scores for full zones were 43.5%, 44.5% and 58.8%. Multiple windows from the same person do not increase the number of independent test participants.

The original release includes 62 sessions from 17 people. Forty-four named sessions supply the interval labels used here. The 88 handle sensor files matched their Git LFS SHA-256 fingerprints. Those files and their 44 label files also matched the Zenodo archive, whose published MD5 is `9de57e759bfb204bc8250837a2a699d2`. Five accelerometer CSVs have an epoch column rounded too coarsely to align motion. The reader reconstructs each sensor's clock from its timestamp with a UTC offset and its own elapsed time. The expanded 2021 release includes the earlier protocol and adds sessions with pauses and magnetometer readings. It would require checking participant and recording overlap before using it as an independent test. [Original archive](https://doi.org/10.5281/zenodo.4118900) · [Expanded dataset](https://data.mendeley.com/datasets/hx5kkkbr3j/1)

## What the electric result can distinguish

| Detail retained from each prediction | Mean balanced accuracy | Range over three held-out people |
| --- | ---: | ---: |
| Full anatomical surface (16 possibilities) | 49.0% | 43.5–58.8% |
| Upper or lower jaw | 85.9% | 82.4–88.5% |
| Outer, inner, or chewing surface | 73.4% | 70.9–78.2% |

These comparisons project the **same held-out predictions** onto broader labels. The most frequent specific error was predicting the lower-right outer molars for the upper-right outer molars (39 windows). The model made the corresponding upper-left to lower-left error in 36 windows. These counts are useful when choosing deliberately mismatched prompts for a local trial. The public protocol did not measure how often a child would receive false credit while following a real-time prompt.

## Transfer to a second recording setup

We trained on the 14 Macquarie electric sessions and tested once on all 107 sessions marked `Electronic` in the pinned UCLA ROBAS release. There were 12 test participants and 14,298 eligible windows. Both sides used one-second windows at a nominal 25 Hz. The axes were taken in their published order and sign. There was no fitting or axis selection using target labels. Both studies used handle-mounted research sensors. Their physical frames of reference, brushing instructions, and participants differ or have unverified correspondence. [ROBAS dataset](https://github.com/ROBAS-UCLA/Toothbrushing-region-detection/tree/43b2cb1887bb605a527a460cc666b94b5385dbd5) · [Essalat, Madrid Padilla, Shetty and Pottie, *Monitoring Brushing Behaviors Using Toothbrush Embedded Motion-Sensors*](https://doi.org/10.36227/techrxiv.22696360.v2)

| What the model predicted | Balanced accuracy on the independent study | Uniform guess |
| --- | ---: | ---: |
| Exact surface (16 possibilities) | 0.42% | 6.25% |
| Upper or lower jaw | 11.05% | 50.00% |
| Outer, inner, or chewing surface | 56.34% | 33.33% |

The exact-zone and jaw predictions were systematically wrong in this transfer. The study cannot identify which combination of mounting orientation, hardware, brushing technique or annotation differences caused the result. The target release supplies consecutive rows at 25 Hz without per-row timestamps. The evaluator keeps a window within one active segment and one region. Packet continuity within that window cannot be checked independently. The two source files sharing numeric IDs for the anatomical region names provide the label crosswalk. The target authors' unit conversions support acceleration in g and angular speed in degrees per second. [Full results and counts](../evidence/zone-transfer.json) · [Source labels](https://github.com/ROBAS-UCLA/Toothbrushing-region-detection/blob/43b2cb1887bb605a527a460cc666b94b5385dbd5/project_constants.py) · [Target labels and frequency](https://github.com/ROBAS-UCLA/Toothbrushing-region-detection/blob/43b2cb1887bb605a527a460cc666b94b5385dbd5/global_constants.py) · [Sensor-unit conversions](https://github.com/ROBAS-UCLA/Toothbrushing-region-detection/blob/43b2cb1887bb605a527a460cc666b94b5385dbd5/ETL.py)

### Does a strong vote survive the change in recording setup?

Applying fixed vote thresholds to the same external test reduced the number of reported estimates. Nearly all of the remaining exact-zone estimates were still wrong. Even at a vote share of at least 0.80 with a 0.20 lead over the next label, all 77 reported surfaces were wrong. These are pooled counts of reported windows, separate from the person-weighted balanced accuracies above. High votes alone supply weak evidence when the sensor frame or setting changes. [Aggregate vote-threshold results and parameters](../evidence/zone-transfer-feedback.json)

| Minimum vote share | Minimum lead | Reported out of 14,298 | Correct among reported |
| ---: | ---: | ---: | ---: |
| 0.00 | 0.00 | 14,298 | 59 |
| 0.50 | 0.10 | 5,389 | 4 |
| 0.65 | 0.15 | 1,273 | 1 |
| 0.80 | 0.20 | 77 | 0 |
| 0.90 | 0.25 | 2 | 0 |

### A mounting correction recovered some cross-study performance

Both diagrams show positive X pointing approximately toward the handle end. They show positive Y pointing toward the bristles in Macquarie's drawing and away from them in UCLA's. For right-handed axes this suggests a half turn around X. We kept X and negated Y and Z for both target sensors, using the diagrams to specify a single candidate before checking its score. Macquarie's drawing shows a general mounting arrangement and supplies no measured alignment for the electric recordings. [Macquarie Figure 1(a)](https://research-management.mq.edu.au/ws/portalfiles/portal/169681504/169539067.pdf#page=3) · [UCLA Figure 3.1](https://escholarship.org/content/qt9vb517cz/qt9vb517cz.pdf#page=44)

We also tested features that are invariant to common rotations of the accelerometer and gyro. They use vector magnitudes and components along and perpendicular to each window's mean acceleration. A fourth variant trained with all 24 orientation-preserving signed permutations of the sensor axes. It applied those rotations only to source training windows and kept all copies of a held-out person out of the training set. Every row uses the same eligible one-second windows at 25 Hz, the same learner settings, and the same person-weighted scoring.

| Sensor treatment | Source held-out exact | Cross-study exact | Cross-study jaw | Cross-study surface type |
| --- | ---: | ---: | ---: | ---: |
| Published axes | 49.62% | 0.42% | 11.05% | 56.34% |
| Diagram-based half turn of the target axes | 49.62% | 36.88% | 90.70% | 59.53% |
| Rotation-invariant features | 25.91% | 6.07% | 37.04% | 34.36% |
| 24 axis rotations applied to source training windows | 18.79% | 9.14% | 52.44% | 33.51% |

The experiment supports checking the physical sensor axes on the intended handle. It leaves the effect of other differences between the studies unresolved. At a minimum vote share of 0.65 and a lead of at least 0.15, the half-turn variant reported 1,627 of 14,298 windows (11.4%). It identified the exact surface correctly in 843 of those windows (51.8%). The invariant variant was correct in zero of seven reported windows and the augmented variant issued no estimates at that threshold. The vote counts pool windows, while the table averages recall across labels within each person and then across people. [Aggregate orientation results](../evidence/zone-orientation.json)

### Personal calibration on earlier sessions

For each of the 12 UCLA electric-brush users, we trained separate models on their first one, two, or three usable labeled sessions in the released study-day order. All three models used the same tests, the person's fourth and later sessions. The comparison trained on every other electric-brush user and evaluated the same held-out sessions. In total, the models scored 9,212 windows from 71 later sessions. A calibration session could contain any subset of the 16 regions.

| Labeled training sessions | Exact surface | Jaw | Surface type |
| --- | ---: | ---: | ---: |
| One from the same person | 35.45% | 89.39% | 61.70% |
| Two from the same person | 41.84% | 88.95% | 65.77% |
| Three from the same person | 45.96% | 90.59% | 67.56% |
| All sessions from the other people | 41.14% | 90.72% | 63.61% |

The three-session model issued an estimate for 911 of 9,212 windows (9.9%) at the same preset vote thresholds. It correctly identified 578 of those exact surfaces (63.4%). These evaluations use windows that fall wholly inside one annotated brushing region. They leave transitions, arbitrary motion, and whole-session coverage unmeasured. The household coach still needs validation on held-out recordings from actual Hum handles before it can use these signals to judge coverage. [Aggregate personal calibration results](../evidence/robas-personal-calibration.json) · [UCLA collection and annotation protocol](https://escholarship.org/content/qt9vb517cz/qt9vb517cz.pdf#page=43)

## Reproduce the results

Use Python 3.12 and Git LFS in a separate working directory. Clone the authors' data beside this checkout and select the exact revision shown here. The anonymous `data/sample` example duplicates data and is excluded. Only aggregate results from these research sessions are included in hum-local. [Checked results](../evidence/independent-zones.json)

```sh
git clone https://github.com/icl-mq/toothbrushing-dataset ../toothbrushing-dataset
git -C ../toothbrushing-dataset checkout 9bf87cec21ae2bb15baeb56366261b250dc28b74
git -C ../toothbrushing-dataset lfs pull
python -m pip install numpy==2.5.5 scikit-learn==1.8.0
python tools/evaluate_zone_baseline.py ../toothbrushing-dataset/data --brush electric --out electric-results.json --predictions electric-predictions.csv
python tools/zone_resolution.py electric-predictions.csv
```

Use `--brush manual` or `--brush all` for the secondary analyses. Capture and label independent adult trials with the actual handle to evaluate within-person repeatability, transfer across family members, and false credit on deliberately wrong zones. The [local evaluation instructions](labeled-trials.md) use the same feature computation and fit from the selected Hum recordings.

For the cross-study run, clone the [ROBAS repository](https://github.com/ROBAS-UCLA/Toothbrushing-region-detection), check out `43b2cb1887bb605a527a460cc666b94b5385dbd5`, and run this command from the hum-local checkout. The second input directory must contain `meta_data.csv` and `data_files/`.

```sh
python tools/evaluate_zone_transfer.py ../toothbrushing-dataset/data ../Toothbrushing-region-detection --out transfer-results.json
```

Append `--feedback` to reproduce the table of vote-threshold results. The run fits only the original electric training set.

For the mounting and calibration comparisons, use the commands below. The personal calibration evaluator verifies the original bytes of the metadata and electric recording files. On Windows, use `git -c core.autocrlf=false clone` for the ROBAS checkout to preserve line endings.

```sh
python tools/evaluate_zone_orientation.py ../toothbrushing-dataset/data ../Toothbrushing-region-detection --out orientation-results.json
python tools/evaluate_personal_calibration.py ../Toothbrushing-region-detection --out personal-results.json
```
