# How a hum handle communicates

The Android package chooses a driver from the advertised model and services, then uses GATT for device state, streams, and pending brushings. The local client can use those features without logging into Colgate. Account-side history still needs its separate export. Colgate describes offline capture and the later app sync in its [application FAQ](https://shop.colgate.com/pages/colgate-connect).

## Discovery

Android 2.27.0, `classes3.dex`, class `tu0.v` methods j, m, h and p, distinguishes a normal advertisement by service `04000000-a1d0-4989-b640-cfb64e5c34e0`. For manufacturer ID `0x0460`, the first six bytes **after the company ID** hold a seamless-connection flag, a four-byte owner-device field, and a model byte. The client does not need the owner-device value. Model 6 maps to hum electric. Model 7 can map to hum battery or Low Entry depending on the app configuration. Codes 3 and 4 are also configuration dependent. Missing scan-response data leaves the model unknown. [Bluetooth SIG company number assignments](https://www.bluetooth.com/wp-content/uploads/Files/Specification/Assigned_Numbers.pdf)

On December 2, 2026, a Windows ARM64 scan received a device name starting with Hum, the normal service UUID, and company ID 1120. A subsequent scan received the service UUID without a decodable model. After combining partial advertisements by device identifier, the installed scanner observed model code 6, which Android maps to **hum electric**. No device address or owner field is needed in the research record. Household ownership, GATT connectivity and session transfer were not established by these advertisements.

Later that day the owner placed three charging family handles near the same Windows laptop. Each advertised model code 6 and accepted a normal GATT connection. On all three, separate reads of the GAP name and the vendor's name parameter agreed. Each returned a distinct serial. The account's selected color can be changed, and the user can also edit the handle name. A color word in the name identifies the user's label. The app can default the displayed color to blue when a stored selection is absent (`fb0.g.a/b`).

All three handles reported firmware **2.0.18**, hardware **3.2**, and the same 17-byte version record. The file-service count was stable across repeated connections on each handle, including two nonempty queues and one empty queue. Only the count was requested. Queue-head retention after downloading a file, historical surface data, and live IMU samples still need a separate hardware trial.

### Non-destructive device information reads

| Information | Operation | Interpretation checked against Android 2.27.0 |
| --- | --- | --- |
| Firmware / hardware | Read service 04, characteristic 01 | For the observed normal-firmware layout, offsets 0 and 1 are the major and minor numbers. Bytes 2–3 contain the little-endian firmware build. Bytes 4–5 and 6–7 contain the little-endian hardware major and minor numbers. `tt0.n2.E2/y3/j3` |
| Battery on hum electric | Subscribe to 04/02, send the single query byte `22` (hex), and wait for a reply tagged `22` | Byte 1 is the percentage. A nonzero byte 4 sets the stock app's charging flag. All three reported this flag while docked, including both near-full handles. It does not distinguish an active charge cycle from a near-full docked state in these observations. `jt0.f`, `qt0.b` |
| Configured name / serial | Send `38` or `30` (hex) as a single byte to 04/02 and wait for the matching tag | Bytes following the echoed tag are UTF-8 text. A one-byte name query reads the name. The same opcode with extra bytes is used by the stock app to change it. `tt0.n2.P/R`, `tt0.r2` |
| Pending recordings | Open file session, count Classic brushing files, close session | The operation reads the current handle queue. It omits file selection, streaming and advancement. [Android file commands](android-ble.md) |

The three GATT inventories matched. Each exposed sensors (01), OTA update (02), device (04), and files (06), plus standard GAP and GATT and the Nordic service UUID `FE59`. The legacy brushing service (05) was absent. Sensors exposed CC01, CC03, CC04 and CC07. The function of CC07 is unverified on this firmware. GATT inventory and identical sensitivity-factor replies establish that the handles expose the same interfaces. They do not establish motion accuracy.

Run `python -m hum_local info BRUSH_ID` for the name, decoded versions, battery state and pending count. Add `--serial` when you need a stable local identifier. If the manufacturer advertisement is unavailable, the command preserves the raw battery reply because the rechargeable and replaceable-battery models use different fields.

During the docked test, the percentage on one handle increased over successive reads. The other two remained near full. Byte 4 stayed set on all three, so the change in percentage supplied the stronger evidence of active charging. The Android settings formatter `wb0.z.i` preserves the numeric percentage. Its icon selectors `wb0.z.b/n` use their highest bucket above 75%. The handle's physical charge-light thresholds remain unverified.

### What a zero count tells us

A zero file count establishes that the handle has no pending Classic brushing files at the time of the query. Colgate documents offline brushing and storage for ten days. Its description leaves the behavior of a never-configured handle open. The signed Android app sets the handle's UTC clock on a normal connection (`tt0.n2.g0`). Whether the firmware requires that clock or a profile assignment before saving its first brushing remains unverified. Android also filters out records shorter than ten seconds after retrieving them. That later phone-side filter cannot establish why the handle's own queue is empty. [Colgate's description of offline brushing](https://www.colgatepalmolive.com/en-us/news/smartest-toothbrush)

There are two normal one-byte state queries on device parameters. On supported HE1 firmware, `3F` replies with the current app-install owner marker (little-endian 32-bit). The app treats zero as a wildcard. Query `32` returns the profile identifier (little-endian 32-bit), and the app treats 1 as shared mode. Both fields can change during setup and recovery. Neither supplies a history of past phone connections. A controlled test starts with an empty queue, runs the physical motor for at least 30 seconds with the phone app closed, then checks the count again before allowing the phone to sync. Keep the raw identifiers private. Android references include `tt0.n2.C2`, `dt0.b`, `nt0.i.A` and `nt0.h`.

## Check a family roster

The family status command uses the same `people` and `handles` entries as the family timeline. Add an optional `bluetooth_id` to a handle with a custom alias. Copy the identifier from `python -m hum_local scan --seconds 20` on the computer that will run the status check. Windows and Linux typically report a Bluetooth address. macOS reports a device UUID used on that Mac. If you already use a `hum-…` capture folder generated by the coach on this computer, use that folder name as the handle ID. Keep your roster private when it contains Bluetooth identifiers.

You can save the `model_code` from a verified scan of that same handle. When a later advertisement lacks its model byte, the status check can use the saved code to interpret its battery reply. The report identifies the model source as `advertisement` or `roster`.

This example uses invented aliases and an example Bluetooth address. The third handle is reserved for later registration.

```json
{"people": [
  {"id": "person-a", "handles": [{"id": "blue", "bluetooth_id": "02:11:22:33:44:55"}]},
  {"id": "person-b", "handles": [{"id": "hum-0123456789abcdef"}, {"id": "green"}]}
]}
```

Bring the handles within range, wake them, and close Colgate Connect on the paired phones. The scan runs for the specified time, then the command connects to matching roster handles one at a time.

```sh
python -m hum_local.family_status private/family-roster.json --seconds 20
```

The JSON report uses person and handle aliases. It shows firmware, hardware, supported battery information, and the pending brushing count when those reads succeed. The brush's charging flag can stay set at full charge, so compare percentage readings over time to check for active charging. Unassigned Hum devices contribute only to an aggregate count. The pending count uses the queue-count operation. On Classic models the command opens a file session, reads the count, and closes the session.

| Status | Meaning |
| --- | --- |
| `ok` | The requested readings succeeded. |
| `partial` | At least one reading succeeded, and either a reading was unavailable or disconnecting failed. |
| `not_readable` | The handle advertised, but the connection or reads returned no usable readings. |
| `not_advertising` | The scan found no advertisement that matched the registered handle. |
| `not_registered` | The roster entry has neither a Bluetooth identifier nor a generated coach alias. |

## GATT

In 2.27.0 the enums `vt0.b` and `vt0.a` construct UUIDs. The service template is `SS000000-a1d0-4989-b640-cfb64e5c34e0`. A characteristic is `CC0000SS-55d0-4989-b640-cfb64e5c34e0`. Use the discovered properties to choose reads, notifications or indications. The 2017 Ara-era Kolibree SDK uses the same UUID construction and several of the names. Compatibility with hum comes from the later Android app. [Legacy SDK artifact at its checked commit](https://github.com/cl4nk/Kolibree_Game_Jam/tree/9b799f44b9f00c8bd222341375c5c2b63cde7915/Assets/KolibreePlugin/Plugins/Android)

| Service SS | Characteristic CC and meaning |
| --- | --- |
| 01 Sensors | 01 raw IMU, 02 fused measurements, 03 detections, 04 stream control, 06 sensor information |
| 04 Device | 01 versions, 02 device parameters and motor notifications, 03 connection interval |
| 05 Brushing | 01 record count, 02 record indications, 03 record requests and queue management |
| 06 Files | 01 serialized file commands and responses, 02 file bytes |

## Live motion and coverage

For HE1 and HB1 the app's raw stream requests 50 Hz. An individual 20-byte value contains one little-endian unsigned 16-bit tick, followed by nine signed 16-bit values, in accelerometer, gyroscope and magnetometer order. The tick divided by 50 is seconds and wraps at 65536 ticks. The CLI keeps the raw counts, tick and host time. Physical units require device-specific scale and calibration. See `st0.f`, `tt0.n2.W/E1`, `au0.b.a` and `bt0.d` in Android 2.27.0. Live coverage also depends on model support and interpretation of those samples.

In the inspected 2.27.0 Android code, the only direct field references to `SENSORS_DETECTIONS` (`vt0.a.l`) are its initialization and inclusion in the enum array. For hum electric and hum battery, the guided-brushing code passes acceleration, angular velocity, pause state and the prompted mouth zone to an on-phone model. The callback reports a zone and a correctness flag. A comparison using labeled samples and the official app can establish whether an independent scorer gives similar feedback. [Guided brushing code and calibration](live-zones.md)

## Validate against one handle

1. Record the model name shown by Connect, firmware version if available, and an anonymous local alias. A child using a normal BLE hum follows the same procedure as an adult.
2. Sync and export existing data first. Close the app and wake the selected brush near the laptop. Save the service inventory privately. Check that the advertised model, service set and count API agree.
3. Time a new session with a stopwatch, including a distinct pause. Compare the local start, stop and active seconds with the app. For an offline capture, brush for at least ten seconds with the app closed and examine the pending count **before** reopening Connect.
4. On a newly made test session, capture the same queue head twice, then compare counts and bytes. Save successfully decoded records under the handle alias. Advancing a queue or syncing through the official app can remove the comparison sample.
5. Compare schedule-based prompts separately from measured coverage. For coverage, label which region is actually brushed during short test intervals, then compare the online app's displayed regions with local sensor features. Repeat with left and right hand use and a second handle. Store only synthetic or independently anonymized fixtures in the repository.
