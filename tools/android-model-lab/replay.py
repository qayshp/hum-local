"""Score a Classic v2 stored brushing in an offline Android ARM64 emulator."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from time import monotonic, sleep
from uuid import uuid4
from zipfile import BadZipFile, ZipFile


LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent.parent))
sys.path.insert(0, str(LAB.parent / "bluetooth-lab"))
from hum_local.stored_file import decode_stored_file
from hum_local.surfaces import default_checkup
from stock_classic_fixture import stock_classic_frame


PACKAGE = "org.humlocal.scorelab"
BASE_SHA = "f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a"
LIB_SHA = "869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2"
MAX_FRAME = 10250


def archived_code(path):
    """Read the two exact signed-archive members required by the diagnostic."""
    with ZipFile(path) as archive:
        base = archive.read("com.colgate.hum.apk")
        split = archive.read("config.arm64_v8a.apk")
    with ZipFile(BytesIO(split)) as apk:
        library = apk.read("lib/arm64-v8a/libkml_jni.so")
    if sha256(base).hexdigest() != BASE_SHA or sha256(library).hexdigest() != LIB_SHA:
        raise ValueError("Use the archived Colgate Connect Android 2.27.0 XAPK.")
    return base, library


def load_frame(path):
    if path is None:
        frame = stock_classic_frame()
    else:
        with path.open("rb") as source:
            frame = source.read(MAX_FRAME + 1)
    return frame, classic_record(frame)


def classic_record(frame):
    decoded = decode_stored_file(frame)
    if decoded.family != "Classic" or not decoded.samples:
        raise ValueError("Select an original Classic v2 file with 500 ms motor samples and its CRC.")
    return decoded


class AndroidReplay:
    def __init__(self, adb, port, serial):
        if re.fullmatch(r"emulator-[0-9]+", serial) is None:
            raise ValueError("Select a disposable emulator with --serial emulator-NNNN.")
        self.adb = [adb, "-P", str(port), "-s", serial]
        self.run_id = f"run_{uuid4().hex}"
        self.directory = f"files/{self.run_id}"

    def command(self, *arguments, data=None, check=True):
        result = subprocess.run([*self.adb, *arguments], input=data, capture_output=True, timeout=60)
        if check and result.returncode != 0:
            detail = (result.stderr or result.stdout).decode(errors="replace").strip()
            raise ValueError(f"Android command failed. {detail[:500]}")
        return result

    def shell(self, command, *, data=None, check=True):
        return self.command("shell", "-T", command, data=data, check=check)

    def check_guest(self):
        if self.shell("getprop ro.product.cpu.abi").stdout.strip() != b"arm64-v8a":
            raise ValueError("Use an Android ARM64 guest for this archived library.")
        if self.shell("getprop ro.kernel.qemu").stdout.strip() != b"1":
            raise ValueError("The selected Android target did not identify itself as an emulator.")
        if b"Active default network: none" not in self.shell("dumpsys connectivity").stdout:
            raise ValueError("Disable the emulator's Wi-Fi and mobile data before starting the replay.")

    def wait_result(self, timeout):
        command = (
            f"if test -f {self.directory}/result.json; then cat {self.directory}/result.json; "
            f"elif test -f {self.directory}/error.txt; then cat {self.directory}/error.txt; fi"
        )
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            report = self.shell(f"run-as {PACKAGE} sh -c '{command}'").stdout.strip()
            if report.startswith(b"{"):
                return json.loads(report)
            if report:
                raise ValueError(report.decode(errors="replace"))
            sleep(0.2)
        raise ValueError(f"The emulator produced no replay result within {timeout} seconds.")

    def clean_up(self):
        # ART can write profiles beside the copied APK. Stop the lab before
        # removing its unique, tool-created run directory under this app's UID.
        problems = []
        for command in (f"am force-stop {PACKAGE}", f"run-as {PACKAGE} rm -rf {self.directory}"):
            try:
                self.shell(command)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                problems.append(str(error))
        if problems:
            message = "Could not clean up the lab run in the disposable emulator. " + " ".join(problems)
            if sys.exception() is None:
                raise ValueError(message)
            print(message, file=sys.stderr)

    def replay(self, lab_apk, inputs, *, live=False, bluetooth=False, guided=False):
        self.check_guest()
        self.command("install", "-r", str(lab_apk))
        if bluetooth:
            for permission in ("BLUETOOTH_SCAN", "BLUETOOTH_CONNECT"):
                self.shell(f"pm grant {PACKAGE} android.permission.{permission}")
        self.shell(f"run-as {PACKAGE} mkdir -p {self.directory}")
        try:
            names = ("archive.apk", "libkml_jni.so")
            if not bluetooth:
                names += ("motion.json" if live else "recording.brush",)
            for name, content in zip(names, inputs, strict=True):
                path = f"{self.directory}/{name}"
                self.shell(f"run-as {PACKAGE} sh -c 'exec 3>{path} && chmod 444 {path} && cat >&3'",
                           data=content)
            self.shell(f"am force-stop {PACKAGE}")
            mode = " --ez bluetooth true" if bluetooth else " --ez live true" if live else ""
            if guided:
                mode += " --ez guided true"
            self.shell(f"am start -W -n {PACKAGE}/.ReplayActivity --es run {self.run_id}{mode}")
            return self.wait_result(155 if guided else 30)
        finally:
            self.clean_up()


def replay_arguments(parser):
    parser.add_argument("xapk", type=Path, help="your local, original Colgate Connect 2.27.0 XAPK")
    parser.add_argument("--lab-apk", type=Path, required=True, help="APK built by the companion build.py")
    parser.add_argument("--output", type=Path, help="new local JSON file instead of printing the result")
    parser.add_argument("--adb", default="adb", help="Android SDK adb executable")
    parser.add_argument("--adb-port", type=int, default=5037, help="local ADB server port")
    parser.add_argument("--serial", required=True, help="explicit isolated ARM64 emulator serial")


def write_report(result, output):
    answer = json.dumps(result, indent=2, allow_nan=False)
    if output:
        with output.open("x", encoding="utf-8", newline="\n") as destination:
            destination.write(answer + "\n")
    else:
        print(answer)


def score_frame(args, model, frame, decoded):
    result = AndroidReplay(args.adb, args.adb_port, args.serial).replay(args.lab_apk, (*model, frame))
    if (result["frame_sha256"] != sha256(frame).hexdigest()
            or result["timestamp_seconds"] != decoded.timestamp_seconds or result["brush_model"] != "HE1"):
        raise ValueError("The result did not match the verified input recording.")
    if result["coverage_percent"] != default_checkup(result)["coverage_percent"]:
        raise ValueError("The Android and Hum Local default coverage computations disagree.")
    result["motor_on_ms"] = decoded.active_time_ms
    return result


def score_archive(args):
    from hum_local.history_archive import archived_scored_frames, read_recorded_frame, save_model_score

    seen = set()
    results = []
    pending = []
    # End the archive's read transaction before committing any scores.
    for _, receipt, digest, frame, report in archived_scored_frames(args.archive):
        if (args.receipt is not None and receipt != args.receipt) or digest in seen:
            continue
        seen.add(digest)
        if report is not None:
            results.append({"receipt_id": receipt, "state": "already_saved",
                            "coverage_percent": report["coverage_percent"]})
            continue
        try:
            classic_record(frame)
        except ValueError as error:
            if args.receipt is not None:
                raise ValueError(f"Receipt {receipt}: {error}") from error
            results.append({"receipt_id": receipt, "state": "unscorable", "reason": str(error)})
        else:
            pending.append(receipt)
    if args.receipt is not None and not seen:
        raise ValueError(f"No archive receipt with ID {args.receipt}.")
    if pending:
        model = archived_code(args.xapk)
        for receipt in pending:
            try:
                frame = read_recorded_frame(args.archive, receipt)
                report = score_frame(args, model, frame, classic_record(frame))
                results.append(save_model_score(args.archive, receipt, report))
            except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.SubprocessError) as error:
                raise ValueError(f"Receipt {receipt}: {error}. Earlier committed scores remain available.") from error
    return {"receipts": sorted(results, key=lambda result: result["receipt_id"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    replay_arguments(parser)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--record", type=Path, help="Classic v2 file from a Hum Electric HE1 (default is invented)")
    inputs.add_argument("--archive", type=Path, help="score distinct recordings in a known HE1 brush's Hum archive")
    parser.add_argument("--receipt", type=int, help="with --archive, score just this receipt ID")
    args = parser.parse_args()
    if args.receipt is not None and (args.archive is None or args.receipt < 1):
        parser.error("--receipt requires --archive and a positive receipt ID")
    try:
        if args.output and args.output.exists():
            raise FileExistsError("Choose a new output file for the replay.")
        if args.archive is not None:
            result = score_archive(args)
        else:
            frame, decoded = load_frame(args.record)
            result = score_frame(args, archived_code(args.xapk), frame, decoded)
        write_report(result, args.output)
    except (OSError, ValueError, KeyError, BadZipFile, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"Could not replay the stored brushing. {error}\n")


if __name__ == "__main__":
    main()
