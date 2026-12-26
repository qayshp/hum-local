# Verify a disposable brushing on a real handle

This is an experiment for a spare Classic handle. It passed [simulated Bluetooth tests](bluetooth-lab.md). The [physical Windows transfer](android-ble.md#physical-he1-transfer-on-windows) read an existing file repeatedly. It did not observe a new brushing, time the motor or verify the full trial below. If using a never-configured handle for [first-use testing](https://github.com/qayshp/hum-local/issues/5), preserve its initial state and disconnected control first. For first use, a change of user or a count-only check, see [brush setup](brush-setup.md).

The trial checks whether one session drives the live timer and leaves a stored file that can be read twice. **It automatically selects and downloads the file** if it sees the expected queue change. Use a handle with an empty pending queue and make a disposable recording. Keep Colgate Connect closed, prevent other phones from connecting and wake the handle near the computer. Choose a new private output directory.

```sh
python -m hum_local scan --seconds 15
python -m hum_local.hardware_trial BRUSH_ID --out-dir private/spare-trial
```

Wait for **Ready**, start the brush by hand, let it run for about 35 seconds, and stop once. The 35 seconds give the timed coach a chance to show the first change of area. Keep it nearby while the command verifies the file. It waits for the motor session to end, then allows 30 seconds for a new pending file to appear. Use `--observe-seconds` or `--queue-wait` if you need a longer window.

The command checks the initial count before signaling readiness. It saves a report even if the queue is already occupied and stops before observation in that case. An early start or an explicit active, motor-off state before an observed start makes the trial inconclusive. A session with no observed end or a queue with more than one pending file also stops before selection. When there is exactly one new file, the [probe](android-ble.md#checking-whether-a-read-keeps-the-record) checks the count across three connections and attempts two CRC-verified downloads. The copies must have the same SHA-256. The brush's own button controls the motor. The trial makes no erase request.

The private directory contains `report.json`, a `motor.jsonl` log once observation begins and, when reads succeed, the files under `history/`. The report keeps the brush timestamp, host UTC motor events, observed motor time, and stored active time as distinct measurements. Check timing differences before treating those times as interchangeable. The brush timestamp uses its own clock and whole seconds. The queue wait includes discovery, reconnecting, and reading the count. The report distinguishes completed zero-count reads from a wait with no successful count read. If the motor never sends a session-end notification, the log can still show what it sent.

`observed_and_repeatable` means one complete motor session was observed after readiness, one new Classic file could be decoded, and both reads returned the same file while the count stayed at one. The default trial observes motor notifications passively. Erase behavior, successive backlog entries, and tooth-surface accuracy need separate checks.

## Capture live motion during the same trial

Use `--motion-hand right` or `--motion-hand left` for the raw stream's handedness setting. This option subscribes to motor and motion notifications, enables the raw stream, and waits for both channels to be configured before announcing readiness. It attempts to read sensitivity factors first. The raw bytes remain available if that query fails.

```sh
python -m hum_local.hardware_trial BRUSH_ID --out-dir private/paired-trial --motion-hand right
```

The trial writes `motion.jsonl` with all raw IMU packet bytes and decoded fields when available. It records motion but grants no anatomical location credit. Both logs use a shared monotonic origin. The report stores the corresponding host UTC sample and its sampling uncertainty, and counts valid motor-on samples, malformed packets, and tick or host-arrival discontinuities. A successful paired run establishes that some valid motion arrived during a motor-on interval. The logs show how much was received and where it arrived. The UTC anchor provides a local time reference for the two streams. Brush clock offset and Bluetooth delivery latency remain separate.

The trial sends the raw stream disable request and closes its subscriptions before it reconnects to check the queue. The report records `write_acknowledged` when Bluetooth confirms the write, `write_sent` when the characteristic only supports a write without response, and `unconfirmed` when the write fails or the link is already gone. If no valid motion arrived while the motor was observed on, or if stream cleanup was unconfirmed, `motion_incomplete` records that outcome even when two repeatable Classic copies were saved. A paired hardware run can establish whether a tested handle still queues a Classic file with streaming enabled. [Stored calibration and alignment](stored-calibration.md)

The offline comparison can check whether the live and stored pauses are consistent with a common timing offset. Keep the original `motor.jsonl` and a verified `.brush` from the same trial. The comparison reports disagreement and insufficient evidence as separate results. [Compare internal pauses](stored-calibration.md#compare-internal-pauses-before-choosing-label-offsets)

The simulated trial included a pause, cue change and two identical downloads. The paired test also checked stream shutdown before queue access and kept motion, motor time and stored timing distinct. [Motor details](motor.md) · [Classic file-service details](android-ble.md#checking-whether-a-read-keeps-the-record)
