import argparse
import asyncio
from collections import Counter
from contextlib import nullcontext
from dataclasses import asdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from time import monotonic

from bleak.exc import BleakError

from . import transport
from .history import first_file, records_count
from .motor import MotorCoach, decode_motor_status
from .protocol import CHARACTERISTICS, SERVICES, characteristic
from .sensors import decode_raw, stream_raw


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


async def observe(client, args):
    ids = [characteristic(4, 2), characteristic(1, 1), characteristic(1, 2),
           characteristic(1, 3)]
    channels = [c for uuid in ids if (c := client.services.get_characteristic(uuid))
                and {"notify", "indicate"}.intersection(c.properties)]
    if not channels:
        raise ValueError("This brush has no supported live notification channels.")
    capture = args.out.open("x", encoding="utf-8") if args.out else nullcontext(None)
    with capture as out:
        started = monotonic()
        counts = Counter()
        coach = MotorCoach()

        def emit(event, **fields):
            row = dict(event=event, utc=stamp(), elapsed_s=round(monotonic() - started, 3),
                       profile=args.profile, **fields)
            line = json.dumps(row, ensure_ascii=False)
            if out is not None:
                print(line, file=out, flush=True)
            if event != "packet" or args.raw:
                print(line, flush=True)

        def receive(sender, data):
            counts[sender.uuid] += 1
            emit("packet", uuid=sender.uuid, hex=data.hex())
            if sender.uuid == characteristic(4, 2):
                status = decode_motor_status(data)
                if status is not None:
                    report(coach.update(status, monotonic()))

        def report(events):
            for event in events:
                emit("coach", **asdict(event))

        emit("begin", channels=[c.uuid for c in channels])
        try:
            for channel in channels:
                await client.start_notify(channel, receive)
            deadline = monotonic() + args.seconds
            while client.is_connected and monotonic() < deadline:
                report(coach.tick(monotonic()))
                await asyncio.sleep(min(0.2, max(0, deadline - monotonic())))
        finally:
            report(coach.disconnect(monotonic()))
            emit("end", connected=client.is_connected, packets=dict(counts))


def parser():
    result = argparse.ArgumentParser(prog="hum-local")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="replay a synthetic brushing through the coach")
    scan = commands.add_parser("scan", help="show normally advertising Kolibree brushes")
    scan.add_argument("--seconds", type=seconds, default=12)
    for name, help_text in [
        ("inspect", "list a selected brush's services and characteristics"),
        ("count", "read the stored brushing count"),
        ("peek", "save the first classic brushing file from a file-service handle"),
        ("observe", "record notifications while you use the physical button"),
        ("imu", "collect a bounded sample of live motion data from a hum handle"),
    ]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument("identifier", help="identifier from scan on this computer")
        if name == "peek":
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
    return result


async def imu(client, args):
    with args.out.open("x", encoding="utf-8") as output:
        counts = Counter()
        start = monotonic()

        def receive(_, data):
            row = dict(profile=args.profile, elapsed_s=round(monotonic() - start, 6),
                       utc=stamp(), hex=data.hex())
            try:
                row.update(asdict(decode_raw(data)))
                counts["samples"] += 1
            except ValueError:
                counts["unknown_packets"] += 1
            print(json.dumps(row), file=output, flush=True)

        await stream_raw(client, args.seconds, args.hand == "right", receive)
        print(json.dumps(dict(samples=counts["samples"], unknown_packets=counts["unknown_packets"])))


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
    async with transport.connect(args.identifier) as client:
        if args.command == "inspect":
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
        elif args.command == "imu":
            await imu(client, args)
        else:
            await observe(client, args)


def main():
    args = parser().parse_args()
    try:
        asyncio.run(run(args))
    except (BleakError, OSError, TimeoutError, ValueError) as exc:
        print(f"hum-local: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
