# Hum device communication catalogue

Colgate Connect 2.27.0 uses three ordinary Bluetooth channels for the functions studied here. Device Parameters exchanges short command/reply messages and unsolicited status. The Sensors service streams motion. The Files service transfers queued recordings. The older Brushing service has its own queue protocol. This catalogue identifies messages by service, characteristic, **direction and length**. The same first byte can select either a query or a setting change.

The primary artifact is the signed `com.colgate.hum` base APK, Android version code 7002, SHA-256 `f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a`. Class and method names below are raw DEX names. The recorded HE1 observations are from normal firmware 2.0.18 and hardware 3.2. Other entries describe the app implementation and carry no physical confirmation unless specified. [APK verification](../evidence/android-2.27.0.json) · [Earlier release equivalents](android-releases.md) · [Hardware observations](bluetooth.md)

## From advertisement to GATT services

The app recognizes company `0460` and the advertised normal Device service. In the manufacturer payload after the two-byte company ID it reads the seamless-connection flag at byte 0, current owner field at bytes 1–4 and model code at byte 5. Service and manufacturer data can arrive in separate scan results. The app applies configuration to ambiguous model codes. Code 6 identifies HE1, while 7 can resolve to HB1 or Low Entry. Recheck the services after a connection. `tu0.v` decodes these fields, `if0.i` defines the named models, `st0.f.a` chooses the driver, and `wt0.x$a` discovers the runtime characteristics. [Discovery and model details](bluetooth.md)

**Byte order matters.** In Android 2.27.0, `tu0.v.h` wraps bytes 3–6 of the block including the company ID and reads a big-endian integer with Java's default byte order. Bleak strips the company ID, leaving bytes 1–4. The separate `3F` and `32` GATT replies use little-endian values after the echoed opcode. The [inspector tests](../tests/test_initialization.py) use asymmetric byte patterns and deliberately different owner markers. In a [separate physical check](bluetooth.md#four-he1-handles-on-windows) on December 25, 2026, the same four owner bytes on each HE1 produced different integers under those two conventions. Compare bytes in their respective wire orders and retain both observations.

All IDs and command bytes in the tables are hexadecimal. In the vendor UUIDs, substitute the two-digit service ID `SS` into `SS000000-a1d0-4989-b640-cfb64e5c34e0`, and the characteristic ID `CC` into `CC0000SS-55d0-4989-b640-cfb64e5c34e0`. The final column summarizes identical GATT properties across the three HE1 inventories. An advertised property describes transport capability. A reply or stream still needs an application-level decoder. [UUID constructors and transport](android-ble.md)

| SS/CC | Meaning and data direction | 2.27.0 locator | Observed HE1 properties |
| --- | --- | --- | --- |
| 01/01 | Raw IMU samples from brush to phone | `vt0.a.m`, `tt0.n2.i3`, `au0.b.a` | Notify |
| 01/02 | Sensor fusion, named by the SDK | `vt0.a.n` | Absent |
| 01/03 | Sensor detections, named by the SDK | `vt0.a.l` | Notify. No decoded payload or verified zone signal |
| 01/04 | Phone configures the raw stream | `vt0.a.k`, `tt0.n2.W/E1` | Read, write |
| 01/06 | Sensor info, named by the SDK | `vt0.a.j` | Absent |
| 01/07 | Unknown. Additional notification characteristic | Captured GATT inventory | Notify |
| 04/01 | Phone reads firmware/hardware version block | `vt0.a.h`, `tt0.n2.E2/y3/j3` | Read |
| 04/02 | Phone writes device parameter requests, brush notifies replies and events | `vt0.a.g`, `wt0.x.i1/h1`, `tt0.n2.h3` | Notify, write |
| 04/03 | Connection interval, named by the SDK | `vt0.a.i` | Absent |
| 05/01, 02, 03 | Legacy count read, returned header/data, phone record commands respectively | `vt0.a.o/p/q`, `zt0.d` | All absent |
| 06/01 | Phone writes a file command, brush notifies its status | `vt0.a.v`, `wt0.x.v0/X0` | Notify, write |
| 06/02 | Brush sends file bytes | `vt0.a.w`, `yt0.z$e` | Notify |

The APK also declares a separate firmware-update service and a Plaqless-specific service. Their presence adds no evidence of equivalent data on HE1. For 01/02, 01/03, 01/06 and 04/03, a search of the 2.27.0 disassembly found direct references to the corresponding enum fields only in the enum initialization and array. This leaves their exact payload semantics open.

