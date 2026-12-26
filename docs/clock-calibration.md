# Brush clock and motion calibration

## Set the clock on one brush

This is an optional **write** to the handle. First confirm the brush identity and your computer's time. The CLI checks for normal firmware but does not restrict this command to HE1. A clock write has no demonstrated role in transferring ownership or enabling first use. [Brush setup and previously used handles](brush-setup.md)

```powershell
python -m hum_local sync-clock BRUSH_ID
```

This command writes the computer's current UTC date and time to the selected handle. Consider it if the brush assigns incorrect dates to new sessions. Keep the original archive if an older brushing has an incorrect date. The app code establishes no operation that adjusts timestamps already stored in a brushing. An acknowledged write reports the UTC value sent. After a timeout the brush may already have accepted the write. The command makes one attempt.

The Android app sets the clock while establishing a normal connection. The preservation client requires an explicit `sync-clock` invocation. It reads device versions first to confirm normal firmware, subscribes to Device service 04 / characteristic 02, samples the host clock, writes the packet, and waits for a notification starting with `33` on the same characteristic. The Android client accepts a matching opcode and consumes no additional status fields. A later session with a known start time provides a separate check of the result.

The [recording retrieved on December 25](android-ble.md#physical-he1-transfer-on-windows) carried a post-retirement timestamp. Its actual start time was unknown and we sent no clock setting. For the [first-use experiment](https://github.com/qayshp/hum-local/issues/5), preserve an untouched handle's readings and compare a disconnected disposable brushing against host UTC **before** considering any authorized clock change. The [replacement already reporting a profile and files](bluetooth.md#four-he1-handles-on-windows) cannot supply that baseline.

The seven wire bytes are `33`, year minus 2000, month (1–12), day (1–31), hour (0–23), minute, and second. Each field occupies one byte. The app converts the instant to offset zero before extracting its calendar fields. For example, 2026-12-02 21:08:55 UTC encodes as `33 1a 0c 02 15 08 37`. The independently implemented encoder checks the representable UTC year range 2000–2255. The archives establish the encoding, but do not establish how firmware handles far-future dates. Stored-file timestamps have a separate unsigned Unix-seconds format. [Stored-file decoder](stored-files.md)

## Read a handle's motion calibration

The first command queries stored coefficients. The second changes stream state for a bounded motion capture. Use a private output directory that already exists.

```powershell
python -m hum_local calibration BRUSH_ID
python -m hum_local imu BRUSH_ID --profile example --hand right --seconds 10 --with-calibration --out private/capture.jsonl
```

The app reads sensitivity factors and magnetometer corrections supplied by each handle. The supported read path supplies the following values on Device 04 / 02. Keep the calibration associated with its source handle when comparing captures.

On December 2, 2026 all three HE1 handles running firmware 2.0.18 returned acceleration, gyro and magnetometer factors of approximately 0.488296, 61.037018 and 0.396741, respectively. All four indexed reads on each returned twelve zero value bytes after the two-byte reply header. This includes both previously configured handles and a handle the owner says has never been phone-paired. The readings establish an all-zero matrix and offsets on these devices. The reason the firmware supplies zeros is unknown. The local logger preserves the raw and scaled counts and reports a null calibrated magnetometer for an all-zero matrix. The Android supervised brush-zone input uses the accelerometer and gyro. A live motion comparison and a clock-versus-session trial on this firmware remain open. [Guided brushing inputs](live-zones.md)

| Query (hex) | Response data | Meaning |
|---|---|---|
| `42 00`, `42 01`, `42 02` | Three little-endian float32 values at offsets 2, 6, and 10 | Each selector supplies one matrix **column**, in X, Y, Z row order. |
| `42 03` | Three little-endian float32 values at offsets 2, 6, and 10 | Magnetometer offsets in scaled-axis order X, Y, Z. |
| `43` | Three little-endian float32 values at offsets 1, 5, and 9 | Multipliers for accelerometer, gyro, and magnetometer counts, respectively. |

The 2.27 HE1/HB1 drivers allocate a 12-float calibration buffer. Positions 0–8 contain the matrix by columns, and 9–11 hold the magnetometer offsets. The shared parser reads 20-byte raw notifications containing a tick and nine signed 16-bit axes. It multiplies each three-axis sensor by its sensitivity. Its accelerometer and gyro offset vectors start at zero. The additional offset-loading driver belongs to Connect M1, which allocates 18 floats and makes two extra queries. Neither Hum driver inherits that override. [BLE sensor protocol](bluetooth.md)

The magnetometer path subtracts the offset vector **after scaling**. The 2.27 bytecode then computes the three matrix rows in place. Given the corrected vector `(x, y, z)`, it evaluates the following in order.

```text
x = M[0,0]*x + M[0,1]*y + M[0,2]*z
y = M[1,0]*x + M[1,1]*y + M[1,2]*z
z = M[2,0]*x + M[2,1]*y + M[2,2]*z
```

The second row uses the updated X, and the third uses the updated X and Y. For a nondiagonal matrix this can differ from multiplying all rows by the original vector. The stock decoder suppresses raw events until it has a matrix. Reading the calibration tells us the coefficients the handle supplies today. The three APKs do not establish how the manufacturer obtained the coefficients, their physical accuracy on a particular brush, or a supported HE1/HB1 owner procedure for remeasuring them. Personal calibration for tooth-surface estimates instead uses observer-labeled brushing intervals. [Personal calibration trials](labeled-trials.md)

## Evidence in the signed Android archives

The following locators refer to `classes3.dex` in the three verified base APKs. Hexadecimal offsets identify disassembled DEX code items. [Artifact versions, signatures, and extraction](android-releases.md)

| Release | Clock setter and calendar writer | Device-supplied calibration | Raw motion decoder |
|---|---|---|---|
| 2.11.0 | `uk0.o2.g0` (0x420c5c), `rk0.c.e` (0x3ed9c0) | `uk0.o2.h2/S2/T2` assembles matrix and offsets. `g2/V2` loads the three scales. | `bl0.b.a` (0x1a2c70) |
| 2.13.0 | `el0.m2.g0` (0x2d30b8), `bl0.c.e` (0x1a689c) | Same methods on `el0.m2`. | `ll0.b.a` (0x362db4) |
| 2.27.0 | `tt0.n2.g0`, `qt0.c.e`, `gc1.l.h0`, `gc1.s.<clinit>` | `tt0.n2.h2/S2/T2/g2/V2`, `qt0.b.j/s`, `nu0.b.b`. | `au0.b.a`, `nu0.c.b/c/d` |

In 2.27, `pt0.e0.W/Y` establishes the connection-time call and bootloader check. `tt0.n2.Z` delegates the write to `wt0.x.c1`. Its `s1/r1/h1` sequence matches the first reply byte to the first request byte, with a 4.5-second wait. The two earlier setters traverse `uk0.o2.Z → xk0.x.h1` and `el0.m2.Z → hl0.x.h1`. The stock matrix reader skips the opcode and selector when decoding a row triplet. The independent reader additionally checks the selector on the reply. `st0.f` identifies the HE1/HB1 and Connect M1 driver branches, with the latter's extra calibration in `tt0.k.B3`.
