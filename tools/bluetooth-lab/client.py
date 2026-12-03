"""Guarded test client for the single agreed synthetic HMS4F2 peripheral."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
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


def validate_trial(report, directory, expected_frame):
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
    return dict(result="passed", motor_s=motor["observed_motor_s"], pause_s=round(pause, 3), prompts=motor["timed_prompts"],
                queue_initial=0, queue_after=history["counts"], stored_active_s=35, bytes_each=604,
                copies=2, sha256=EXPECTED_SHA)


async def run(address, seconds, directory, adapter=None):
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

    report = await run_trial(address, directory, observe_seconds=55, queue_wait=55,
                             connect=verified_connect, emit=lambda line: print(line, file=sys.stderr, flush=True))
    result = validate_trial(report, directory, frame)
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
                                        args.virtual_adapter)), indent=2))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
    except (ValueError, OSError, TimeoutError) as error:
        raise SystemExit(str(error))
