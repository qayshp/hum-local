# How a hum handle communicates

For a new or previously used brush, start with [brush setup](brush-setup.md). Colgate's US account deadline passed on December 11, 2026. The local tools connect directly over Bluetooth without a Colgate login. The handle's pending queue is separate from history already saved on a phone or server. [Retirement and preservation options](retirement.md)

The archived Android app chooses a driver from the advertised model and services, then uses GATT for device state, streams and pending brushings. Windows read device information and queue counts on [four Hum Electric handles](#four-he1-handles-on-windows) and [downloaded one distinct recording](android-ble.md#physical-he1-transfer-on-windows) from one of them. The [combined motor, motion and file trial](hardware-trial.md) has passed [simulated tests](bluetooth-lab.md) and still needs a spare.

## Discovery

Android 2.27.0, `classes3.dex`, class `tu0.v` methods j, m, h and p, distinguishes a normal advertisement by service `04000000-a1d0-4989-b640-cfb64e5c34e0`. For manufacturer ID `0x0460`, the first six bytes **after the company ID** hold a seamless-connection flag, a four-byte owner-device field, and a model byte. The client does not need the owner-device value. Model 6 maps to hum electric. Model 7 can map to hum battery or Low Entry depending on the app configuration. Codes 3 and 4 are also configuration dependent. Missing scan-response data leaves the model unknown. [Bluetooth SIG company number assignments](https://www.bluetooth.com/wp-content/uploads/Files/Specification/Assigned_Numbers.pdf)

On December 2, 2026, a Windows ARM64 scan received a device name starting with Hum, the normal service UUID, and company ID 1120. A subsequent scan received the service UUID without a decodable model. After combining partial advertisements by device identifier, the installed scanner observed model code 6, which Android maps to **hum electric**. No device address or owner field is needed in the research record. Household ownership, GATT connectivity and session transfer were not established by these advertisements.

Later that day the owner placed three charging family handles near the same Windows laptop. Each advertised model code 6 and accepted a normal GATT connection. On all three, separate reads of the GAP name and the vendor's name parameter agreed. Each returned a distinct serial. The account's selected color can be changed, and the user can also edit the handle name. A color word in the name identifies the user's label. The app can default the displayed color to blue when a stored selection is absent (`fb0.g.a/b`).

All three handles reported firmware **2.0.18**, hardware **3.2**, and the same 17-byte version record. The owner described two as previously configured and one as never paired with a phone. All three returned [sensor calibration replies](clock-calibration.md#read-a-handles-motion-calibration). The file-service count was stable across repeated connections that evening. Two queues were nonempty and one was empty. The highest count exceeded 90 Classic files on both reads. No file was selected or streamed, so the age and readability of those files, the queue capacity and the behavior when full remain unknown.

### Non-destructive device information reads

| Information | Operation | Interpretation checked against Android 2.27.0 |
| --- | --- | --- |
| Firmware / hardware | Read service 04, characteristic 01 | For the observed normal-firmware layout, offsets 0 and 1 are the major and minor numbers. Bytes 2–3 contain the little-endian firmware build. Bytes 4–5 and 6–7 contain the little-endian hardware major and minor numbers. `tt0.n2.E2/y3/j3` |
| Battery on hum electric | Subscribe to 04/02, send the single query byte `22` (hex), and wait for a reply tagged `22` | Byte 1 is the percentage. A nonzero byte 4 sets the stock app's charging flag. All three reported this flag while docked, including both near-full handles. It does not distinguish an active charge cycle from a near-full docked state in these observations. `jt0.f`, `qt0.b` |
| Configured name / serial | Send `38` or `30` (hex) as a single byte to 04/02 and wait for the matching tag | Bytes following the echoed tag are UTF-8 text. A one-byte name query reads the name. The same opcode with extra bytes is used by the stock app to change it. `tt0.n2.P/R`, `tt0.r2` |
| Pending recordings | Open file session, count Classic brushing files, close session | The operation reads the pending count and omits file selection, streaming and erasure. [Android file commands](android-ble.md) |

The three GATT inventories matched. Each exposed sensors (01), OTA update (02), device (04), and files (06), plus standard GAP and GATT and the Nordic service UUID `FE59`. The legacy brushing service (05) was absent. Sensors exposed CC01, CC03, CC04 and CC07. The function of CC07 is unverified on this firmware. GATT inventory and identical sensitivity-factor replies establish that the handles expose the same interfaces. They do not establish motion accuracy.

Run `python -m hum_local info BRUSH_ID` for the name, decoded versions, battery state and pending count. Add `--serial` for a private comparison of handle serials. The [roster](#check-a-family-roster) matches local Bluetooth identifiers. Serial stability across platforms is unverified. If the manufacturer advertisement is unavailable, the command preserves the raw battery reply because the rechargeable and replaceable-battery models use different fields. Check the `errors` field on partial results. A null `pending_classic_brushings` means the count is unknown.

During the docked test, one handle rose from 78% to 79% while the other two stayed at 97%. Byte 4 stayed set on all three, so the change in percentage supplied the stronger evidence of active charging. The Android settings formatter `wb0.z.i` preserves the numeric percentage. Its icon selectors `wb0.z.b/n` use their highest bucket above 75%. The handle's physical charge-light thresholds remain unverified.

### What a zero count tells us

On December 2 the HE1 reported as never paired had a factory-style name and an empty queue. A different HE1 reported pending files twice that day, then zero on December 3. Its Windows identifier, configured name and versions matched. Two separate open/count/close sessions each returned the complete count reply `01 00 00 00`. We have no trace of the intervening change or file timestamps to match against the recovered phone history.

A successful zero count on the Classic file service means the handle reported no pending Classic files at that moment. Colgate described ten days of offline storage. That description leaves the behavior of a never-configured handle open. The signed Android app sets the handle's UTC clock on a normal connection (`tt0.n2.g0`). Whether the firmware requires that clock or a profile assignment before saving its first brushing remains unverified. Android also filters out records shorter than ten seconds after retrieving them. That later phone-side filter cannot establish why the handle's own queue is empty. [Colgate's description of offline brushing](https://www.colgatepalmolive.com/en-us/news/smartest-toothbrush)

The Android code interprets two one-byte device parameter queries on supported HE1 firmware. It reads `3F` as the current app-install owner marker and `32` as the profile identifier, both little-endian 32-bit values. The app treats owner marker zero as a wildcard and profile ID 1 as shared mode. Both fields can change during setup and recovery. Neither supplies a history of past phone connections or establishes who made a stored recording. Android references include `tt0.n2.C2`, `dt0.b`, `nt0.i.A` and `nt0.h`.

Plain `info` skips these markers. The [HE1 inspector](brush-setup.md#inspect-one-he1-without-changing-settings) sends only one-byte getters on 04/02 and opens, counts and closes a Classic file session on 06/01. It keeps [advertised and queried values separate](device-communication.md#from-advertisement-to-gatt-services). Missing data, errors and zero are distinct. The [desktop family coach](brush-setup.md#add-a-brush-to-family-coach) uses the same inspection when adding a brush. On later coaching connections it checks the local alias, model, normal firmware and serial before saving observations. No marker is used to infer a person.

The December 2 follow-up attempts to check owner and profile timed out on all three handles. A separate scan captured no usable owner field. The logs cannot tell whether either query reached the handle. Both identifiers are unknown **for that date**. The observed zero was a file count. [Read-only inspection work](https://github.com/qayshp/hum-local/issues/3)

### Four HE1 handles on Windows

**December 25, 2026, Pacific time.** On Windows 11 ARM64 with CPython 3.12.10 and Bleak 3.1.0, the [inspector at 100f316](https://github.com/qayshp/hum-local/blob/100f3169986476918f3486f41f136bbf52adb6a3/hum_local/device_info.py) identified four distinct serials. All four advertised model 6 and reported normal firmware **2.0.18**, hardware **3.2**. Three serials and configured names matched the December 2 inventory. The fourth was confirmed separately. A faint earlier advertisement without a usable name or serial cannot be attributed retrospectively.

For each selected handle we read versions on 04/01, sent one-byte getters on 04/02 for serial (`30`), name (`38`), battery (`22`), owner (`3F`) and profile (`32`), then opened, counted and closed the Classic file session. Inspection alone selected no recording and changed no settings. The [subsequent transfer](android-ble.md#physical-he1-transfer-on-windows) was a separate operation on just the fourth handle.

- **Owner and profile.** All four returned nonzero owner markers and profile values other than zero or shared ID 1. The original three shared one owner marker and had three different profiles. We did not establish whether the fourth shared that marker. A shared installation marker cannot distinguish users.
- **Byte order.** On each handle the advertised and queried owner integers differed. Converting the advertised value back to four big-endian bytes and the queried value to four little-endian bytes gave identical bytes for each pair. Keep the [two readings separate](device-communication.md#from-advertisement-to-gatt-services). Other firmware and mismatched payloads remain possible.
- **Replacement.** The brush reported never paired on December 2 kept its factory-style name. It now had a nonzero marker, a distinct profile and a repeatedly positive pending count. Treat it as already configured for preservation. We lack a trace of the intervening steps, a verified first brushing or an independent time reference. This is no longer a clean control for [first use](https://github.com/qayshp/hum-local/issues/5).
- **Partial readings.** Longer scans helped join service and manufacturer data for the same current identifier. The seamless flag varied across scans of the same handle. One attempt returned 0% battery and disconnected before a count. After bringing the brushes closer and waiting, a retry gave a nonzero battery reading and a count. Keep the first count unknown. Neither signal strength nor the flag establishes setup state.

### Compare a handle with saved iPhone history

In a private comparison on December 25, three of the four hardware serials matched `toothbrushSerial` in [recovered iPhone brushing rows](ios-local-history.md#review-profile-links-before-assigning-history). The replacement serial had no matching brushing row in that export. A missing match says nothing about records elsewhere or phone pairing.

We compared profile IDs on the fourth handle only. Its live `32` value matched the saved `profileObjectId` on every row for its serial and the linked profile's `remoteObjectId`. Those rows used model **CE2** even though the handle advertised **HE1**. Compare the [separate mixed-label example](firmware.md#what-the-client-authenticates). Preserve the model from each source. Neither observation establishes firmware interchangeability.

These matches support manual verification. They do not identify the person who made a new recording, prove serial stability under migration or justify automatic reassignment. Check the handle and person separately, keep historical links and use [explicit archive assignments](brush-setup.md#keep-two-users-history-separate). [Cross-platform identity work](https://github.com/qayshp/hum-local/issues/4)

## Check a family roster

The family status command uses the same `people` and `handles` entries as the family timeline. Add an optional `bluetooth_id` to a handle with a custom alias. Copy the identifier from `python -m hum_local scan --seconds 20` on the computer that will run the status check. Windows and Linux typically report a Bluetooth address. macOS reports a device UUID used on that Mac. If you already use a `hum-…` capture folder generated by the coach on this computer, use that folder name as the handle ID. Keep your roster private when it contains Bluetooth identifiers.

You can save the `model_code` from a verified scan of that same handle. When a later advertisement lacks its model byte, the status check can use the saved code to interpret its battery reply. The report identifies the model source as `advertisement` or `roster`.

The [status reader](../hum_local/family_status.py) ignores the `serial` and `windows_ble_address` notes in early Windows inventories. Use `bluetooth_id` for matching a custom alias. The [generated capture alias](../hum_local/transport.py) also derives from the local Bluetooth identifier. A serial can help you check a handle manually, but the software cannot yet [match it across computers](https://github.com/qayshp/hum-local/issues/4).

This example uses invented aliases and an example Bluetooth address. The third handle is reserved for later registration.

```json
{"people": [
  {"id": "person-a", "handles": [{"id": "blue", "bluetooth_id": "02:11:22:33:44:55"}]},
  {"id": "person-b", "handles": [{"id": "hum-0123456789abcdef"}, {"id": "green"}]}
]}
```

Bring the handles within range, wake them and keep other phones from connecting. Leave Colgate Connect closed. The scan runs for the specified time, then the command connects to matching roster handles one at a time.

```sh
python -m hum_local.family_status private/family-roster.json --seconds 20
```

The JSON report uses person and handle aliases. It shows firmware, hardware, supported battery information, and the pending brushing count when those reads succeed. Unassigned Hum devices contribute only to an aggregate count. On Classic models the command opens a file session, reads the count, and closes the session.

The December 3 Windows test roster had five people and six handle entries, including a replacement and its predecessor. Three entries had verified Bluetooth identifiers. One partial result had versions and a count but no model or battery percentage. A later reading on another handle used its saved model code to decode the battery. The scan also detected an unassigned Hum while a registered handle was missing. There was no basis to link the two.

Each Bluetooth identifier can appear only once in a status roster. Editing a roster changes local attribution only. Before reassigning a handle, [separate live captures and SQLite history](brush-setup.md#keep-two-users-history-separate).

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

In the inspected 2.27.0 Android code, the only direct field references to `SENSORS_DETECTIONS` (`vt0.a.l`) are its initialization and inclusion in the enum array. For hum electric and hum battery, the guided-brushing code passes acceleration, angular velocity, pause state and the prompted mouth zone to an on-phone model. The callback reports a zone and a correctness flag. Compare independent observations with [archived model replay](live-zones.md) to evaluate the feedback without launching the retired app.

## Validate against one handle

1. Choose a handle you're authorized to test. Keep Colgate Connect closed and preserve any [existing history](retirement.md) separately. A stock sync can request erasure of the selected file.
2. Record the advertised model, firmware, service inventory and a private alias. For a queue trial, use a spare with a confirmed empty Classic queue. Stop if the count is unavailable or positive.
3. To check recording alone, disconnect the local client, run the brush by hand for about 35 seconds, stop it and recheck the count with `python -m hum_local count BRUSH_ID`. A rise from zero to one shows a pending file appeared. Its contents and timestamp still need verification.
4. For that one disposable file, the [repeatability probe](android-ble.md#checking-whether-a-read-keeps-the-record) compares counts and downloaded bytes. To test motor timing and file retention together, start the [combined trial](hardware-trial.md) on an **empty** queue. Compare observed motor time against a stopwatch. Neither trial sends an erase request. The [observed repeat](android-ble.md#physical-he1-transfer-on-windows) involved an existing queue with no independent timing reference.
5. Evaluate timed prompts separately from [observer-labeled motion](labeled-trials.md). Keep all personal records, identifiers and captures private.
