# Test a brushing through a virtual Bluetooth controller

The lab runs the same Python trial used for a spare brush. Bleak connects through Linux BlueZ and the kernel's `/dev/vhci` interface. Bumble supplies the other end of that connection and advertises a synthetic Hum peripheral named `HMS4F2`. Discovery, GATT subscriptions, command writes, indications, disconnects, and reconnects go through the Bluetooth stack. [Bumble's BlueZ integration](https://google.github.io/bumble/platforms/linux.html#using-vhci)

The peripheral starts with an empty queue and sends 32 seconds of motor-on, a one-second pause, and three more seconds of motor-on. At the end it queues a 604-byte Classic v2 fixture with 72 half-second samples. The client checks the lab marker on every connection. It uses the regular cue timer and file reader, checks the two recorded cues and the pause, and saves two independent CRC-verified downloads. Both files must equal the reference bytes, and the queue count must remain one through the rereads. [Physical trial](hardware-trial.md) · [Reference fixture](../tools/bluetooth-lab/classic-s4f2.hex)

## Run on an isolated Linux host

Use a disposable Linux VM or WSL distribution with writable `/dev/vhci`, permission to manage its virtual controller, and no existing Bluetooth adapters or daemon. The host also needs `pgrep`, `dbus-daemon`, `busctl`, and the BlueZ `bluetoothd` executable. The [script](../tools/bluetooth-lab/run-bluez.sh) uses `pgrep` to check for an existing daemon and its private bus policy allows the Linux `root` user. The script starts BlueZ on a private D-Bus socket, uses temporary state and configuration directories, and stops its own processes on exit.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'bleak==3.1.0' 'bumble==0.0.236'
HUM_LAB_PYTHON="$PWD/.venv/bin/python" sh tools/bluetooth-lab/run-bluez.sh private/bluetooth-lab
```

Use a new output directory. If BlueZ is installed somewhere other than `/usr/libexec/bluetooth/bluetoothd`, set `BLUEZ_DAEMON` to that executable. The command writes `report.json`, `motor.jsonl`, both original frame copies, and `lab-check.json`. It prints the location of the temporary BlueZ logs. The virtual brush starts automatically after the trial announces that it is ready.

To test the paired capture, add `--motion-hand right` or `--motion-hand left`. The virtual brush starts its synthetic motion stream only after it receives the selected hand in the enable command. The paired trial queries the sensor scale factors, subscribes to motor and motion notifications, and saves the original motion bytes in `motion.jsonl`. Its check also covers samples around the motor pause and the 16-bit tick wrapping. The fixture requires a matching stream disable before the history reader can retrieve the saved file. `fixture-check.json` records the sensor commands the virtual brush received. [Paired capture](hardware-trial.md#capture-live-motion-during-the-same-trial)

## Verified on December 3, 2026

The WSL Ubuntu 24.04 ARM64 run used Linux 6.6 and BlueZ 5.72. The checkout was on the Windows drive. `BLUEZ_DAEMON` pointed to an extracted Linux `bluetoothd` and `PYTHONPATH` to temporary Linux dependencies. When sharing a checkout, choose a separate path for the Linux virtual environment above to avoid reusing a Windows `.venv`.

The published script opened five marker-verified connections. The timer reported 35.017 seconds of motor-on and a 1.008-second pause. It prompted Upper right at the start and Upper left at 30.120 seconds. The queue went from zero to one and reported one before, between, and after two complete reads. Both 604-byte downloads matched the synthetic SHA-256 `41e2cbe0d3c8274eb7e5f98cc633bc6c74132f7559e93a886168e38ef7db47a4`. A separate run's command log recorded two downloads and zero erase requests. The virtual adapter and temporary Bluetooth processes were gone after each run.

The stored [pause comparison](stored-calibration.md#compare-internal-pauses-before-choosing-label-offsets) reported matching pause and resume edges for the published script's run. The compatible offset fell between 1.739 and 2.281 seconds from the beginning of the live log, given a 50 ms host-delay allowance and 250 ms of uncertainty on either side of each stored sample boundary. These allowances are test inputs.

### Paired motor and motion checks

The same WSL setup passed a fresh paired run for each hand. Each observer log held 1,901 validated packets, with 1,600 during the first motor-on interval, 50 during the pause, and 150 during the second motor-on interval. The other packets arrived around the active brushing. Both captures included the exact tick rollover from 65,535 to zero and had no gaps within the captured ticks. The right-hand fixture emitted one additional packet during teardown after the observer stopped logging.

| Hand | Motor on | Pause | Observed sensor-control writes | Stop write |
| --- | ---: | ---: | --- | --- |
| Right | 35.002 s | 1.001 s | `01 00 32 01`, `00 00 32 01` | Acknowledged |
| Left | 35.002 s | 1.001 s | `01 00 32 00`, `00 00 32 00` | Acknowledged |

Both runs recorded the same host clock origin for motion and motor events. The pause and resume edges were compatible with the stored fixture under a 200 ms host-delay allowance and 100 ms of uncertainty on either side of a stored sample boundary. Under those inputs, the compatible origin was about 1.708 to 2.107 seconds into the live log in both runs. Each run opened five marker-verified connections and retrieved both original 604-byte copies with the same SHA-256 as the motor-only fixture. The virtual queue stayed at one. [Timing-alignment inputs](stored-calibration.md#compare-internal-pauses-before-choosing-label-offsets)

A final motor-only run through the same launcher reported 35.011 seconds of motor-on and a 1.012-second pause. It retrieved the same two original files, held the queue count at one, and left the motion stream unused. Each run removed its isolated adapter and stopped its private Bluetooth processes.

On December 4, a fresh left-hand run on Windows ARM64 with WSL repeated the full sequence. It recorded 35.001 seconds of motor-on time, a 1.001-second pause and 1,905 motion samples with one tick rollover and zero missing ticks. The virtual brush acknowledged stream shutdown. Two independent reads returned identical 604-byte files and the virtual brush still reported one queued recording after both reads.

Bumble 0.0.236's local relay used the most recent random scan address as the source of data even after BlueZ used a public address to connect. The lab bridge takes the sender address from that virtual connection so the synthetic peripheral can receive the data. The change is confined to the virtual controller.

In a separate MacBook test with the 604-byte fixture, Core Bluetooth reported that Bluetooth permission had yet to be decided. The app was stopped before it confirmed an advertisement. Physical radio timing, the firmware's effect on the queue after a read, live surface coverage and iPhone Bluetooth still need verification. [Bluetooth stack lab source](../tools/bluetooth-lab)

## Stock Android replay fixture

The separate `HumLabR1` fixture connects only to a loopback Android Netsim endpoint. It advertises a lab name, normal Device service, and manufacturer model code 6 for hum electric. It uses an invented Bluetooth address and serial. The file-sync channels have the notification properties observed on HE1 handles. The fixture accepts the traced bootloader version request, idle status request, clock sync, and selected profile and owner settings. It operates on one synthetic Classic file in memory. The test never uses a physical Bluetooth adapter. [Device commands](device-communication.md) · [Android BLE emulator transport](https://google.github.io/bumble/platforms/android.html)

The 320-byte file contains 37 half-second samples, 16 seconds of active time, and two internal pauses. The default synthetic start is December 2, 2026 at 17:43:26 UTC. Its SHA-256 is `03c6b9d51dd8cd90dfadfbe3229fe6cf61b50fd5d4af361a3f8bf2861c7f4b9b`. The independent decoder and archived 2.27.0 native parser agreed on the timestamp, active timing, and every motion feature. The archived scorer also generated checkups from this file using invented model inputs. [Fixture generator](../tools/bluetooth-lab/stock_classic_fixture.py) · [Native scorer replay](native-replay-coverage.md#run-the-complete-native-scorer-on-an-invented-recording)

### Verify the link and file transfer without Android

In a Python environment with Bumble installed, use the command below from the repository root. The default verifier starts its own PacketStreamer endpoint on Linux and exercises a virtual central. On this topology, Bumble 0.0.236 repeats the primary advertising data in its scan-response report. The verifier checks the separate manufacturer data as programmed over HCI. With `--port`, it uses two virtual chips on an already-running loopback Netsim and requires that the receiving central actually obtain the manufacturer data. [Bumble package](https://pypi.org/project/bumble/0.0.236/)

```sh
python -m pip install 'bumble[android]==0.0.236'
PYTHONPATH=. python tools/bluetooth-lab/verify_stock_netsim.py
PYTHONPATH=. python tools/bluetooth-lab/verify_stock_netsim.py --after-setup
```

The Windows test used `netsimd.exe` from Google's Windows x64 Android Emulator 37.3.10 archive (build 16970787). The daemon reported version `1.0.29+P143620227`. Both modes passed in the official simulator and in Bumble's Linux loopback. Each mode received the exact file twice in 16 notifications per download, reported one queued file on reconnection before erase, and reported zero after erase and another reconnection. The official simulator delivered the model scan response to the central. The Python environment used x64 Python 3.14, `grpcio==1.86.0` and `protobuf==7.36.2`, with the x64 programs running on a Windows ARM64 host. [Official Android Emulator archive](https://developer.android.com/studio/emulator_archive)

```powershell
.\netsimd.exe --grpc-port 8877 --no-web-ui --no-cli-ui --no-test-beacons
# In a second terminal at the hum-local checkout.
$env:PYTHONPATH = (Get-Location).Path
python tools/bluetooth-lab/verify_stock_netsim.py --port 8877 --after-setup
```

### Connect an isolated Android guest

This experiment requires a disposable emulator with an authorized test profile that can still reach brush setup. [A restored 2.17.0 guest](#connect-2170-pairing-on-the-mac) reached it after [retirement](retirement.md). Keep existing installations with valuable data out of this experiment. Stock Android 2.27.0 can clear its local data even offline. The two-client test above works independently of stock app access.

Enable the guest's virtual Bluetooth controller and find the port for the same Netsim process. Start the fixture with that port. Use `--after-setup` for first-time pairing. The fixture starts with an empty queue and inserts its recording after receiving the stock app's `13` and `11 00` setup writes from the same connection. This describes the simulated queue. The effect of those commands on a physical brush's stored files remains unverified. [Bumble emulator setup](https://google.github.io/bumble/platforms/android.html#connecting-to-netsim) · [Signed-app preflight](native-coverage.md#where-the-raw-file-path-still-depends-on-colgate)

```sh
PYTHONPATH=. python tools/bluetooth-lab/stock_virtual_brush.py --port 8877 --after-setup
```

For a test installation that already paired with the fixture, omit `--after-setup` to start with a pending file. The optional `--timestamp` takes Unix seconds for a synthetic date within the chosen test period. Stop the fixture after the trial to print the supported command counts, completed transfers, erase requests accepted, and any unsupported writes. Verify a newly displayed check-up or a saved brushing row for the fixture's date to establish that the stock app processed the transfer.

### Android guest Bluetooth on the MacBook

The Android 16 ARM64 guest in Emulator 36.1.9 shared its Netsim 0.3.64 radio with the synthetic brush. Android's Bluetooth Settings discovered `HumLabR1` and completed a persistent Bluetooth LE pairing with link encryption. This tested discovery, connection and pairing from a real Android guest. In a separate test against the same simulator, two synthetic clients transferred the original 320 bytes in 16 notifications per read. Both reads matched the fixture digest. The recorded queue count was one after the first read and zero after the simulated erase.

In this run, modern Bumble registered virtual controllers over the old simulator's PacketStreamer port but timed out when resetting them. The simulator also reported an **Hci socket server** on a loopback TCP port. Use that port with `--hci-tcp` in both commands below. The port is specific to the emulator instance. Run the two commands separately so only one copy of the virtual brush is active.

```sh
PYTHONPATH=. python tools/bluetooth-lab/verify_stock_netsim.py --hci-tcp --port 6497 --after-setup
PYTHONPATH=. python tools/bluetooth-lab/stock_virtual_brush.py --hci-tcp --port 6497 --after-setup
```

The signed 2.16.0 app in that network-disabled guest opened the account path before brush setup. The Bluetooth pairing and file transfer results establish separate prerequisites for replay. A checkup generated through the stock app remains unverified. [Fresh-install observations](android-retirement-test.md#observed-launches)

### Connect 2.17.0 pairing on the Mac

On December 13, 2026, we tested the Surface fixture with local changes based on `42489e2`, Bumble 0.0.236, Emulator 36.1.9, Android 16 ARM64 and unmodified Connect 2.17.0 (6825). A disposable offline copy of the December 11 signed-in checkpoint reached **Devices → Add new device**. The following observations explain two failures that looked alike on the screen.

1. The app read versions and requested bootloader information (`4D`), then stalled at an unsupported `42` calibration request. We reused the [coaching fixture](../tools/bluetooth-lab/coach_virtual_brush.py)'s identity matrix and zero offset. The app then requested all four selectors and the scale factors.
2. The app asked for a blue identification pulse and disconnected. Reporting an active motor also left it on **Wake your brush**. In `classes3.dex`, `sl0.z` checks for success byte `01` on commands `10`–`17` except `13`. The original fixture returned only the tag. With `15 01` for the pulse and `11 01` for the setup request, the idle fixture reached **Found** and **Connect device**. These replies are scoped to the exact requests in the [fixture](../tools/bluetooth-lab/stock_virtual_brush.py).
3. After confirming the virtual brush, **Devices** showed **HumLabR1** as **Connected**. Reconnection also worked. The separate two-client verifier passed on the same Mac loopback in default and deferred modes, with two 320-byte reads per run. No stock-app file stream or new checkup was demonstrated.

For a device-information test use `--empty-queue` instead of `--after-setup`. It keeps the count at zero through setup and reconnection. Substitute the current isolated simulator's HCI port for the example below.

```sh
PYTHONPATH=. python tools/bluetooth-lab/stock_virtual_brush.py --hci-tcp --port 6497 --empty-queue
```

Keep the guest offline. Even with an empty queue, connecting a signed-in copy to the internet can associate synthetic equipment with the real account. The [two authorized online observations](firmware.md#virtual-he1-in-the-stock-app) are separate from this local test. Never substitute a real brush identity.

The [offline GoPirate experiment](android-games.md#offline-gopirate-with-a-virtual-he1) combined the empty-queue fixture with a separate local harness for motor notifications and synthetic motion. In the multi-brush test, the peripheral that received the raw subscription differed from the one most recently paired. Check the subscription on each peripheral.

On the same Mac, 57 targeted Python tests passed across the offline baseline, stock recording, device information, protocol, motor, trial events and calibration. A separate simulated check verified a zero count after the setup commands on two connections in empty-queue mode and rejected combining the two queue options.

### Observe connection attempts offline

The [loopback observer](../tools/bluetooth-lab/connect_observer.py) counts requests to open an HTTPS tunnel. It reads at most 512 bytes of the first line, emits elapsed time and fixed counters, returns a local 502 and never forwards traffic. It does not terminate TLS or log arbitrary targets, headers or bodies. The [December 13 experiment](firmware.md#isolated-android-connection-observation) tested stock Connect 2.17.0 with a virtual brush. A tunnel attempt cannot identify an API operation.

1. Use Python 3.11+ and the Android SDK emulator and platform tools. The [observer tests](../tests/test_connect_observer.py) need only Python and local loopback. For the app run, use a disposable, authorized copy of a preserved guest with an empty device list. **Before boot**, block non-loopback outbound traffic for the emulator and its helpers on the host. A proxy alone cannot isolate a guest. The Mac run used a local sandbox profile and an unused documentation address for DNS. Keep the original AVD outside the test AVD directory. Leave the app and trust store unchanged.
2. From the repository root, run the checks and start the observer in its own terminal.

   ```sh
   python -B -S -m unittest tests/test_connect_observer.py
   python tools/bluetooth-lab/connect_observer.py --port 18865
   ```

3. In another terminal, identify the dedicated emulator with `adb devices` and verify its AVD name. The example assumes a POSIX shell and port 5584. Keep airplane mode on and mobile data off. Enable only simulated Wi-Fi and Bluetooth behind the host block. Verify Android reports no validated internet. The control should increment `control` once and show `502 Local test`.

   ```sh
   guest=emulator-5584
   adb -s "$guest" emu avd name
   adb -s "$guest" shell settings put global http_proxy 10.0.2.2:18865
   adb -s "$guest" shell svc bluetooth enable
   adb -s "$guest" shell svc wifi enable
   adb -s "$guest" shell dumpsys connectivity
   adb -s "$guest" shell "printf 'CONNECT control.invalid:443 HTTP/1.1\\r\\n\\r\\n' | nc -w 2 10.0.2.2 18865"
   ```

4. Record the current `api` count (zero if absent) at the empty Devices screen. Start the [empty-queue HE1](#connect-2170-pairing-on-the-mac) on the guest’s Netsim HCI port. Record changes during pairing, opening the device and viewing Device info. Stop before any update action. For an independent check, the emulator console supports `network capture start <file>` and `network capture stop` via `adb -s "$guest" emu`. A capture can include **all guest traffic**. Use a private directory outside Git and keep only aggregate observations in shared results.
5. Stop capture, turn off simulated Wi-Fi, disable Bluetooth and stop the fixture and observer. Restore the clean offline checkpoint or discard the guest. In this run deleting the legacy `http_proxy` setting alone left the global host and port set. After restoration verify the default network is absent and the three `settings get global` values for `http_proxy`, `global_http_proxy_host` and `global_http_proxy_port` are empty, null or zero. Shut down before removing host isolation. Never bring the paired test copy online.

## Android queue fixture

The separate queue fixture uses the same synthetic Hum Electric advertisement and file-service characteristics. It creates three invented Classic recordings with different timestamps. Run one behavior at a time on the loopback H4 port of a disposable Android emulator.

```sh
PYTHONPATH=. python tools/bluetooth-lab/queue_virtual_brush.py --port 6501 --hci-tcp --behavior advance
```

In Hum Local, choose the fixture and tap **Read queued brushings**. The **advance** mode serves each original in order. The **repeat** mode keeps returning the first original. The **count-change** mode reports two pending files after the first transfer instead of three. For a stop-button test, add `--stream-delay 8` to the advancing fixture. At shutdown the fixture prints the sequence of writes, counts, and digests. The fixture represents separate hypothetical queue behaviors. [Queue fixture source](../tools/bluetooth-lab/queue_virtual_brush.py) · [Android controls](android-standalone-coach.md#try-successive-queued-recordings)

The offline Android 16 ARM64 emulator produced the following results. Each connection opened and closed one file session and sent no erase or brush-setting commands.

| Fixture behavior | Files streamed | Distinct files verified | In-session counts |
| --- | ---: | ---: | --- |
| Advancing | 3 | 3 | 3, 3, 3, 3 |
| Repeated head | 2 | 1 | 3, 3, 3 |
| Count changes | 1 | 1 | 3, 2 |
| Stop during the first advancing transfer | 1 | 1 | 3, 3 |

The three originals from the advancing run each matched the fixture's SHA-256 and decoded with 16 seconds of recorded motor activity. A repeat, changed count, or user stop preserved the existing receipts. These fixtures exercise the app's handling of different outcomes. They do not establish whether a physical Hum's internal cursor advances when the app checks the count between selections.
