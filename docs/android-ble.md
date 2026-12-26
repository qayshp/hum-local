# BLE behavior across Colgate Connect releases

The main trace follows the signed Colgate Connect 2.27.0 Android app. The identifiers refer to raw DEX class names. The commands below describe the stock app's implementation and separate Hum Local desktop trials. The [Hum Local Android preview](android-standalone-coach.md) targets HE1 only. For an unfamiliar handle, start with the [new and previously used brush guide](brush-setup.md). [APK fingerprints and reproducible tools](android-releases.md) · [Cross-release comparison](#cross-release-comparison)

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
| `04` | App requests erasure of the selected file after assembling it | Byte 1 must be zero | `yt0.z.t`, `yt0.z.n`, `yt0.z$b` |
| `00 01` | Close file session | The app waits for a reply then discards its contents | `yt0.z.c`, `yt0.z.m` |

Subscribe to CC02 before starting the stream and allow data to arrive before the command callback finishes. `yt0.z$e` iterates from index zero to the end of each notification, concatenating every byte. The first six bytes form a generic header with a 32-bit little-endian payload length at offset 2. A maximum of 10,240 payload bytes is enforced by `yt0.r0$c`. The following four bytes after the payload are a little-endian CRC32 over the entire header and payload (`yt0.j0`, `yt0.l0$a`, `ts0.d.a`, `yt0.m0`). These checks allow transport code to detect truncation or corrupt data before storing a record.

The local client sends no further file command after an uncertain write, timeout, or truncated acknowledgment. The file reply handler cannot reliably distinguish a late notification from the response to a new command. Normal sessions still send the close command. A new GATT connection is the recovery boundary.

The three Android releases traced in the table below select a brushing by file **type**. The request contains no record number. Their ordinary extraction path receives and validates the file, stages its bytes in a temporary file, then sends the one-byte `04` command and waits for success before native processing. In 2.27.0 the staging directory is named `kml_corrupted`. It stores the header and payload after transport CRC validation. Normal completion or disposal requests deletion of the temporary file. Durable history storage before `04` remains unverified.

| Android release | Staging and sequencing in `classes3.dex` | Final command |
| --- | --- | --- |
| 2.11.0 | `zk0.g.k` at `0x491568`, `zk0.v0.J/K` | `zk0.v0.x` at `0x492d10` |
| 2.13.0 | `jl0.g.k` at `0x33f8fc`, `jl0.v0.J/K` | `jl0.v0.x` at `0x341318` |
| 2.27.0 | `yt0.g.k` at `0x479098`, `yt0.z.u` and `yt0.z$i.c` | `yt0.z.n` at `0x47acb4` |

The Android 1.16.0 diagnostic in `be0.b0.o` starts with `fileSession.getAndEraseS…`. Its implementation `be0.v0.c` selects the branch in `be0.v0.G` that issues only `04` after assembling the file. A separate `be0.b0.E` diagnostic identifies file selection. The iPhone framework names its corresponding operation `eraseSelectedFile`. The app intends to erase the selected file. Whether a particular handle removes bytes, advances a cursor or marks the file read is a firmware question. The local first-file reader omits `04`. A repeated read on one disposable brushing can establish whether selection, streaming, closing and disconnecting together leave that queue entry available. [iPhone file-service symbols](ios-bluetooth-history.md)

### Checking whether a read keeps the record

Use a handle whose queue was empty and run one disposable brushing with Colgate Connect closed. Put the resulting files in a local private directory.

```sh
python -m hum_local.history_probe BRUSH_ID --out-dir private/test-brushing
python -m hum_local.stored_file private/test-brushing/first.brush
```

The first connection checks for exactly one pending file and saves the selected bytes after CRC verification. The next connection checks the count and repeats the read into a second file. A third connection checks the final count. The selector also rechecks the count within each transfer session. The probe omits command `04`. It stops after an unexpected count or transfer warning and keeps any verified bytes it has saved.

