"""Score saved Hum recordings in an offline Android ARM64 emulator."""

import argparse
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import uuid4
from zipfile import BadZipFile, ZipFile


LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent.parent))
sys.path.insert(0, str(LAB.parent / "bluetooth-lab"))
from hum_local.iphone_coach_history import HE1_MODEL_CODE, MAX_EXPORT_BYTES, read_history
from hum_local.stored_file import decode_stored_file
from hum_local.surfaces import default_checkup
from stock_classic_fixture import stock_classic_frame


PACKAGE = "org.humlocal.scorelab"
BASE_SHA = "f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a"
LIB_SHA = "869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2"
MAX_FRAME = 10250
BACKUP_OUTCOMES = ("scores_added", "scores_kept", "other_model", "unidentified", "unsupported", "failed_scores")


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

    def command(self, *arguments, data=None, stdin=None, stdout=subprocess.PIPE, check=True):
        result = subprocess.run([*self.adb, *arguments], input=data, stdin=stdin, stdout=stdout,
                                stderr=subprocess.PIPE, timeout=60)
        if check and result.returncode != 0:
            detail = (result.stderr or result.stdout or b"").decode(errors="replace").strip()
            raise ValueError(f"Android command failed. {detail[:500]}")
        return result

    def shell(self, command, *, data=None, stdin=None, stdout=subprocess.PIPE, check=True):
        return self.command("shell", "-T", command, data=data, stdin=stdin, stdout=stdout, check=check)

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

    @contextmanager
    def session(self, lab_apk, *, bluetooth=False):
        self.check_guest()
        self.command("install", "-r", str(lab_apk))
        if bluetooth:
            for permission in ("BLUETOOTH_SCAN", "BLUETOOTH_CONNECT"):
                self.shell(f"pm grant {PACKAGE} android.permission.{permission}")
        self.shell(f"run-as {PACKAGE} mkdir -p {self.directory}")
        try:
            yield
        finally:
            self.clean_up()

    def stage(self, name, *, data=None, source=None):
        path = f"{self.directory}/{name}"
        self.shell(f"run-as {PACKAGE} sh -c 'exec 3>{path} && chmod 444 {path} && cat >&3'",
                   data=data, stdin=source)

    def start(self, mode):
        self.shell(f"am force-stop {PACKAGE}")
        self.shell(f"am start -W -n {PACKAGE}/.ReplayActivity --es run {self.run_id}{mode}")

    def replay(self, lab_apk, inputs, *, live=False, bluetooth=False, guided=False, compare_surfaces=False):
        if compare_surfaces and (not live or bluetooth or guided):
            raise ValueError("Surface comparison requires an offline live replay.")
        with self.session(lab_apk, bluetooth=bluetooth):
            names = ("archive.apk", "libkml_jni.so")
            if not bluetooth:
                names += ("motion.json" if live else "recording.brush",)
            for name, content in zip(names, inputs, strict=True):
                self.stage(name, data=content)
            mode = " --ez bluetooth true" if bluetooth else " --ez live true" if live else ""
            if guided:
                mode += " --ez guided true"
            if compare_surfaces:
                mode += " --ez compare_surfaces true"
            self.start(mode)
            return self.wait_result(155 if guided or compare_surfaces else 30)

    def replay_phone_backup(self, lab_apk, model, source, staged_output, *, include_unlabeled):
        with self.session(lab_apk):
            self.stage("archive.apk", data=model[0])
            self.stage("libkml_jni.so", data=model[1])
            with source.open("rb") as history:
                self.stage("history-input.json", source=history)
            mode = " --ez phone_backup true"
            if include_unlabeled:
                mode += " --ez include_unidentified true"
            self.start(mode)
            counts = self.wait_result(600)
            result_path = f"{self.directory}/scored-history.json"
            size = int(self.shell(f"run-as {PACKAGE} sh -c 'wc -c < {result_path}'").stdout)
            if not 1 <= size <= MAX_EXPORT_BYTES:
                raise ValueError("The scored backup is empty or exceeds the 128 MiB limit.")
            with staged_output.open("xb") as output:
                self.shell(f"run-as {PACKAGE} cat {result_path}", stdout=output)
                if os.fstat(output.fileno()).st_size != size:
                    raise ValueError("The scored backup transfer was incomplete.")
                os.fsync(output.fileno())
            return counts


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


