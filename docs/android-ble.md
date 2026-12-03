# BLE behavior in Colgate Connect 2.27.0

These observations come from the signed Android app. The identifiers refer to raw DEX class names. Actual services and firmware behavior should be recorded per brush. [APK fingerprints and reproducible tools](android-releases.md)

## GATT layout and model selection

The service UUID template is `SS000000-a1d0-4989-b640-cfb64e5c34e0`. The characteristic template is `CC0000SS-55d0-4989-b640-cfb64e5c34e0`. Replace SS and CC with two hexadecimal digits. `vt0.b` constructs service UUIDs and `vt0.a` constructs characteristics. Service 04 / characteristic 02, for example, expands to `02000004-55d0-4989-b640-cfb64e5c34e0`.

| SS | CC | Android role |
| --- | --- | --- |
| 01 | 01 / 02 / 03 | Raw motion / sensor fusion / detections |
| 01 | 04 / 06 | Sensor streaming control / sensor info |
| 04 | 01 / 02 / 03 | Versions / device parameters / connection interval |
| 05 | 01 / 02 / 03 | Record count / record indication / record commands |
| 06 | 01 / 02 | File command and replies / file data notifications |

The app also defines services 02 for firmware updates and 07 for Plaqless models. The firmware update service provides no required step in the history or live workflows traced here.

The model enum `if0.i` identifies Hum Electric as HE1 and Hum Battery as HB1. Their switch values 5 and 8 in `st0.f$a` route through `st0.f.a` to `tt0.h` and `tt0.e`. Both inherit `tt0.n2.z1()`, which returns file type BRUSHING (01). Other subclasses override it for PLAQLESS (02), GLINT (03), or PULSE_ADOPT (04). `ut0.a.a` chooses the type 06 file protocol when the file command characteristic exists. Otherwise it instantiates the type 05 reader `zt0.d`. Discover the characteristics after connecting.

## File transfer for HE1 and HB1

All commands below go to service 06 / CC01. The app awaits a characteristic notification on the same CC for each command, in addition to the transport completing its write. A subscription should be in place before issuing the command. Serialize requests. `wt0.x.X0` selects the response characteristic, and `wt0.x.r1` sets a 4,500 ms reply timeout. `wt0.x.h1` checks byte 0 against the command ID specifically on device parameters. Its file-command path accepts the first response on CC01. A client that makes a second request after a timeout could misassign a late reply, so a new connection is the clearest recovery boundary.

| Request bytes, hexadecimal | App behavior | Reply consumed by the app | Code locator |
| --- | --- | --- | --- |
| `00 00` | Open file session | Byte 1 must be zero | `yt0.o.a`, `yt0.o$b` |
| `01 01` | Count files of type BRUSHING | Byte 1 status, signed 16-bit little-endian count at offset 2 if successful | `yt0.z.e`, `yt0.z$a` |
| `02 01` | Select a file of this type | Byte 1 must be zero | `yt0.z.d`, `yt0.z$j` |
| `03` | Stream selected file | Byte 1 must be zero. File data arrives on CC02. | `yt0.z.w`, `yt0.z$k`, `yt0.z.o` |
| `04` | Normal app sends this optional step after assembling the file | Byte 1 must be zero | `yt0.z.t`, `yt0.z.n`, `yt0.z$b` |
| `00 01` | Close file session | The app waits for a reply then discards its contents | `yt0.z.c`, `yt0.z.m` |

Subscribe to CC02 before starting the stream and allow data to arrive before the command callback finishes. `yt0.z$e` iterates from index zero to the end of each notification, concatenating every byte. The first six bytes form a generic header with a 32-bit little-endian payload length at offset 2. A maximum of 10,240 payload bytes is enforced by `yt0.r0$c`. The following four bytes after the payload are a little-endian CRC32 over the entire header and payload (`yt0.j0`, `yt0.l0$a`, `ts0.d.a`, `yt0.m0`). These checks allow transport code to detect truncation or corrupt data before storing a record.

