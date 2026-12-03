# How a hum handle communicates

The Android package chooses a driver from the advertised model and services, then uses GATT for device state, streams, and pending brushings. The local client can use those features without logging into Colgate. Account-side history still needs its separate export. Colgate describes offline capture and the later app sync in its [application FAQ](https://shop.colgate.com/pages/colgate-connect).

## Discovery

Android 2.27.0, `classes3.dex`, class `tu0.v` methods j, m, h and p, distinguishes a normal advertisement by service `04000000-a1d0-4989-b640-cfb64e5c34e0`. For manufacturer ID `0x0460`, the first six bytes **after the company ID** hold a seamless-connection flag, a four-byte owner-device field, and a model byte. The client does not need the owner-device value. Model 6 maps to hum electric. Model 7 can map to hum battery or Low Entry depending on the app configuration. Codes 3 and 4 are also configuration dependent. Missing scan-response data leaves the model unknown. [Bluetooth SIG company number assignments](https://www.bluetooth.com/wp-content/uploads/Files/Specification/Assigned_Numbers.pdf)

On December 2, 2026, a Windows ARM64 scan received a device name starting with Hum, the normal service UUID, and company ID 1120. A subsequent scan received the service UUID without a decodable model. After combining partial advertisements by device identifier, the installed scanner observed model code 6, which Android maps to **hum electric**. No device address or owner field is needed in the research record. Household ownership, GATT connectivity and session transfer were not established by these advertisements.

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

The name `SENSORS_DETECTIONS` is insufficient evidence that current hum firmware emits a live zone there. In the inspected 2.27.0 DEX disassembly, the only direct field references to that enum member (`vt0.a.l`) are its initialization and inclusion in the enum array. The base APK contains model-data resources with names starting with `gru_data_cb1`, `gru_data_ce2`, `gru_data_ce1_cluster` and `gru_data_glint_cluster`; the arm64 split contains `libkml_jni.so`. Their presence makes local processing worth investigating. It does not establish an exact classifier or a particular resource mapping for a given handle. For a portable replacement, the next experiment is to compare labeled live samples with the app's zone transitions while the manufacturer app is still available.

## Validate against one handle

1. Record the model name shown by Connect, firmware version if available, and an anonymous local alias. A child using a normal BLE hum follows the same procedure as an adult.
2. Sync and export existing data first. Close the app and wake the selected brush near the laptop. Save the service inventory privately. Check that the advertised model, service set and count API agree.
3. Time a new session with a stopwatch, including a distinct pause. Compare the local start, stop and active seconds with the app. For an offline capture, brush for at least ten seconds with the app closed and examine the pending count **before** reopening Connect.
4. On a newly made test session, capture the same queue head twice, then compare counts and bytes. Save successfully decoded records under the handle alias. Advancing a queue or syncing through the official app can remove the comparison sample.
5. Compare schedule-based prompts separately from measured coverage. For coverage, label which region is actually brushed during short test intervals, then compare the online app's displayed regions with local sensor features. Repeat with left and right hand use and a second handle. Store only synthetic or independently anonymized fixtures in the repository.