def stage_phone_backup(source, destination):
    if not source.is_file():
        raise ValueError("Select an existing, regular iPhone history backup.")
    with source.open("rb") as original, destination.open("xb") as staged:
        remaining = MAX_EXPORT_BYTES
        if os.fstat(original.fileno()).st_size > remaining:
            raise ValueError("The iPhone history backup exceeds the 128 MiB limit.")
        while chunk := original.read(min(1024 * 1024, remaining + 1)):
            if len(chunk) > remaining:
                raise ValueError("The iPhone history backup exceeds the 128 MiB limit.")
            staged.write(chunk)
            remaining -= len(chunk)


def verify_phone_backup(original, scored, counts, *, include_unlabeled):
    if not isinstance(counts, dict) or counts.keys() != {"recordings", *BACKUP_OUTCOMES} or any(
        type(value) is not int or value < 0 for value in counts.values()
    ):
        raise ValueError("The emulator returned invalid scoring counts.")
    if (counts["recordings"] != len(original.recordings)
            or sum(counts[key] for key in BACKUP_OUTCOMES) != counts["recordings"]):
        raise ValueError("The emulator scoring counts did not account for every recording.")
    if (original.people != scored.people or original.brush_assignments != scored.brush_assignments
            or original.observations != scored.observations or original.warnings != scored.warnings
            or len(original.recordings) != len(scored.recordings)):
        raise ValueError("The scored copy changed the original history or family data.")

    added = kept = other_model = unidentified = 0
    for before, after in zip(original.recordings, scored.recordings, strict=True):
        if replace(after, checkup=before.checkup) != before:
            raise ValueError("The scored copy changed an original recording.")
        if before.checkup is not None:
            if after.checkup != before.checkup:
                raise ValueError("The scored copy changed an existing check-up.")
            kept += 1
        elif before.brush_model_code not in (None, HE1_MODEL_CODE):
            other_model += 1
        elif before.brush_model_code is None and not include_unlabeled:
            if after.checkup is not None:
                raise ValueError("The scored copy added a check-up for a recording with no model saved.")
            unidentified += 1
        elif after.checkup is not None:
            added += 1
    if (added, kept, other_model, unidentified) != tuple(
        counts[key] for key in ("scores_added", "scores_kept", "other_model", "unidentified")
    ):
        raise ValueError("The reported scoring counts did not match the verified output.")


def score_phone_backup(args):
    with TemporaryDirectory(dir=args.output.parent, prefix=".hum-phone-score-") as folder:
        source = Path(folder) / "original.json"
        staged_output = Path(folder) / "scored.json"
        stage_phone_backup(args.phone_backup, source)
        original = read_history(source)
        guest = AndroidReplay(args.adb, args.adb_port, args.serial)
        counts = guest.replay_phone_backup(args.lab_apk, archived_code(args.xapk), source, staged_output,
                                           include_unlabeled=args.include_unlabeled_he1)
        verify_phone_backup(original, read_history(staged_output), counts,
                            include_unlabeled=args.include_unlabeled_he1)
        if os.name == "nt":
            staged_output.rename(args.output)  # Windows refuses to replace an existing destination.
        else:
            staged_output.chmod(0o600)
            os.link(staged_output, args.output)
        return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    replay_arguments(parser)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--record", type=Path, help="Classic v2 file from a Hum Electric HE1 (default is invented)")
    inputs.add_argument("--archive", type=Path, help="score distinct recordings in a known HE1 brush's Hum archive")
    inputs.add_argument("--phone-backup", type=Path, help="add new check-ups to a Hum Coach iPhone history backup")
    parser.add_argument("--receipt", type=int, help="with --archive, score just this receipt ID")
    parser.add_argument("--include-unlabeled-he1", action="store_true",
                        help="with --phone-backup, include unmarked recordings from confirmed HE1 brushes")
    args = parser.parse_args()
    if args.receipt is not None and (args.archive is None or args.receipt < 1):
        parser.error("--receipt requires --archive and a positive receipt ID")
    if args.include_unlabeled_he1 and args.phone_backup is None:
        parser.error("--include-unlabeled-he1 requires --phone-backup")
    if args.phone_backup is not None and args.output is None:
        parser.error("--phone-backup requires --output for the scored copy")
    try:
        if args.output and (args.output.exists() or args.output.is_symlink()):
            raise FileExistsError("Choose a new output file for the replay.")
        if args.phone_backup is not None:
            counts = score_phone_backup(args)
            print(json.dumps(counts, separators=(",", ":"), allow_nan=False))
            return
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
