# Live motor state and timed prompts

Colgate Connect 2.27.0 for Android contains a decoder for two independent flags in a Device Parameters notification. One flag indicates whether a brushing session is active. The other indicates whether the vibrator is running. The table describes the characteristic **value** after the Bluetooth stack has removed ATT framing.

| Offset | Length | Meaning |
| --- | --- | --- |
| 0 | 1 byte | Status message discriminator, hex `21` |
| 1 | 1 byte | Session active when nonzero |
| 2 | 1 byte | Motor on when nonzero |

The Device service is `04000000-a1d0-4989-b640-cfb64e5c34e0` and the Device Parameters characteristic is `02000004-55d0-4989-b640-cfb64e5c34e0`. As synthetic examples, `21 01 01` signals an active session with the motor running and `21 01 00` signals an active session with the motor stopped. A receiver should accept longer status messages and ignore unrelated or truncated messages. Firmware behavior on a particular handle requires observation.

## Static evidence

The base APK's SHA-256 is `f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a`. The relevant bytecode is in `classes3.dex`, SHA-256 `64bf61d095198e41cb69482d33746d3d9ba7421ccc63d3e156e7979ff27c7f6a`. The following anchors identify independent parts of the path and can be inspected with Android's `dexdump -d` or JADX.

- `vt0.b.<clinit>` and `vt0.a.<clinit>` assign service `04` to DEVICE and characteristic `02` to DEVICE_PARAMETERS. Their constructors build the UUIDs.
- `tt0.n2.y(UUID, byte[])` dispatches that characteristic to `x3` and then to `h3(byte[])`. The latter, DEX code item offset `0x3f9ec0`, reads the discriminator and, for decimal 33, two consecutive booleans. `qt0.b.c()` obtains one byte from the buffer each time and tests it against zero.
- The first boolean follows `tt0.g2 → tt0.n2.w2 → pt0.e0.A → pt0.f.c`. The final method logs the inverse of the argument as “Brushing session status stopped ?”. The second follows `tt0.h2 → tt0.n2.x2 → pt0.e0.d → pt0.v1.m`, where the vibrator component stores the new state and dispatches listeners. This distinction matters for timing a pause within a session.

These anchors establish how the app interprets received data. They do not establish that every firmware emits this packet on every transition or immediately after a new subscription. An idle subscription may receive nothing until the brush changes state.

## Driver-independent coach

`hum_local.motor.decode_motor_status(value)` accepts the bytes from Device Parameters and returns a `MotorStatus` or `None`. Keep one `MotorCoach` per handle. Pass a decoded status and the current monotonic time to `update(status, now)`, call `tick(now)` periodically while connected, and call `disconnect(now)` when monitoring ends. Each call returns a list of `CoachEvent` values with `kind`, `elapsed_seconds`, and an optional `prompt`.

The first observed motor-on starts a timer at zero. Motor-off pauses it when the session remains active. Both flags clearing ends the observation. Disconnecting returns an `interrupted` event for a session in progress, and a subsequent connection starts its own timing interval. Mid-session attachment misses any brushing before the first observed motor-on. Missed or delayed notifications can affect duration.

The local coach suggests upper right, upper left, lower left, and lower right in 30-second intervals of observed motor time, then emits a two-minute target event. The order is a local UI choice. No packet in this decoder identifies a mouth zone, and these timed prompts provide no measurement of where the user brushed. Colgate's Connect FAQ also specifically describes the **Smart Rhythm** model as providing guided brushing without live position feedback. [Colgate Connect FAQ](https://shop.colgate.com/pages/colgate-connect)

Colgate Connect 2.27.0 labels two guided-brushing options “Transition sounds” (`profileSettings_gbSettings_transitionSounds`) and “Highlight next zone” in the signed base APK's `resources.arsc`. In 2.13.0 `classes3.dex`, `CoachPlusViewModel.W8` (offset `0x24bc64`) calls the interface from `SoundInteractor.kt` and supplies a separate music URI. [Android feature matrix](android-feature-matrix.md)

The Windows coach and garden can speak the same area changes and the two-minute target with an installed system voice. Pausing holds the timer and stops a spoken prompt in progress. If the timer reaches an area boundary on the pause packet, its next prompt plays when brushing resumes. A lost connection ends the observation and cancels any pending cue. [Windows quick start](windows-quickstart.md)

For a first hardware check, subscribe to Device Parameters on one known handle, start and stop it by hand, and compare the received values and local timer against a stopwatch. Repeat with a pause, then disconnect during a run and verify it ends as interrupted. This test requires no command to operate the motor from the computer.

The desktop chooser on Windows was exercised against two simulated brushes with the same name. It connected to the selected handle using the platform's discovered Bluetooth object, then displayed start, pause, resume and finish. The two sessions produced separate per-handle files and both appeared in the family timeline. A real HE1 motor session is still needed to confirm the timing and notification sequence.
