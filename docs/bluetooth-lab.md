# Test a brushing through a virtual Bluetooth controller

The lab runs the same Python trial used for a spare brush. Bleak connects through Linux BlueZ and the kernel's `/dev/vhci` interface. Bumble supplies the other end of that connection and advertises a synthetic Hum peripheral named `HMS4F2`. Discovery, GATT subscriptions, command writes, indications, disconnects, and reconnects go through the Bluetooth stack. [Bumble's BlueZ integration](https://google.github.io/bumble/platforms/linux.html#using-vhci)

The peripheral starts with an empty queue and sends 32 seconds of motor-on, a one-second pause, and three more seconds of motor-on. At the end it queues a 604-byte Classic v2 fixture with 72 half-second samples. The client checks the lab marker on every connection. It uses the regular cue timer and file reader, checks the two recorded cues and the pause, and saves two independent CRC-verified downloads. Both files must equal the reference bytes, and the queue count must remain one through the rereads. [Physical trial](hardware-trial.md) · [Reference fixture](../tools/bluetooth-lab/classic-s4f2.hex)

## Run on an isolated Linux host

Use a disposable Linux VM or WSL distribution with writable `/dev/vhci`, permission to manage its virtual controller, and no existing Bluetooth adapters or daemon. The host also needs `dbus-daemon`, `busctl`, and the BlueZ `bluetoothd` executable. The script starts BlueZ on a private D-Bus socket, uses temporary state and configuration directories, and stops its own processes on exit.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'bleak==3.1.0' 'bumble==0.0.236'
HUM_LAB_PYTHON="$PWD/.venv/bin/python" sh tools/bluetooth-lab/run-bluez.sh private/bluetooth-lab
```

Use a new output directory. If BlueZ is installed somewhere other than `/usr/libexec/bluetooth/bluetoothd`, set `BLUEZ_DAEMON` to that executable. The command writes `report.json`, `motor.jsonl`, both original frame copies, and `lab-check.json`. It prints the location of the temporary BlueZ logs. The virtual brush starts automatically after the trial announces that it is ready.

To test the paired capture, add `--motion-hand right` or `--motion-hand left`. The virtual brush starts its synthetic motion stream only after it receives the selected hand in the enable command. The paired trial queries the sensor scale factors, subscribes to motor and motion notifications, and saves the original motion bytes in `motion.jsonl`. Its check also covers samples around the motor pause and the 16-bit tick wrapping. The fixture requires a matching stream disable before the history reader can retrieve the saved file. `fixture-check.json` records the sensor commands the virtual brush received. [Paired capture](hardware-trial.md#capture-live-motion-during-the-same-trial)

## Verified on December 3, 2026

On WSL Ubuntu 24.04 ARM64 with Linux 6.6 and BlueZ 5.72, the published script opened five marker-verified connections. The timer reported 35.017 seconds of motor-on and a 1.008-second pause. It prompted Upper right at the start and Upper left at 30.120 seconds. The queue went from zero to one and reported one before, between, and after two complete reads. Both 604-byte downloads matched the synthetic SHA-256 `41e2cbe0d3c8274eb7e5f98cc633bc6c74132f7559e93a886168e38ef7db47a4`. A separate run's command log recorded two downloads and zero erase requests. The virtual adapter and temporary Bluetooth processes were gone after each run.

The stored [pause comparison](stored-calibration.md#compare-internal-pauses-before-choosing-label-offsets) reported matching pause and resume edges for the published script's run. The compatible offset fell between 1.739 and 2.281 seconds from the beginning of the live log, given a 50 ms host-delay allowance and 250 ms of uncertainty on either side of each stored sample boundary. These allowances are test inputs.

### Paired motor and motion checks

The same WSL setup passed a fresh paired run for each hand. Each observer log held 1,901 validated packets, with 1,600 during the first motor-on interval, 50 during the pause, and 150 during the second motor-on interval. The other packets arrived around the active brushing. Both captures included the exact tick rollover from 65,535 to zero and had no gaps within the captured ticks. The right-hand fixture emitted one additional packet during teardown after the observer stopped logging.

| Hand | Motor on | Pause | Observed sensor-control writes | Stop write |
| --- | ---: | ---: | --- | --- |
| Right | 35.002 s | 1.001 s | `01 00 32 01`, `00 00 32 01` | Acknowledged |
| Left | 35.002 s | 1.001 s | `01 00 32 00`, `00 00 32 00` | Acknowledged |

Both runs recorded the same host clock origin for motion and motor events. The pause and resume edges were compatible with the stored fixture under a 200 ms host-delay allowance and 100 ms of uncertainty on either side of a stored sample boundary. Under those inputs, the compatible origin was about 1.708 to 2.107 seconds into the live log in both runs. Each run opened five marker-verified connections and retrieved both original 604-byte copies with the same SHA-256 as the motor-only fixture. The virtual queue stayed at one. [Timing-alignment inputs](stored-calibration.md#compare-internal-pauses-before-choosing-label-offsets)

A final motor-only run through the same launcher reported 35.011 seconds of motor-on and a 1.012-second pause. It retrieved the same two original files, held the queue count at one, and left the motion stream unused. Each run removed its isolated adapter and stopped its private Bluetooth processes.

Bumble 0.0.236's local relay used the most recent random scan address as the source of data even after BlueZ used a public address to connect. The lab bridge takes the sender address from that virtual connection so the synthetic peripheral can receive the data. The change is confined to the virtual controller.

The same fixture compiled on the MacBook. Core Bluetooth reported that Bluetooth permission had yet to be decided, so the app was stopped before it confirmed an advertisement. Physical radio timing, the firmware's effect on the queue after a read, live surface coverage, and iPhone Bluetooth are separate measurements still to be verified. [Bluetooth stack lab source](../tools/bluetooth-lab)
