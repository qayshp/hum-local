"""Test whether one or two disposable Classic brushings can be read repeatably."""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import warnings

from .history import file_count, file_session, first_file, records_count, selected_classic_file
from .protocol import characteristic
from .stored_file import decode_stored_file


def save_frame(path: Path, frame: bytes, *, retryable=False) -> dict:
    if retryable:
        output = NamedTemporaryFile(dir=path.parent, prefix=".capture-", suffix=".partial", delete=False)
        partial = Path(output.name)
    else:
        # The trial owns a new directory and keeps an interrupted frame for inspection.
        partial = path.with_suffix(".partial")
        output = partial.open("xb")
    try:
        with output:
            output.write(frame)
            output.flush()
            os.fsync(output.fileno())
        if os.name == "nt":
            partial.rename(path)  # Windows refuses to replace an existing destination.
        else:
            os.link(partial, path)
            partial.unlink()
            for parent in (path.parent, path.parent.parent):
                fd = os.open(parent, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
    finally:
        if retryable:
            partial.unlink(missing_ok=True)
    return {"path": str(path), "bytes": len(frame), "sha256": hashlib.sha256(frame).hexdigest()}


async def probe(identifier: str, out_dir: Path, *, connect=None) -> dict:
    """Keep both verified files and describe the first unexpected observation."""
    if connect is None:
        from . import transport
        connect = transport.connect

    report = {"status": "error", "stage": "prepare", "directory": str(out_dir),
              "counts": {}, "copies": [], "same_frame": None}
    try:
        if not identifier.strip():
            raise ValueError("An explicit brush identifier is required.")
        out_dir.mkdir(mode=0o700, exist_ok=False)
        for index, stage in enumerate(("initial", "after_first", "after_second")):
            report["stage"] = "connect_" + stage
            async with connect(identifier) as client:
                report["stage"] = "count_" + stage
                if client.services.get_characteristic(characteristic(6, 1)) is None:
                    raise ValueError("This trial requires a classic file-service handle.")
                count = await records_count(client)
                report["counts"][stage] = count
                if count != 1:
                    report["status"] = "initial_count_not_one" if index == 0 else "count_changed"
                    return report
                if index < 2:
                    label = ("first", "second")[index]
                    report["stage"] = "read_" + label
                    with warnings.catch_warnings(record=True) as caught:
                        warnings.simplefilter("always", RuntimeWarning)
                        frame = await first_file(client, expected_count=1)
                    report["stage"] = "save_" + label
                    copy = save_frame(out_dir / (label + ".brush"), frame)
                    copy["teardown_warning"] = next(
                        (str(w.message) for w in caught if str(w.message).startswith("File passed CRC,")),
                        None,
                    )
                    report["copies"].append(copy)
                    if index == 1:
                        report["same_frame"] = copy["sha256"] == report["copies"][0]["sha256"]
                    if copy["teardown_warning"]:
                        report.update(status="transfer_warning", stage="teardown_" + label)
                        return report
                report["stage"] = "disconnect_" + stage
        report.update(stage="complete", status="repeatable" if report["same_frame"] else "frame_changed")
    except Exception as exc:
        report.update(status="error", error=str(exc) or type(exc).__name__)
    return report


async def probe_next(identifier: str, out_dir: Path, *, connect=None) -> dict:
    """Compare two select/stream operations in one session with the sequence after reopening."""
    if connect is None:
        from . import transport
        connect = transport.connect

    report = {"status": "error", "stage": "prepare", "directory": str(out_dir),
              "counts": {}, "copies": []}
    counts, copies = report["counts"], report["copies"]
    try:
        if not identifier.strip():
            raise ValueError("An explicit brush identifier is required.")
        out_dir.mkdir(mode=0o700, exist_ok=False)
        for label in ("first", "repeat"):
            report["stage"] = "connect_" + label
            async with connect(identifier) as client:
                report["stage"] = "open_" + label
                async with file_session(client) as command:
                    report["stage"] = before = "before_" + label
                    counts[before] = await file_count(command)
                    if counts[before] != 2:
                        report["status"] = "initial_count_not_two" if label == "first" else "count_changed"
                        return report
                    for selection in (1, 2):
                        suffix = f"{label}-{selection}"
                        report["stage"] = "read_" + suffix
                        async with selected_classic_file(client, command) as frame:
                            report["stage"] = "save_" + suffix
                            receipt = save_frame(out_dir / (suffix + ".brush"), frame)
                            receipt.update(pass_name=label, selection=selection)
                            copies.append(receipt)
                            report["stage"] = "decode_" + suffix
                            record = decode_stored_file(frame)
                            receipt["timestamp_seconds"] = record.timestamp_seconds
                            if record.family != "Classic" or record.header_status != 0:
                                raise ValueError("The saved frame is not a valid Classic brushing record.")
                            report["stage"] = "finish_stream_" + suffix
                    report["stage"] = after = "after_" + label
                    counts[after] = await file_count(command)
                    if counts[after] != 2:
                        report["status"] = "count_changed"
                        return report
                    report["stage"] = "close_" + label
                report["stage"] = "disconnect_" + label

        report["stage"] = "connect_final"
        async with connect(identifier) as client:
            if client.services.get_characteristic(characteristic(6, 1)) is None:
                raise ValueError("Classic file service unavailable after reconnecting.")
            report["stage"] = "after_reconnect"
            counts["after_reconnect"] = await records_count(client)
            if counts["after_reconnect"] != 2:
                report["status"] = "count_changed"
                return report

        digests = [copy["sha256"] for copy in copies]
        timestamps = {copy["timestamp_seconds"] for copy in copies[:2]}
        if digests[:2] != digests[2:]:
            status = "not_repeatable"
        elif digests[0] == digests[1]:
            status = "one_file_observed"
        elif len(timestamps) != 2 or 0 in timestamps:
            status = "indistinguishable_timestamps"
        else:
            status = "two_records_repeatable"
        report.update(status=status, stage="complete")
    except Exception as error:
        report.update(status="error", error=str(error) or type(error).__name__)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identifier", help="one known handle with disposable queued brushings")
    parser.add_argument("--out-dir", type=Path, required=True, help="new private trial directory")
    parser.add_argument("--check-next", action="store_true",
                        help="test two selections per session on a queue with exactly two disposable brushings")
    args = parser.parse_args(argv)
    check = probe_next if args.check_next else probe
    result = asyncio.run(check(args.identifier, args.out_dir))
    print(json.dumps(result, indent=2))
    expected = "two_records_repeatable" if args.check_next else "repeatable"
    return 0 if result["status"] == expected else 1


if __name__ == "__main__":
    raise SystemExit(main())
