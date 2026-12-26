"""Measure default HE1 angle compatibility on an isolated offline ARM64 emulator."""

import argparse
import json
from pathlib import Path
import subprocess
from zipfile import BadZipFile

from replay import AndroidReplay, BASE_SHA, LIB_SHA, archived_code, replay_arguments, write_report
from ble import GUIDED_SEQUENCE


def check_batch(data, reverse, start, count):
    if (data["brush_model"] != "HE1" or data["reverse"] is not reverse
            or tuple(data["targets"]) != GUIDED_SEQUENCE or len(data["rows"]) != count):
        raise ValueError("Unexpected angle lab report.")
    for index, row in enumerate(data["rows"], start):
        pitch = 2 * index - (87 if reverse else 88)
        if row["pitch"] != pitch or any(len(row[k]) != 180 for k in ("rolls", "pitches", "masks")):
            raise ValueError("Incomplete sweep row.")
        for column, (r, p, mask) in enumerate(zip(row["rolls"], row["pitches"], row["masks"], strict=True)):
            roll = 179 - column * 2 if reverse else -180 + column * 2
            if (not abs((r - roll + 180) % 360 - 180) < 0.15 or not abs(p - pitch) < 0.05
                    or type(mask) is not int or not 0 <= mask < 65536):
                raise ValueError("Invalid mask or observed angles outside sweep tolerances.")


def collect(args):
    base, lib = archived_code(args.xapk)
    args.folder.mkdir(exist_ok=True)
    for reverse, total, direction in ((False, 89, "forward"), (True, 88, "reverse")):
        for start in range(0, total, 10):
            count = min(10, total - start)
            output = args.folder / f"{direction}-{start:02}.json"
            if output.exists():
                data = json.loads(output.read_bytes())
                if data["archive"] != BASE_SHA or data["library"] != LIB_SHA:
                    raise ValueError("Existing rows from another archive.")
                check_batch(data, reverse, start, count)
                continue
            guest = AndroidReplay(args.adb, args.adb_port, args.serial)
            with guest.session(args.lab_apk):
                guest.stage("archive.apk", data=base)
                guest.stage("libkml_jni.so", data=lib)
                guest.start(f" --ei sweep_first {start} --ei sweep_count {count}"
                            + (" --ez reverse true" if reverse else ""))
                data = guest.wait_result(180)
            check_batch(data, reverse, start, count)
            write_report(dict(data, archive=BASE_SHA, library=LIB_SHA), output)
            print(f"{direction} {start + count}/{total}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    replay_arguments(parser)
    parser.add_argument("--folder", required=True, type=Path, help="private folder for resumable batches")
    args = parser.parse_args()
    if args.output:
        parser.error("Use --folder for the sweep instead of --output.")
    try:
        collect(args)
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"Cannot collect angle sweep. {error}\n")
