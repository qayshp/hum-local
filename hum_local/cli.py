import argparse
import asyncio
from collections import Counter
from contextlib import AsyncExitStack, nullcontext
from dataclasses import asdict
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import stat
import sys
from time import monotonic

from bleak.exc import BleakError

from . import transport
from .clock import sync_clock
from .device_info import initialization_for, inventory_for, redacted_initialization
from .history import first_file, records_count
from .legacy_history import peek_legacy
from .live_orientation import LiveOrientation
from .motor import MotorCoach, decode_motor_status
from .protocol import CHARACTERISTICS, SERVICES, characteristic
from .sensors import decode_raw, read_calibration, read_scale_factors, stream_raw


def seconds(value: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise argparse.ArgumentTypeError("duration must be a positive, finite number")
    return result


def inventory(client) -> list[dict]:
    result = []
    for group in client.services:
        chars = [dict(uuid=c.uuid, label=CHARACTERISTICS.get(c.uuid, c.description),
                      properties=list(c.properties)) for c in group.characteristics]
        result.append(dict(uuid=group.uuid, label=SERVICES.get(group.uuid, group.description),
                           characteristics=chars))
    return result


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


async def observe(client, args, on_event=None, *, stop_event=None, on_motor=None):
    ids = [characteristic(4, 2), characteristic(1, 1), characteristic(1, 2),
           characteristic(1, 3)]
    channels = [c for uuid in ids if (c := client.services.get_characteristic(uuid))
                and {"notify", "indicate"}.intersection(c.properties)]
    if not channels:
        raise ValueError("This brush has no supported live notification channels.")
    if on_event is not None and all(c.uuid != characteristic(4, 2) for c in channels):
        raise ValueError("This handle has no motor-status notification channel for the coach.")
    capture = args.out.open("x", encoding="utf-8") if args.out else nullcontext(None)
    with capture as out:
        started = monotonic()
        counts = Counter()
        coach = MotorCoach()
        listening = True

        def emit(event, **fields):
            row = dict(event=event, utc=stamp(), elapsed_s=round(monotonic() - started, 3),
                       profile=args.profile, **fields)
            line = json.dumps(row, ensure_ascii=False)
            if out is not None:
                print(line, file=out, flush=True)
            if on_event is not None:
                if event != "packet":
                    on_event(row)
            elif event != "packet" or args.raw:
                print(line, flush=True)

        def receive(sender, data):
            if not listening:
                return
            counts[sender.uuid] += 1
            emit("packet", uuid=sender.uuid, hex=data.hex())
            if sender.uuid == characteristic(4, 2):
                status = decode_motor_status(data)
                if status is not None:
                    if on_motor is not None:
                        on_motor(status)
                    report(coach.update(status, monotonic()))

        def report(events):
            for event in events:
                emit("coach", **asdict(event))

        async def unsubscribe(channel):
            if client.is_connected:
                await client.stop_notify(channel)

        async with AsyncExitStack() as subscriptions:
            try:
                for channel in channels:
                    await client.start_notify(channel, receive)
                    subscriptions.push_async_callback(unsubscribe, channel)
                emit("begin", channels=[c.uuid for c in channels])
                deadline = monotonic() + args.seconds
                while (client.is_connected and monotonic() < deadline
                       and not (stop_event is not None and stop_event.is_set())):
                    report(coach.tick(monotonic()))
                    await asyncio.sleep(min(0.2, max(0, deadline - monotonic())))
            finally:
                listening = False
                report(coach.disconnect(monotonic()))
                emit("end", connected=client.is_connected, packets=dict(counts))


def parser():
    result = argparse.ArgumentParser(prog="hum-local")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="replay a synthetic brushing through the coach")
    scan = commands.add_parser("scan", help="show normally advertising Kolibree brushes")
    scan.add_argument("--seconds", type=seconds, default=12)
    for name, help_text in [
        ("info", "read a selected brush's name, battery, versions and pending count"),
        ("sync-clock", "set one selected brush's clock to the computer's current UTC time"),
        ("calibration", "read one selected brush's sensor scale factors, matrix and offsets"),
        ("inspect", "list a selected brush's services and characteristics"),
        ("count", "read the stored brushing count"),
        ("peek", "save the first classic brushing file from a file-service handle"),
        ("peek-legacy", "save the first record and its zone samples from a legacy handle"),
        ("observe", "record notifications while you use the physical button"),
        ("imu", "collect a bounded sample of live motion data from a hum handle"),
    ]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument("identifier", help="identifier from scan on this computer")
        if name == "info":
            command.add_argument("--serial", action="store_true", help="also query the device serial number")
            command.add_argument("--modes", action="store_true", help="also query current and available brushing modes")
            command.add_argument("--initialization", action="store_true",
                                 help="check one HE1's setup markers and pending count, hiding identifiers")
            command.add_argument("--private-report", type=Path, metavar="NEW.json",
                                 help="with --initialization, save identifiers and readings to a new private file")
        if name in {"peek", "peek-legacy"}:
            command.add_argument("--out", type=Path, required=True, help="new file for the brush data")
        if name == "observe":
            command.add_argument("--seconds", type=seconds, default=150)
            command.add_argument("--profile", required=True, help="local alias for this brush")
            command.add_argument("--out", type=Path, help="write JSON lines to a new file")
            command.add_argument("--raw", action="store_true", help="also print packet bytes")
        if name == "imu":
            command.add_argument("--seconds", type=seconds, default=15)
            command.add_argument("--hand", choices=["left", "right"], required=True)
            command.add_argument("--out", type=Path, required=True, help="new JSON lines file")
            command.add_argument("--profile", required=True, help="local alias for this brush")
            command.add_argument("--orientation", action="store_true",
                                 help="read scales and show estimated handle angles every 25 consecutive packets")
            corrections = command.add_mutually_exclusive_group()
            corrections.add_argument("--with-scales", action="store_true",
                                     help="also read sensor sensitivity and save scaled axes")
            corrections.add_argument("--with-calibration", action="store_true",
                                     help="read HE1/HB1 calibration and save corrected axes")
    return result


