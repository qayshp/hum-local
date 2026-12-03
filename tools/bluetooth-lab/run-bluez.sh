#!/bin/sh
set -eu

if [ "$#" -lt 1 ]; then
  echo "Usage: sh tools/bluetooth-lab/run-bluez.sh NEW_OUTPUT_DIRECTORY [--motion-hand left|right]" >&2
  exit 2
fi
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
daemon="${BLUEZ_DAEMON:-/usr/libexec/bluetooth/bluetoothd}"
python="${HUM_LAB_PYTHON:-python3}"
test -x "$daemon" || { echo "Set BLUEZ_DAEMON to the path of bluetoothd." >&2; exit 3; }
test -w /dev/vhci || { echo "The isolated Linux host needs a writable /dev/vhci." >&2; exit 3; }
for adapter in /sys/class/bluetooth/hci*; do
  test ! -e "$adapter" || { echo "Use a Linux host without an existing Bluetooth adapter." >&2; exit 3; }
done
if pgrep -x bluetoothd >/dev/null; then
  echo "Use an isolated Linux host without an existing bluetoothd process." >&2
  exit 3
fi

scratch="$(mktemp -d /tmp/hum-bluez-XXXXXX)"
printf 'Bluetooth lab logs: %s\n' "$scratch"
mkdir "$scratch/state" "$scratch/config"
cat >"$scratch/bus.conf" <<CONFIG
<busconfig>
  <type>system</type>
  <listen>unix:path=$scratch/private-bus</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow user="root"/>
    <allow own="*"/>
    <allow send_destination="*"/>
    <allow receive_sender="*"/>
  </policy>
</busconfig>
CONFIG
bus_pid= daemon_pid=
cleanup() {
  for pid in $daemon_pid $bus_pid; do kill "$pid" 2>/dev/null || true; done
  for pid in $daemon_pid $bus_pid; do wait "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
dbus-daemon --nofork --config-file="$scratch/bus.conf" >"$scratch/dbus.log" 2>&1 &
bus_pid=$!
for tick in $(seq 1 30); do
  [ ! -S "$scratch/private-bus" ] || break
  sleep .1
done
test -S "$scratch/private-bus"

export DBUS_SYSTEM_BUS_ADDRESS="unix:path=$scratch/private-bus"
export STATE_DIRECTORY="$scratch/state" CONFIGURATION_DIRECTORY="$scratch/config"
"$daemon" --nodetach --noplugin='*' >"$scratch/bluez.log" 2>&1 &
daemon_pid=$!
for tick in $(seq 1 30); do
  if busctl --address="$DBUS_SYSTEM_BUS_ADDRESS" list --no-legend >"$scratch/names" 2>/dev/null &&
     grep -q '^org.bluez' "$scratch/names"; then
    break
  fi
  sleep .1
done
grep -q '^org.bluez' "$scratch/names"

PYTHONPATH="$repo${PYTHONPATH:+:$PYTHONPATH}" HUM_LAB_RUN="$scratch" "$python" -B "$here/bluez_bridge.py" "$@"
cleanup
trap - EXIT
for adapter in /sys/class/bluetooth/hci*; do
  test ! -e "$adapter" || { echo "A controller remained after the virtual lab." >&2; exit 5; }
done
