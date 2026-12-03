"""Guarded test client for the single agreed synthetic HMS4F2 peripheral."""

import argparse
import asyncio
from bisect import bisect_right
from contextlib import asynccontextmanager
from datetime import datetime
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
import struct
import sys

from bleak import BleakScanner

from hum_local import transport
from hum_local.hardware_trial import run_trial
from hum_local.protocol import DEVICE_SERVICE
from hum_local.stored_file import decode_stored_file, summarize_activity

HERE = Path(__file__).resolve().parent
NAME = "HMS4F2"
MARKER_SERVICE = "c24721d0-f15d-4a35-bf80-65d0786894cc"
MARKER_CHAR = "c24721d1-f15d-4a35-bf80-65d0786894cc"
MARKER_VALUE = b"Hum Lab S4F2"
EXPECTED_SHA = "41e2cbe0d3c8274eb7e5f98cc633bc6c74132f7559e93a886168e38ef7db47a4"
EXPECTED_SCALES = {"accel": 0.5, "gyro": 0.25, "magnetometer": 2.0}
FIRST_TICK = 0xFF00


def require(test, problem):
    if not test:
        raise ValueError(problem)


def bluetooth_address(value):
    if not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", value):
        raise argparse.ArgumentTypeError("Supply the single address returned by identify.")
    return value.upper()


def unique_match(candidates, names, services, address):
    regular = [(row["identifier"].upper(), device) for row, device in candidates if row.get("name") == NAME]
    require(len(regular) == 1, "Expected exactly one normally advertising HMS4F2 in the project scan.")
    key, device = regular[0]
    require(names == {key} and key in services, "Fresh advertisements did not uniquely confirm the lab name and service.")
    require(device.address.upper() == key and (address is None or address == key),
            "The advertised address differs from the selected lab address.")
    return device


def virtual_controller(adapter, *, sysfs=Path("/sys/class/bluetooth"),
                       virtual_root=Path("/sys/devices/virtual"), vhci=Path("/dev/vhci")):
    require(re.fullmatch(r"hci[0-9]+", adapter) and vhci.exists(), "Specify an existing virtual HCI controller.")
    controllers = [entry for entry in sysfs.iterdir() if re.fullmatch(r"hci[0-9]+", entry.name)]
    require(len(controllers) == 1 and controllers[0].name == adapter and
            controllers[0].resolve(strict=True).is_relative_to(virtual_root),
            "The Linux host must expose exactly one controller, and it must be virtual.")


async def find_lab(address, seconds, adapter=None):
    if adapter:
        virtual_controller(adapter)
    candidates = await transport.discover_devices(seconds)
    # Production discovery can fall back to a platform name. Independently require the
    # local name in a new advertising report and the main UUID at that same address.
    names, services = set(), set()

    def receive(device, adv):
        if adv.local_name == NAME:
            names.add(device.address.upper())
        if DEVICE_SERVICE in adv.service_uuids:
            services.add(device.address.upper())

    options = {}
    if adapter:
        virtual_controller(adapter)
        options["bluez"] = {"adapter": adapter}
    async with BleakScanner(receive, service_uuids=transport.scan_services(), **options):
        await asyncio.sleep(seconds)
    device = unique_match(candidates, names, services, address)
    if adapter:
        virtual_controller(adapter)
        want = f"/org/bluez/{adapter}/dev_{device.address.upper().replace(':', '_')}"
        require(device.details["path"] == want, "Lab device is not on the expected virtual adapter.")
    return device


async def verify_marker(client):
    marker = client.services.get_characteristic(MARKER_CHAR)
    require(marker is not None and marker.service_uuid == MARKER_SERVICE and "read" in marker.properties,
            "Lab marker service/characteristic is missing.")
    async with asyncio.timeout(5):
        value = await client.read_gatt_char(marker, use_cached=False)
    require(bytes(value) == MARKER_VALUE, "The freshly read lab marker did not match.")


def reference_frame():
    frame = bytes.fromhex((HERE / "classic-s4f2.hex").read_text(encoding="ascii"))
    require(len(frame) == 604 and sha256(frame).hexdigest() == EXPECTED_SHA, "Incorrect local reference fixture.")
    record = decode_stored_file(frame)
    intervals = summarize_activity(record).intervals
    require([(item.active, item.duration_ms) for item in intervals] == [(True, 32000), (False, 1000), (True, 3000)],
            "The reference fixture has unexpected motor intervals.")
    return frame


