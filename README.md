# hum-local

Local Bluetooth tools for the Colgate hum electric and battery handles. A laptop can listen for a handle, time brushing from motor notifications, give a child timed quadrant prompts, and capture motion samples. The history tools cover the two storage protocols found in Colgate Connect for Android. The software runs without a Colgate account.

**Export existing history before December 11, 2026.** Sync each brush in the iPhone app, verify the latest session, then use the menu beside your name → Settings → **Email me my data**. Open the emailed link within ten minutes. The separate camera-based hum kids app has its own export path. [Retirement and export details](docs/retirement.md) · [Colgate's US notice](https://shop.colgate.com/pages/colgate-connect-retirement)

## Try the local coach

Install Python 3.11 or newer and run these from the checkout. A Python virtual environment keeps the Bluetooth dependency local to the project.

```sh
python -m pip install .
python -m hum_local demo
python -m hum_local scan --seconds 15
```

For the children's desktop coach, run `python -m hum_local.coach --demo`. The window replays the two-minute routine in 15 seconds. With a known handle in range, run `python -m hum_local.coach --identifier BRUSH_ID --profile blue --out blue-session.jsonl`. The highlighted area is a timed suggestion. The display pauses when a motor-off notification arrives. This window uses Tk, included in the standard Windows Python installer.

The demo replays synthetic motor notifications through the same coach used with a brush. For a live check, close Colgate Connect, bring **one known handle** within range and wake it. Replace `BRUSH_ID` with its identifier from the scan. Windows and Linux typically return a Bluetooth address. macOS uses a local device UUID.

```sh
python -m hum_local inspect BRUSH_ID
python -m hum_local count BRUSH_ID
python -m hum_local observe BRUSH_ID --profile blue --out blue-session.jsonl --seconds 150
```

Start and stop the motor with the physical button during the observation. The terminal shows start, pause, quadrant prompt and end events as they become available. The JSON lines file records the original packets and local timestamps. Use a different alias and output file for each handle or trial. A lost connection marks the observation as interrupted. A timer that starts mid-brushing captures only the observed portion. The prompts reflect elapsed motor time. Measured mouth-zone guidance still requires validation against a handle and the original app.

To record raw accelerometer, gyroscope and magnetometer counts for that comparison, use a short IMU capture and select the hand used to brush. This command subscribes to notifications and enables the handle's normal sensor stream for the requested duration. It requests stream shutdown before disconnecting when the connection remains available.

```sh
python -m hum_local imu BRUSH_ID --hand right --profile blue --seconds 15 --out blue-imu.jsonl
```

## Read stored brushings

`count` uses the file service if present, otherwise it reads the older record-count characteristic. On hum electric and hum battery, the file-service count selects the classic brushing file type. Run an initial history trial with a disposable brushing **after saving the account export**. The first-file reader omits the app's separate command that can advance the queue. The behavior of a particular firmware still needs a before-and-after check.

```sh
python -m hum_local count BRUSH_ID
python -m hum_local peek BRUSH_ID --out first.brush
python -m hum_local.stored_file first.brush
python -m hum_local count BRUSH_ID
```

Retain the first file locally and repeat the peek under a new filename. Compare the count, file hashes, start time and duration with the app. This probes the first pending brushing. A full backlog import needs a verified way to move to the next record after a successful local save.

If `inspect` shows service 05 and **no** file-command characteristic on service 06, use `python -m hum_local peek-legacy BRUSH_ID --out first.legacy.json`. The legacy reader checks the record header and count again after reading, and saves each sample's motor flag, raw zone word and primary zone. That provides per-zone motor-on time when this format is present. Which history protocol the family's handles expose is still unverified.

## Keep a family timeline

Create one folder per handle alias in a private directory, for example `captures/blue` and `captures/green`. Save each handle's `.brush` and `.legacy.json` files there, along with `observe` logs whose `--profile` matches the folder name. To generate the family CSV, run

```sh
python -m hum_local.timeline captures > family-history.csv
```

The CSV keeps the start time, active seconds, alias, original filename and source of each observation. Repeated copies with identical bytes within the same alias count once. A live observation and a separately saved device file can describe the same brushing. They appear as separate source rows for comparison.

## Research and verification

- [Air interface, advertising and hardware test](docs/bluetooth.md)
- [Verified Android release inventory and reproduction commands](docs/android-releases.md)
- [Android GATT commands and model-specific driver evidence](docs/android-ble.md)
- [Motor state and the local coach](docs/motor.md)
- [Legacy record structure and primary zones](docs/legacy-history.md)
- [Stored file formats and native decoder evidence](docs/stored-files.md)
- [Recover a duration timeline from Apple Health](docs/apple-health.md)
- [iOS release inventory and acquisition](docs/ios.md)

The installed scanner observed a normally advertising hum electric (model code 6) on Windows ARM64. Android package signatures were verified for all 25 component APKs across three releases. The original ARM64 parser and the independent decoder agreed on timestamp, motion values and active timing in fixed synthetic records. The Tk coach completed its accelerated two-minute demo on Windows. A complete sync and live zone comparison against a positively identified family brush are pending.

Run `python -m unittest discover -s tests -v` in the checkout after installing the package. Keep family exports, radio identifiers, app binaries and real captures outside Git. The tests use invented data.