A `repeatable` report means the count was one at all three checkpoints, and both saved files had matching SHA-256 digests. This validates the combined read, close and reconnect sequence for the tested record and firmware. It gives no evidence about the effect of `04` or whether the firmware can expose the next queued record. The three-connection probe passed with a simulated GATT peripheral. The [physical Windows transfer](#physical-he1-transfer-on-windows) used a different sequence on a nonempty queue. Confirm a spare's queue is empty immediately before the [disposable brushing trial](hardware-trial.md), which remains pending.

### Checking whether selection can reach a second record

The `classes3.dex` in each of seven signed Android versions contains six direct calls to its Classic file-command writer. Those calls open and close the session, count by file type, select by type, stream, and erase. The SDK calls the two-byte selector `selectNextFile` in 1.16.x, 2.17.0 and 2.18.0. The 2.17.0, 2.18.0 and 2.27.0 selection replies contribute only byte 1 as status. The app passes no cursor or file identifier to the next call. The 2.27.0 loop at `yt0.t.t` (`0x479d44`) selects and then uses the get-and-erase path at `yt0.t.m` (`0x479bf8`). Despite the method name, [two selections without erasure](#physical-he1-transfer-on-windows) returned the same bytes on one HE1.

The [firmware review](firmware.md) found no identifiable brush image across the 407 verified base and split APK entries. The 2.27.0 OTA client `uy0.g.b` requests update metadata by model and hardware revision, normally adding serial and installed firmware version. The response format includes a separate download link and checksums. The downloader uses `cache/kolibree_cached_files/`. The firmware-side selection handler remains unknown. [Android archive manifest](android-archive-inventory.md)

| Release | File-command writer | Two-byte selection encoder (`classes3.dex` code-item offset) |
| --- | --- | --- |
| 1.16.0 | `zd0.x.z0` | `be0.v0.b` (`0x18128c`) |
| 1.16.1 | `zd0.x.z0` | `be0.v0.b` (`0x1813f4`) |
| 2.11.0 | `xk0.x.z0` | `zk0.v0.d` (`0x492d9c`) |
| 2.13.0 | `hl0.x.z0` | `jl0.v0.d` (`0x3413a4`) |
| 2.17.0 | `sl0.x.u0` | `ul0.z.d` (`0x4391cc`) |
| 2.18.0 | `jp0.x.u0` | `lp0.z.d` (`0x3c0dc8`) |
| 2.27.0 | `wt0.x.u0` | `yt0.z.d` (`0x47ad3c`) |

After the one-record trial, use a spare handle with exactly two disposable brushings made at different times. Keep Colgate Connect closed. The tool checks that count before selecting and stops if it differs. Each pass opens one file session, selects and streams twice with no intervening count, then checks the count again. A fresh connection repeats the whole sequence. A third connection checks the final count. The commands used are open, count, select, stream and close. Verified frames are saved as `first-1.brush`, `first-2.brush`, `repeat-1.brush` and `repeat-2.brush` as they arrive.

```sh
python -m hum_local.history_probe BRUSH_ID --check-next --out-dir private/two-brushing-trial
```

`two_records_repeatable` requires exactly two files at all five count checks, two distinct nonzero timestamps, and matching ordered SHA-256 digests across both passes. `one_file_observed` means the four transfers returned identical bytes. That result establishes what this select-and-stream sequence did and leaves other firmware behavior open. Distinct frames with the same or zero timestamps give `indistinguishable_timestamps`. A changed count or an inconsistent replay is reported separately. Simulation exercises the positive result and ambiguous or interrupted cases. The command still needs a physical two-record run.

### Keep a durable archive

```sh
python -m hum_local.history_archive capture BRUSH_ID private/brush.sqlite3
python -m hum_local.history_archive inspect private/brush.sqlite3 --export-to private/archived-files
```

The normal capture saves the selected file with its full transport CRC in a private SQLite file bound to the case-folded local Bluetooth identifier. Check physical identity separately. The database commits the complete bytes before closing the file session. Each read gets a numbered receipt with a SHA-256 and the count observed before selection. Repeated reads can have matching hashes. The downstream family timeline may collapse byte-identical files.

Batch export verifies each receipt's SHA-256. It writes decoded records as `.brush` and writes original bytes that the decoder rejects as `.bin`, with `decode_error` in the inspection report. If you only need one receipt, choose a new destination file.

```sh
python -m hum_local.history_archive export private/brush.sqlite3 2 private/receipt-2.bin
```

Open the SQLite archive in the desktop history viewer or use `hum_local.timeline --archive` to see both decoded brushings and well-framed records with an unknown family, version, or sample period. An unsupported record has no inferred brushing date, duration, or coverage. Digest mismatches, transport CRC errors, and invalid known structures are reported as errors. Older `.brush` exports with an unsupported layout also appear in the timeline. Keep `.bin` files as raw recovery copies for future analysis.

### Save successive selections without sending erase

The same archive can save successive Classic selections in one file session. The selection command has no record index. Start with disposable recordings to establish what the handle returns. Use `--limit` if you want to attempt fewer reads than the initial count reports.

```sh
python -m hum_local.history_archive capture-queue BRUSH_ID private/brush.sqlite3 --limit 3
python -m hum_local.timeline --archive private/brush.sqlite3
```

The command checks the queue once before selection, commits each CRC-verified file before the next selection, and checks the count again at the end of the session and on a fresh connection. It sends no erase request. A repeated file is saved as a second receipt and ends the selection loop. An unexpected file layout, a CRC error or a connection error ends the attempt, with earlier committed receipts still available. A captured file that passes the CRC but fails the Classic decoder is saved for inspection.

`distinct_files_match_count` means the number of distinct, successfully decoded files matched the initial count and all three count readings agreed. `repeated_file`, `count_changed`, `read_limit` and `interrupted` describe partial or inconclusive results. The simulated peripheral can advance. The physical run below stopped on a repeat. An [existing Bluetooth trace](att-trace.md#recover-complete-brushings-from-an-existing-capture) can also preserve files even if the stock app requested erasure.

### Physical HE1 transfer on Windows

**December 25, 2026, Pacific time.** The fourth [inspected HE1](bluetooth.md#four-he1-handles-on-windows) reported four pending Classic files. On Windows 11 ARM64, CPython 3.12.10 and Bleak 3.1.0, we used [`capture_queue` at 100f316](https://github.com/qayshp/hum-local/blob/100f3169986476918f3486f41f136bbf52adb6a3/hum_local/history_archive.py) with a temporary connection wrapper. It restricted commands and checked the selected identifier, model 6, normal firmware 2.0.18, hardware 3.2, serial and expected profile on each connection. Those extra checks were specific to the experiment. Neither run sent `04` or any setup or clock setting.

| Run | Selections in one open session | Counts before, after, on reconnect | Result |
| --- | --- | --- | --- |
| Initial | Two consecutive `02 01` → `03` pairs without an intervening count | 4, 4, 4 | `repeated_file` after two committed receipts |
| Fresh connection, limit 1 | One more select and stream | 4, 4, 4 | `read_limit` with a third receipt |

The client opened with `00 00`, counted with `01 01`, received data on 06/02, committed each CRC-verified frame before continuing, recounted and closed with `00 01`. Each reconnect check used a fresh count session. Duplicate detection starts over per invocation. Comparing all receipts across both runs showed **three byte-identical frames and one unique recording**. The private SQLite snapshot and exported original matched the archive.

The [decoder](stored-files.md) returned Classic v2, success status, 500 ms samples and one uninterrupted active bout. The encoded time fell after the US retirement deadline and the latest recovered iPhone row for that serial. There was no independent clock or live timing reference. No surface score was computed. With an [explicit archive and handle mapping](brush-setup.md#keep-two-users-history-separate), the local Windows ARM64 viewer built from `9d59353` and the timeline CSV showed one assigned recording.

**Stop here on the original handle.** The same file remained readable across reconnects. The order, contents and integrity of the other three remain unknown. A stable count cannot prove their preservation. Leave all four pending and defer further family downloads. We found no verified skip or index command, and have no proof that erase is necessary or selective.

The [next experiment, #11](https://github.com/qayshp/hum-local/issues/11), starts with an authorized empty spare. An already configured spare is suitable. If the only spare is untouched, reserve it for the [first-use control](https://github.com/qayshp/hum-local/issues/5) first. Try the [one-file probe](#checking-whether-a-read-keeps-the-record), then add a second distinguishable disposable recording for [`--check-next`](#checking-whether-selection-can-reach-a-second-record). These probes omit erase. Stop if identity, counts or results are uncertain.

### Disposable erase trial

The **disposable erase trial** is a separate explicit operation. It is intended for a handle that had an empty queue and where you deliberately created one test brushing. Run the ordinary capture first and use its reported SHA-256 with the same archive. This operation sends the app's erase request for the selected test brushing.

```sh
python -m hum_local.history_archive capture BRUSH_ID private/brush.sqlite3 --erase-test SAVED_SHA256
```

The trial requires a pending count of exactly one and an exact match to the previously saved bytes on the same archive. It rereads and commits the frame, checks the copy, and commits the erase intent before sending `04` once. An acknowledged request is followed by a count on a fresh connection. The receipt records an unresolved state if the acknowledgment or subsequent count is missing, or if the queue still reports pending records. The archive retains the bytes and prevents another erase through that archive while a receipt is unresolved. Ordinary reads remain available.

The host workflow passed simulated trials for normal completion, a lost erase reply, an unchanged queue, an unexpected record and a simulated local write failure. Firmware behavior after `04` has yet to be checked on a physical handle. Obtain separate permission for any erase trial. Use a separate one-file setup with a prior one-pending receipt in that archive. Probe exports alone cannot satisfy this guard. Never clear a queue to reach the precondition or switch archives to retry an unresolved request.

Even a verified drop from one to zero would leave selective removal unproven. There is **no multi-file erase trial**. Any future two-file experiment needs [separate safeguards and approval](https://github.com/qayshp/hum-local/issues/11), a verified durable copy before removal and proof after reconnect that the expected other disposable recording survived. Keep the existing one-file guard.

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

## Cross-release comparison

The signed base APKs for 1.16.0, 1.16.1, 2.17.0 and 2.18.0 contain the same brush clock, sensor calibration, raw motion and classic file command layouts as 2.27.0. The table identifies methods in `classes3.dex`. The hexadecimal numbers are code-item offsets for the clock setter, raw motion parser and file-count request, respectively.

| Release (Android version code) | Clock setter and calendar encoder | Calibration and raw motion | File session open and count | Code-item offsets |
|---|---|---|---|---|
| 1.16.0 (5738) | `wd0.j2.a0`, `td0.c.e` | `wd0.j2.F2/G2/I2/S/v1`, `de0.b.a` | `be0.p.a`, `be0.v0.a` | `45a9f0 / 25ef30 / 1815a8` |
| 1.16.1 (5744) | Same methods as 1.16.0 | Same methods as 1.16.0 | Same methods as 1.16.0 | `45ac88 / 25f098 / 181710` |
| 2.17.0 (6825) | `pl0.n2.f0`, `ml0.c.e` | `pl0.n2.S2/T2/V2/V/E1`, `wl0.b.a` | `ul0.o.a`, `ul0.z.e` | `3e96d0 / 44f76c / 4393cc` |
| 2.18.0 (6829) | `gp0.n2.g0`, `dp0.c.e` | `gp0.n2.S2/T2/V2/W/E1`, `np0.b.a` | `lp0.o.a`, `lp0.z.e` | `345fe0 / 3e24fc / 3c0fc8` |
| 2.27.0 (7002) | `tt0.n2.g0`, `qt0.c.e` | `tt0.n2.S2/T2/V2/W/E1`, `au0.b.a` | `yt0.o.a`, `yt0.z.e` | `3fa0a0 / 1848b4 / 47af3c` |

- **Clock.** Each builder allocates seven bytes, writes `33`, and serializes six calendar fields starting with year minus 2000. The date writers convert to offset zero. The offset constants for 1.16.0, 2.17.0 and 2.18.0 are initialized in `classes4.dex` by `du0.q`, `z31.s` and `l71.s`. [Clock encoding](clock-calibration.md#set-the-clock-on-one-brush)
- **Calibration.** The matrix loaders request `42 00` through `42 02`, skip two reply bytes, then read three little-endian floats per column. The offset getter embeds the literal two-byte array `42 03`. The sensitivity getter sends `43` and skips one byte before reading three floats. The 1.16.0, 2.17.0 and 2.18.0 vector methods (`qe0.c.b`, `jm0.c.b`, `aq0.c.b`) also update X, Y and Z in place in the same order as 2.27.0. [Calibration math](clock-calibration.md#read-a-handles-motion-calibration)
- **Live stream.** The raw-only control path sets byte 0 to the enable flag, clears byte 1, fixes byte 2 at `32` hex and copies the hand flag into byte 3. Each notification parser reads one unsigned little-endian tick divided by 50, followed by nine signed little-endian 16-bit sensor values. [Sensor layout](#live-motion)
- **Queued history.** All the compared file clients open with `00 00`, count with `01 01`, select by type with `02 01`, stream with `03`, optionally issue `04` and close with `00 01`. The file count follows the status byte as a signed 16-bit little-endian value. In 1.16.0, `be0.v0.G` conditionally calls the `04` builder `v`. In 2.17.0 and 2.18.0, `ul0.z.t` and `lp0.z.t` conditionally call `n`. One file-type difference lies outside the classic path. The 1.16.x enum `be0.c1` lists BRUSHING, PLAQLESS and GLINT. By 2.17.0, `ul0.i0` adds PULSE_ADOPT as type 04. BRUSHING remains type 01. [File request and response fields](#file-transfer-for-he1-and-hb1)

These comparisons establish what the Android clients send and parse. A given handle's firmware determines which commands it accepts and how its queue changes after each operation.
