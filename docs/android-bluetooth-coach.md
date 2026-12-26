# Android Bluetooth coaching lab

The Android lab feeds synthetic Hum Electric motion notifications to the guided processor from the archived Colgate Connect 2.27.0 APK. The app runs in a disposable offline ARM64 Android emulator. The short test prompts the outside of the upper front teeth. The full test guides all 16 areas. The app shows its current prompt, movement cue or pause state as packets arrive. The processor checks the supplied prompt against handle angles. [Identical motion can pass several prompts](live-zones.md#compare-identical-motion-across-prompts).

## Connect the synthetic brush

Build the current [lab APK](android-offline-scorer.md#run-in-a-disposable-android-emulator). Use an offline Android ARM64 emulator with Bluetooth enabled and a private Netsim radio. Read the radio's loopback HCI TCP port from its startup log. The port shown below is an example from the MacBook test. Install [Bumble for the fixture](bluetooth-lab.md#verify-the-link-and-file-transfer-without-android). Use the actual port and replace `SERIAL` with the disposable guest verified in the lab setup. [MacBook Netsim setup](bluetooth-lab.md#android-guest-bluetooth-on-the-macbook)

```sh
PYTHONPATH=. python tools/bluetooth-lab/coach_virtual_brush.py --port 6499
```

In a second terminal, set `HUM_PRIVATE` to the same absolute path used for the lab build and run the coach with the same archived XAPK used for stored replay. The runner grants Nearby Devices access to the lab app on the selected emulator. It leaves the network disabled and saves the session report. [Android Bluetooth permissions](https://developer.android.com/develop/connectivity/bluetooth/bt-permissions)

```sh
python tools/android-model-lab/ble.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL --output "$HUM_PRIVATE/coach-bluetooth.json"
```

The lab selects the fixture by name, address and Hum Electric advertisement code. It reads the fixture's dedicated marker before writing commands. It subscribes to motor notifications on Device 04/02 and raw motion on Sensors 01/01, reads the `43` scale factors, and enables the right-handed raw stream on Sensors 01/04. The motor notifications drive the running and pause state. The motion timestamps come separately from the unwrapped 50 Hz device tick. At the end, the app disables the stream and waits for the write acknowledgment. [Hum command and calibration details](clock-calibration.md) · [Android GATT procedures](https://developer.android.com/develop/connectivity/bluetooth/ble/transfer-ble-data)

The lab shows positive movement feedback when the most recent 25 samples are continuous and the motor has been on throughout, the native result matches the prompt, and its quality result marks movement and speed as correct. A pause, gap or stale data clears that cue. The lab treats 250 ms without fresh motion as stale. The report keeps the native prompt credit and the stricter movement feedback separate.

## Run the full guided sequence

Use `--guided` on both commands for a real-time run with all 16 regions. Stop the short fixture before starting the guided one on the same radio.

```sh
PYTHONPATH=. python tools/bluetooth-lab/coach_virtual_brush.py --port 6499 --guided
```

Leave that fixture running. Start the coach in the second terminal with `HUM_PRIVATE` set, then stop the fixture with Ctrl-C after the report is saved.

```sh
python tools/android-model-lab/ble.py /path/to/2.27.0.xapk \
  --lab-apk "$HUM_PRIVATE/hum-score-lab.apk" --serial SERIAL --guided --output "$HUM_PRIVATE/coach-guided.json"
```

The screen shows the named region, position in the sequence and motor-on time. Left and right are from the brusher's perspective. Hum Local reserves 7.5 seconds of motor-on time for each region. The pause freezes that clock. At a new region the coach clears the old cue and waits for 25 consecutive running samples on the new prompt before displaying movement or speed feedback. At two minutes the view shows **Two minutes complete**. The app waits for the motor stop notification before disabling the motion stream. The report keeps the sensor packet time and Android notification receipt time in separate fields.

The synthetic guided run sends 6,251 packets. It includes 25 idle samples, 6,050 motor-on samples and 176 paused samples. Pauses begin at 6.9 and 59.7 seconds of motor-on time, just before timed boundaries. The 101-sample second pause shifts the following prompts within 25-sample native windows. This exercises windows containing two successive targets. The CLI verifies the area order, motor clock for each transition and completion event.

The region order comes from the signed Android 2.27.0 CoachPlus sequence `qe0.d.b`. The stock app divides the profile's brushing goal by 16 and uses 120 seconds as the fallback. Its HE1 feedback path advances after enough matched time or a timeout with five seconds of grace, through `pe0.a.c/h/i` and `re0.d.m`. Hum Local uses the same order with an elapsed motor-on schedule. Its movement feedback and timer are recorded separately. [Native live model](live-zones.md)

## Verified behavior

On Apple Silicon with Android 16 ARM64, the app received 525 synthetic notifications at the scheduled 50 Hz. It fed 500 motion samples to the model after the first motor start, including 50 paused samples. It observed idle, running, pause, resume and stop, with about 9 seconds of motor-on time. It saw one sensor tick rollover and zero missing or duplicate ticks. The model emitted 20 updates. Six earned the native prompt credit and five met the stricter movement rule. The fixture acknowledged stream shutdown.

In a separate run, the fixture withheld motion packets at indices 113–237 while keeping the motor on. Android received 400 packets and reported exactly 125 missing ticks and one motion timeout. The coach view changed from **Good movement** to **waiting for a fresh motion window** during the gap. The first mixed window after the gap earned no movement feedback. Feedback resumed on a later fresh window. The view also showed **Paused** when the separate motor notification arrived.

In the final full guided run, all 6,251 packets arrived, the app recorded both pauses and all 16 area prompts, and the timer reached the goal at 120.003 seconds of observed motor-on time. The first two pause edges were at 6.897 and 59.695 motor-on seconds. The following area prompts appeared after the respective resumes. The test ended at 120.997 motor-on seconds, with a stream disable acknowledgment. Of 249 native updates, ten crossed a target boundary with fewer than 25 fresh samples. The coach withheld movement and speed cues in those windows.

These runs connect the emulator's actual Android Bluetooth stack, the synthetic brush, the original trained model and the coach view. The saved report contains the sample and receipt times, motor transitions, guided prompts and quality output. Validation on a physical family brush is still pending.