def elapsed_on_clock(row, origin):
    elapsed = row["elapsed_s"]
    timestamp = datetime.fromisoformat(row["utc"])
    require(isfinite(elapsed) and elapsed >= 0 and timestamp.utcoffset() is not None
            and abs((timestamp - origin).total_seconds() - elapsed) <= 0.000001,
            "A capture timestamp did not match the shared host clock origin.")
    return elapsed


def verify_sample(row):
    tick = row.get("tick")
    require(type(tick) is int and 0 <= tick < 65536, "Missing or invalid raw IMU tick.")
    value = tick % 201 - 100
    accel = [value, 1000 + value, -2000 - value]
    gyro = [-value - 1, 3000 + value, -4000 + value]
    mag = [5000 - value, -6000 - value, -32768 if tick % 2 == 0 else 32767]
    require((row.get("accel"), row.get("gyro"), row.get("magnetometer")) == (accel, gyro, mag),
            "Decoded sensor axes differed from the deterministic IMU fixture.")
    expected = struct.pack("<H9h", tick, *accel, *gyro, *mag)
    require(row.get("hex") == expected.hex(), "Saved raw notification bytes differed from the fixture.")
    return tick


def validate_motion(report, directory, hand, motor_rows, edges):
    motion = report["motion"]
    require(motion["hand"] == hand and motion["unknown_packets"] == 0, "Unexpected hand or unknown motion packets.")
    require(motion.get("stream_disable") == "write_acknowledged" and not motion["cleanup_errors"],
            "The motion stream did not finish with a successful acknowledged disable.")
    origin = datetime.fromisoformat(motion["clock_origin_utc"])
    require(origin.utcoffset() is not None, "Missing time zone in paired clock origin.")
    motor_times = [elapsed_on_clock(row, origin) for row in motor_rows]
    require(motor_times == sorted(motor_times), "Motor timeline went backwards.")
    edge_times = [edge["elapsed_s"] for edge in edges]
    disable = [row for row in motor_rows if row["event"] == "capture_status" and row["state"] == "stream_disable"]
    require(len(disable) == 1 and disable[0]["channel"] == "imu" and disable[0]["detail"] == "write_acknowledged"
            and disable[0]["elapsed_s"] >= edge_times[-1], "Missing terminal disable in the motor capture.")

    counts = [0] * 5  # Before start, first active segment, pause, second active segment, after end.
    previous_tick = None
    previous_elapsed = 0.0
    missing = wraps = 0
    with (directory / "motion.jsonl").open(encoding="utf-8") as stream:
        header = json.loads(stream.readline())
        require(header.get("event") == "sensor_scales" and header.get("hand") == hand
                and header.get("factors") == EXPECTED_SCALES, "Unexpected scale header or hand in the motion capture.")
        for line in stream:
            row = json.loads(line)
            tick = verify_sample(row)
            elapsed = elapsed_on_clock(row, origin)
            require(elapsed >= previous_elapsed, "Motion timeline went backwards.")
            previous_elapsed = elapsed
            counts[bisect_right(edge_times, elapsed)] += 1
            if previous_tick is None:
                require(tick == FIRST_TICK, "Unexpected first fixture tick.")
            else:
                advance = (tick - previous_tick) % 65536
                require(0 < advance <= 2000, "Duplicate or out-of-order fixture tick.")
                missing += advance - 1
                if tick < previous_tick:
                    require(previous_tick == 65535 and tick == 0, "Expected adjacent samples across the tick wrap.")
                    wraps += 1
            previous_tick = tick
    motor_on = counts[1] + counts[3]
    require(wraps == 1 and min(counts[1:4]) > 0 and motor_on >= 1200,
            "Too few samples across both motor-on segments and pause, or missing the fixture tick wrap.")
    require(sum(counts) == motion["valid_samples"] and motor_on == motion["motor_on_samples"],
            "The saved packets and paired trial sample counts differ.")
    return dict(hand=hand, scale_factors=EXPECTED_SCALES, valid_samples=sum(counts), motor_on_samples=motor_on,
                first_active_samples=counts[1], pause_samples=counts[2], second_active_samples=counts[3],
                first_tick=FIRST_TICK, last_tick=previous_tick, tick_wraps=wraps, missing_ticks=missing,
                clock_origin_utc=motion["clock_origin_utc"], stream_disable=motion["stream_disable"])


