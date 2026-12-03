"""Test whether one disposable classic brushing survives two reads on fresh connections."""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import warnings

from .history import first_file, records_count
from .protocol import characteristic


def save_frame(path: Path, frame: bytes) -> dict:
    # The caller exclusively creates the trial directory. An interrupted write stays .partial.
    partial = path.with_suffix(".partial")
    with partial.open("xb") as output:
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identifier", help="one handle with exactly one disposable queued brushing")
    parser.add_argument("--out-dir", type=Path, required=True, help="new private trial directory")
    args = parser.parse_args()
    result = asyncio.run(probe(args.identifier, args.out_dir))
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "repeatable" else 1


if __name__ == "__main__":
    raise SystemExit(main())