async def imu(client, args):
    if args.out.exists():
        raise FileExistsError(f"Choose a new capture path. {args.out} already exists.")
    calibration = await read_calibration(client) if args.with_calibration else None
    scales = calibration.scales if calibration else None
    orientation = getattr(args, "orientation", False)
    if args.with_scales or (orientation and scales is None):
        scales = await read_scale_factors(client)
    estimator = LiveOrientation(scales.accel, scales.gyro) if orientation else None
    with args.out.open("x", encoding="utf-8") as output:
        counts = Counter()
        if calibration is not None:
            print(json.dumps(dict(event="sensor_calibration", profile=args.profile, hand=args.hand,
                                  utc=stamp(), **asdict(calibration))), file=output, flush=True)
        if scales is not None:
            print(json.dumps(dict(event="sensor_scales", profile=args.profile, hand=args.hand,
                                  utc=stamp(), factors=asdict(scales))), file=output, flush=True)
        start = monotonic()

        def receive(_, data):
            row = dict(profile=args.profile, elapsed_s=round(monotonic() - start, 6),
                       utc=stamp(), hex=data.hex())
            try:
                sample = decode_raw(data)
                row.update(asdict(sample))
                if scales is not None:
                    row["scaled_axes"] = scales.scale(sample)
                if calibration is not None:
                    row["calibrated_axes"] = calibration.apply(sample)
                if estimator is not None and (window := estimator.add(sample)) is not None:
                    row["handle_orientation_degrees"] = asdict(window)
                    print(json.dumps({"handle_orientation_degrees": asdict(window)}), flush=True)
                counts["samples"] += 1
            except ValueError:
                if estimator is not None:
                    estimator.reset()
                counts["unknown_packets"] += 1
            print(json.dumps(row), file=output, flush=True)

        await stream_raw(client, args.seconds, args.hand == "right", receive)
        print(json.dumps(dict(samples=counts["samples"], unknown_packets=counts["unknown_packets"])))


async def _initialization(args):
    if not args.initialization or args.serial or args.modes:
        raise ValueError("Use --initialization [--private-report NEW.json] without --serial or --modes.")
    path = args.private_report
    if path is not None and path.exists():
        raise ValueError("Choose a new file for the private report.")
    try:
        report = await initialization_for(args.identifier)
    except Exception:
        # Even unexpected backend exceptions can include a Bluetooth address or name.
        raise ValueError("Could not inspect the selected brush. Check Bluetooth and scan again.") from None
    print(json.dumps(redacted_initialization(report), indent=2))
    if path is not None:
        # Exclusive creation also protects against the destination appearing during the scan.
        with open(path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
            if not stat.S_ISREG(os.fstat(out.fileno()).st_mode):
                raise ValueError("Choose a regular file for the private report.")
            json.dump(report, out, indent=2, ensure_ascii=False)
            out.write("\n")
    return 1 if report["errors"] else 0


async def run(args):
    if args.command == "demo":
        coach = MotorCoach()
        for now, packet in [(0, "210101"), (30, None), (35, "210100"),
                            (45, "210101"), (70, None), (100, None), (130, "210000")]:
            if packet:
                events = coach.update(decode_motor_status(bytes.fromhex(packet)), now)
            else:
                events = coach.tick(now)
            for event in events:
                print(json.dumps(dict(synthetic=True, at_second=now, **asdict(event))))
        return
    if args.command == "scan":
        print(json.dumps(await transport.discover(args.seconds), indent=2, ensure_ascii=False))
        return
    if args.command == "info":
        if args.initialization or args.private_report is not None:
            return await _initialization(args)
        print(json.dumps(await inventory_for(args.identifier, include_serial=args.serial,
                                              include_modes=args.modes), indent=2))
        return
    async with transport.connect(args.identifier) as client:
        if args.command == "sync-clock":
            print(json.dumps(await sync_clock(client)))
        elif args.command == "calibration":
            print(json.dumps(asdict(await read_calibration(client)), indent=2))
        elif args.command == "inspect":
            print(json.dumps(inventory(client), indent=2))
        elif args.command == "count":
            print(json.dumps(dict(pending_brushings=await records_count(client))))
        elif args.command == "peek":
            if args.out.exists():
                raise ValueError("Choose a new output path.")
            file_bytes = await first_file(client)
            with args.out.open("xb") as output:
                output.write(file_bytes)
            print(json.dumps(dict(saved_bytes=len(file_bytes), output=str(args.out))))
        elif args.command == "peek-legacy":
            if args.out.exists():
                raise ValueError("Choose a new output path.")
            record = (await peek_legacy(client)).to_dict()
            with args.out.open("x", encoding="utf-8") as output:
                json.dump(record, output, indent=2)
            print(json.dumps(dict(output=str(args.out), samples=record["sample_count"],
                                  active_seconds=record["motor_on_ms"] / 1000)))
        elif args.command == "imu":
            await imu(client, args)
        else:
            await observe(client, args)


def main():
    args = parser().parse_args()
    try:
        return asyncio.run(run(args)) or 0
    except (BleakError, OSError, TimeoutError, ValueError) as exc:
        if args.command == "info" and args.private_report is not None and isinstance(exc, OSError):
            print("hum-local: Could not create a new private report. Check the folder and filename.", file=sys.stderr)
        else:
            print(f"hum-local: {exc or type(exc).__name__}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