def validate_trial(report, directory, expected_frame, motion_hand=None):
    require(report["state"] == "observed_and_repeatable", "Trial incomplete: " + str(report.get("error", report["stage"])))
    motor, history = report["motor"], report["history"]
    require(report["initial_count"] == 0 and report["post_session_counts"][-1] == 1, "Unexpected queue transition.")
    require(history["counts"] == dict(initial=1, after_first=1, after_second=1), "Pending count changed on repeat read.")
    require(motor["pause_events"] == 1, "Expected exactly one observed pause.")
    require([cue["area"] for cue in motor["timed_prompts"]] == ["Upper right", "Upper left"], "Unexpected timed prompts.")
    require(abs(motor["observed_motor_s"] - 35) <= 0.75, "Observed active time exceeded the 0.75s fixture tolerance.")
    rows = [json.loads(line) for line in (directory / "motor.jsonl").read_text(encoding="utf-8").splitlines()]
    edges = [row for row in rows if row["event"] == "coach" and row["kind"] != "prompt"]
    require([row["kind"] for row in edges] == ["started", "paused", "resumed", "ended"], "Unexpected live motor sequence.")
    pause = edges[2]["elapsed_s"] - edges[1]["elapsed_s"]
    require(abs(pause - 1) <= 0.5, "Observed one-second pause exceeded the 0.5s tolerance.")
    require(len(history["copies"]) == 2 and all(Path(item["path"]).read_bytes() == expected_frame
                                                for item in history["copies"]), "Stored bytes differ from the fixture.")
    require(report["stored"]["samples"] == 72 and report["stored"]["stored_active_s"] == 35,
            "Decoded Classic timing or sample count differs from the fixture.")
    result = dict(result="passed", motor_s=motor["observed_motor_s"], pause_s=round(pause, 3), prompts=motor["timed_prompts"],
                  queue_initial=0, queue_after=history["counts"], stored_active_s=35, bytes_each=604,
                  copies=2, sha256=EXPECTED_SHA)
    if motion_hand is not None:
        result["motion"] = validate_motion(report, directory, motion_hand, rows, edges)
    return result


async def run(address, seconds, directory, adapter=None, motion_hand=None):
    frame = reference_frame()
    verified_links = 0

    @asynccontextmanager
    async def verified_connect(requested):
        nonlocal verified_links
        require(requested == address, "A different connection identifier was requested.")
        device = await find_lab(address, seconds, adapter)
        async with transport.connect_device(device) as client:
            await verify_marker(client)
            verified_links += 1
            print(f"Verified synthetic marker on connection {verified_links}.", file=sys.stderr, flush=True)
            yield client

    report = await run_trial(address, directory, observe_seconds=55, queue_wait=55, motion_hand=motion_hand,
                             connect=verified_connect, emit=lambda line: print(line, file=sys.stderr, flush=True))
    result = validate_trial(report, directory, frame, motion_hand=motion_hand)
    result["verified_links"] = verified_links
    with (directory / "lab-check.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("identify", "run"):
        action = actions.add_parser(name)
        action.add_argument("--scan-seconds", type=int, choices=range(2, 16), default=4, metavar="2..15")
        action.add_argument("--virtual-adapter", metavar="hciN", help="required on an isolated Linux VHCI host")
        if name == "run":
            action.add_argument("address", type=bluetooth_address)
            action.add_argument("--out-dir", type=Path, required=True)
            action.add_argument("--motion-hand", choices=("left", "right"),
                                help="also check paired motor and 50 Hz raw IMU capture with this hand setting")
    args = parser.parse_args()
    if sys.platform == "linux":
        if not args.virtual_adapter:
            parser.error("Linux requires --virtual-adapter on a virtual-only host.")
    elif sys.platform != "win32" or args.virtual_adapter:
        parser.error("Use Windows or an isolated Linux VHCI host.")
    if args.action == "identify":
        device = asyncio.run(find_lab(None, args.scan_seconds, args.virtual_adapter))
        print(json.dumps(dict(lab_name=NAME, address=device.address, connected=False)))
    else:
        print(json.dumps(asyncio.run(run(args.address, args.scan_seconds, args.out_dir,
                                        args.virtual_adapter, args.motion_hand)), indent=2))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
    except (ValueError, OSError, TimeoutError) as error:
        raise SystemExit(str(error))
