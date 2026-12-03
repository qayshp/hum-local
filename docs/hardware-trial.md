# Verify a disposable brushing on a real handle

This trial checks whether one session drives the live timer and leaves a stored file that can be read twice. Use a known Classic handle with an empty pending queue, such as a spare brush. Close Colgate Connect on phones that can connect to it, and wake the handle near the computer.

```sh
python -m hum_local scan --seconds 15
python -m hum_local.hardware_trial BRUSH_ID --out-dir private/spare-trial
```

Wait for **Ready**, start the brush by hand, let it run for about 35 seconds, and stop once. The 35 seconds give the timed coach a chance to show the first change of area. Keep it nearby while the command verifies the file. It waits for the motor session to end, then allows 30 seconds for a new pending file to appear. Use `--observe-seconds` or `--queue-wait` if you need a longer window.

The command checks the initial count before signaling readiness. It leaves a motor log and a report even if a later check fails. It stops before selecting any file if it saw an early start, an incomplete session, or more than one pending file. When there is exactly one new file, the existing probe checks three counts and saves two complete, CRC-verified copies. The copies must have the same SHA-256. There is no erase request or command to turn on the motor.

The private directory contains `motor.jsonl`, `report.json` and, when reads succeed, the files under `history/`. The report keeps the brush timestamp, host UTC motor events, observed motor time, and stored active time as distinct measurements. Check timing differences before treating those times as interchangeable. The brush timestamp uses its own clock and whole seconds. If the firmware stores data only after another event, the report may show the live session with no file. If the motor never sends a session-end notification, the log can still show what it sent.

`observed_and_repeatable` means one complete motor session was observed after readiness, one new Classic file could be decoded, and both reads returned the same file while the count stayed at one. This records what happened on that handle with passive motor notifications. Erase behavior, successive backlog entries, sessions with raw sensor streaming enabled, and tooth-surface accuracy need separate checks.

The complete flow passed a simulated Bluetooth test with a 35-second active interval, one pause, a cue change, delayed file availability, and two identical downloads. The physical trial on a family brush is still pending. [Motor details](motor.md) · [Classic file-service details](android-ble.md#checking-whether-a-read-keeps-the-record)