All three archived Android releases select a brushing by file **type**. The request contains no record number. Their ordinary extraction path receives and validates the file, stages its bytes in a temporary file, then sends the one-byte `04` command and waits for success before native processing. In 2.27.0 the staging directory is named `kml_corrupted`. It stores the header and payload after transport CRC validation. Normal completion or disposal requests deletion of the temporary file. Durable history storage before `04` remains unverified.

| Android release | Staging and sequencing in `classes3.dex` | Final command |
| --- | --- | --- |
| 2.11.0 | `zk0.g.k` at `0x491568`, `zk0.v0.J/K` | `zk0.v0.x` at `0x492d10` |
| 2.13.0 | `jl0.g.k` at `0x33f8fc`, `jl0.v0.J/K` | `jl0.v0.x` at `0x341318` |
| 2.27.0 | `yt0.g.k` at `0x479098`, `yt0.z.u` and `yt0.z$i.c` | `yt0.z.n` at `0x47acb4` |

Treat `04` as potentially consuming. The Android code shows the order of requests. A physical handle determines whether it advances a cursor, marks an item as read, or removes it, and whether selection, streaming, closing, or disconnecting can change the queue even without that command. The local first-file reader omits `04`. Test it on a fresh test brushing, compare the queue size, and repeat the identical selection before claiming repeatable non-consuming retrieval. An unchanged first file can keep earlier entries inaccessible.

## Legacy record service

`wt0.x.C0` reads service 05 / CC01 and takes its first two bytes as an unsigned little-endian count. `zt0.d` requests the record header and indexed data packets through CC03 and expects status/data on CC02. It validates a header flag of 1 and length of 13, and a packet flag of 2 and length of 20. `zt0.d.k` separately calls an operation explicitly labeled as deleting the record (`wt0.x.V0`). A preservation client can begin by reading the count without modifying the queue.

## Live motion

The HE1 and HB1 drivers inherit the raw-motion path in `tt0.n2.W` and `tt0.n2.E1`. `pt0.m$a.toString` names its two booleans raw data enabled and right-handed. Subscribe to service 01 / CC01, then write **four bytes** to service 01 / CC04. Byte 0 is 1 to enable raw data or 0 to stop, byte 1 is zero, byte 2 is 50 decimal (0x32), and byte 3 is 1 for right-handed or 0 for left-handed. For example, the right-handed start payload is `01 00 32 01` and its stop payload is `00 00 32 01`. The physical brush button can control the motor while the client receives telemetry.

The common raw parser `au0.b.a` reads the following 20-byte prefix, little-endian. `bt0.d` names the vectors.

| Byte offsets | Field | Representation |
| --- | --- | --- |
| 0–1 | Sample counter/time | uint16, divided by 50 to obtain seconds |
| 2–7 | Acceleration X, Y, Z | Three int16 |
| 8–13 | Gyroscope X, Y, Z | Three int16 |
| 14–19 | Magnetometer X, Y, Z | Three int16 |

The app applies scale and offsets to these vectors and a rotation matrix to the magnetometer. The raw parser waits for the magnetometer matrix before delivering calibrated samples. An independent logger can record integer counts while calibration is under investigation. The timestamp field has a 16-bit range, so preserve the raw tick and a local monotonic receive timestamp for ordering.

Live confidence, tooth location, and coverage require another stage. `bt0.d` converts timestamp, acceleration and gyroscope into native KML `RawData`. The application packages `libkml_jni.so`, including supervised brushing processing and checkup routines. The raw stream itself carries nine sensor axes and timing. A timed zone prompt is feasible independently. Automatically labeling mouth zones needs a validated mapping or inference implementation and reference data. A useful validation trial has an adult move the brush through a known, recorded sequence while comparing local samples and the official app's reported zones from separate trials.