## Device Parameters catalogue

Unless noted, these requests expect the same opcode in byte 0 of a notification. Offsets are from the beginning of the characteristic value. `qt0.b` wraps a little-endian byte buffer. Subscribe before writing, match on the reply opcode and serialize requests on the same channel. Other Device Parameters events can arrive between the write and its reply. [Transport sequencing](android-ble.md)

| Opcode and direction | Data interpreted by the stock app | Model / effect / locator |
| --- | --- | --- |
| `21` brush event | Bytes 1 and 2 are nonzero for session-active and motor-on respectively. The two flags can differ. | Common driver `tt0.n2.h3`. [Timer behavior](motor.md) |
| `22` phone query | HE1 percentage at byte 1, charging if byte 4 is nonzero. HB1 discrete battery level at byte 9. | One-byte request. `jt0.c.i`, `jt0.f.m`, `jt0.f$b.a`, `jt0.g.k`. HE1 battery and charging were observed. |
| `2C` brush event | Byte 1 maps to the SDK's `NOT_IN_STREAK` (0), `SHORT_STREAK` (1) or `LONG_STREAK` (2). The mapping rejects other codes. No length of streak in days is defined here. | Branch in `tt0.n2.h3`, then `ht0.b.d` and `ht0.b$a.a`. Unverified on physical HE1. |
| `30`, `38` phone queries | Device serial or configured name respectively, following the echoed tag. | Both were observed on HE1. A longer `38` request updates the name. `tt0.n2.R/P`, `tt0.r2`. |
| `32`, `3F` phone queries | Current profile identifier and app-install owner marker respectively. Both replies carry a four-byte identifier after the tag. | Both replied on four HE1 handles. These mutable settings cannot establish whether a handle ever paired. Profile ID 1 denotes shared mode and owner marker zero is treated as a wildcard. Keep individual values private. `nt0.i`, `nt0.h`, `tt0.n2.C2`, `dt0.b`. [Ownership evidence](bluetooth.md#four-he1-handles-on-windows) |
| `33` phone setting | Sets the handle clock from the phone's current time. | State-changing. `tt0.n2.g0` builds the command and logs the date. The code does not establish factory-new recording behavior before the first clock set. |
| `42 00`, `42 01`, `42 02`, `42 03` phone queries | Three magnetometer rotation-matrix columns and an offset vector. Each has three float32 values after the two reply header bytes. | `tt0.n2.h2/S2/T2`, `qt0.b.j`. [Calibration evidence](live-zones.md) |
| `43` phone query | Three float32 scale factors, starting at offset 1, in acceleration, gyroscope, magnetometer order. | `tt0.n2.V2/g2`, `qt0.b.j`; scale response observed on HE1. |
| `50` phone query | Byte 1 is the current mode ordinal, bytes 2–5 the unsigned little-endian last-update timestamp (epoch seconds), byte 6 the available-mode mask. The SDK's bit indices/ordinals are 0 Regular, 1 Slow, 2 Strong, 3 Polishing and 4 UserDefined. | The uncached getter emits **one byte**. A two-byte request is a **mode setting**. `ys0.e.i/a/k/j`, `ys0.a`, `ys0.g`, `qt0.b.d/q`. The app enables the reader for HE1 and HB1 in `ys0.d.a` via `if0.i.t`. Actual available modes depend on the returned mask and handle. Each of the three HE1 handles queried for modes returned mask 07. Two reported Regular and one reported Slow. |

The exact `50` path is `ys0.e.g → tt0.n2.h0 → tt0.n2.O2 → wt0.x.a1`. It uses the Device Parameters characteristic held in `wt0.x.l`. This matters when comparing command bytes across different characteristics. The app's mode list is broader than the controls advertised for any one brush.

The CLI can read the optional mode fields with `python -m hum_local info BRUSH_ID --modes`. All three handles queried for modes reported Regular, Slow and Strong in this reply. The four-byte timestamp refers to a mode update. The observed zero timestamp on two handles supplies no evidence about their current clock setting.

## What the stock app did when adding a brush

**December 24, 2026 summary of existing evidence.** These are static code reads and simulated-link observations, not a completed setup on a physical new handle. [New-brush guide](brush-setup.md#brand-new-or-never-set-up) · [Original onboarding work](https://github.com/qayshp/hum-local/issues/2)

- **Account before brush setup.** Fresh offline Android guests reached `OnboardingActivity` in 2.16.0 (December 3) and 2.27.0 (December 11) but not brush setup through the anonymous screens exercised. A signed-in 2.17.0 guest then showed the game card and reached **Add new device**. [Observed launches](android-retirement-test.md#observed-launches) · [Mac emulator launch](android-games.md#mac-emulator-launch)
- **Add new device against a virtual HE1.** Unmodified Connect 2.17.0 (6825), in a disposable copy of the December 11 signed-in checkpoint, read versions (`04/01`), requested bootloader information (`4D`), then the calibration selectors (`42 00`–`42 03`) and the scale factors (`43`). It requested a blue identification pulse (`15` with parameters) and disconnected. In `classes3.dex`, `sl0.z` accepts success byte `01` on commands `10`–`17` except `13`. With `15 01` and `11 01` replies the idle fixture reached **Found** and **Connect device**. The fixture treats the `13` write followed by `11 00` as the setup pair; what those two commands do to a real brush's stored files is unverified. [Pairing observations](bluetooth-lab.md#connect-2170-pairing-on-the-mac) · [Fixture](../tools/bluetooth-lab/stock_virtual_brush.py)
- **Around a connection.** The app [sets the UTC clock](clock-calibration.md#set-the-clock-on-one-brush) (`33`) on a normal connection, updates the configured name with `38` plus text, and reads or writes the profile identifier (`32`) and owner marker (`3F`) during setup or recovery. The pairing worker sends `UpdateToothbrushData`, brush identifiers and version metadata, to the account. The iPhone frameworks expose the same family of file, record and sensor operations, but no iPhone onboarding transaction was observed. [Firmware test](firmware.md#virtual-he1-in-the-stock-app) · [iPhone Bluetooth interfaces](ios-bluetooth-history.md)

Whether any of these writes is required before a brand-new handle stores its first offline brushing, or dates it correctly, remains unknown. The three December 2 calibration inventories agreed. Owner and profile checks timed out then. On December 25 [all four inspected HE1 handles](bluetooth.md#four-he1-handles-on-windows) answered both queries. None was a verified never-configured control.

## History and live streaming

| Channel | Phone request or operation | Reply and handling |
| --- | --- | --- |
| 06/01 | `00 00` open, `01 01` count Classic files, `00 01` close | A successful count response has zero at byte 1 and a signed little-endian 16-bit count at bytes 2–3. The local reader rejects negative counts. These operations were exercised on HE1. This is the pending queue size. |
| 06/01 + 06/02 | `02 01` select by Classic file type, `03` stream | Subscribe to 06/02 before streaming. Reassemble complete bytes, verify six-byte generic header, declared length and four-byte CRC32. Neither request contains a historical index. Two successive selections and a [fresh connection on one HE1](android-ble.md#physical-he1-transfer-on-windows) returned identical bytes with the count still four. |
| 06/01 | `04` after receiving a valid file | The app requests erasure after staging the file and before native processing. Whether this advances the queue and preserves the other files remains untested on hardware. Ordinary local reads omit it. The separate [disposable erase trial](android-ble.md#disposable-erase-trial) sends it explicitly. |
| 05/01 + 05/03 → 05/02 | Read record count, then `03` for header or `04 <index:u16le>` for a fragment | Legacy 13-byte header starts with 01; 20-byte indexed fragments start with 02. A distinct app operation explicitly deletes the record. This service was absent on the observed HE1 firmware. |
| 01/04 + 01/01 | Four-byte streaming configuration sets enable, reserved/zero, rate selector `32` and right-handed flag | `01 00 32 01` enables the right-handed raw stream; `00 00 32 01` disables it. These change stream state. Each 20-byte sample consists of a tick and nine signed sensor axes. Timed prompts, estimated mouth position and measured coverage require different evidence. |

`ut0.a.a` chooses the file reader by characteristic availability and falls back to the legacy reader; `st0.f.a` chooses the model-specific driver. The common HE1/HB1 file type is Classic (01). Plaqless, Glint and Pulse Adopt have other type codes. Within a model, Android uses firmware-dependent capability predicates, so model or presence of the encompassing service alone does not validate every command. A single BLE write completion reports transport success. A file-status notification, validated file CRC and repeatable queue read answer different questions. [File commands, status sequencing and locators](android-ble.md) · [Legacy protocol](legacy-history.md) · [File payload decoding](stored-files.md) · [Live signal processing](live-zones.md)
