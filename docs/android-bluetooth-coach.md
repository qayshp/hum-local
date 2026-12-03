# Android Bluetooth coaching lab

The Android lab can feed motion notifications from a synthetic Hum Electric into the trained model from the archived Colgate Connect 2.27.0 APK. The app runs in a disposable offline ARM64 Android emulator. The target is the outside of the upper front teeth for this test. The app shows its current prompt, movement cue or pause state as packets arrive. [Live model and replay controls](live-zones.md#replay-the-archived-live-model)

## Connect the synthetic brush

Build the current [lab APK](android-offline-scorer.md#run-in-a-disposable-android-emulator). Use an offline Android ARM64 emulator with Bluetooth enabled and a private Netsim radio. Read the radio's loopback HCI TCP port from its startup log. The port shown below is an example from the MacBook test. Use the actual port and emulator serial for the current run. [MacBook Netsim setup](bluetooth-lab.md#android-guest-bluetooth-on-the-macbook)

```sh
PYTHONPATH=. python tools/bluetooth-lab/coach_virtual_brush.py --port 6499
```

In a second terminal, run the coach with the same archived XAPK used for stored replay. The runner grants Nearby Devices access to the lab app on the selected emulator. It leaves the network disabled and saves the session report. [Android Bluetooth permissions](https://developer.android.com/develop/connectivity/bluetooth/bt-permissions)

```sh
python tools/android-model-lab/ble.py /path/to/2.27.0.xapk \
  --lab-apk private/hum-score-lab.apk --serial emulator-5554 --output private/coach-bluetooth.json
```

The lab selects the fixture by name, address and Hum Electric advertisement code. It reads the fixture's dedicated marker before writing commands. It subscribes to motor notifications on Device 04/02 and raw motion on Sensors 01/01, reads the `43` scale factors, and enables the right-handed raw stream on Sensors 01/04. The motor notifications drive the running and pause state. The motion timestamps come separately from the unwrapped 50 Hz device tick. At the end, the app disables the stream and waits for the write acknowledgment. [Hum command and calibration details](clock-calibration.md) · [Android GATT procedures](https://developer.android.com/develop/connectivity/bluetooth/ble/transfer-ble-data)

The lab shows positive movement feedback when the most recent 25 samples are continuous and the motor has been on throughout, the native result matches the prompt, and its quality result marks movement and speed as correct. A pause, gap or stale data clears that cue. The lab treats 250 ms without fresh motion as stale. The report keeps the native prompt credit and the stricter movement feedback separate.

## Verified behavior

On Apple Silicon with Android 16 ARM64, the app received 525 synthetic notifications at the scheduled 50 Hz. It fed 500 motion samples to the model after the first motor start, including 50 paused samples. It observed idle, running, pause, resume and stop, with about 9 seconds of motor-on time. It saw one sensor tick rollover and zero missing or duplicate ticks. The model emitted 20 updates. Six earned the native prompt credit and five met the stricter movement rule. The fixture acknowledged stream shutdown.

In a separate run, the fixture withheld motion packets at indices 113–237 while keeping the motor on. Android received 400 packets and reported exactly 125 missing ticks and one motion timeout. The coach view changed from **Good movement** to **waiting for a fresh motion window** during the gap. The first mixed window after the gap earned no movement feedback. Feedback resumed on a later fresh window. The view also showed **Paused** when the separate motor notification arrived.

These runs connect the emulator's actual Android Bluetooth stack, the synthetic brush, the original trained model and the coach view. The saved report contains the sample times, motor transitions and quality output. Validation on a physical family brush and a full guided session remain open.
