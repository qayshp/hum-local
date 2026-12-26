"""Cross-host rehearsals for a synthetic household, with one worker per role."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory, gettempdir

try:
    from .sync_lab import _check
    from .sync_peer import environment, read_line, write_line
    from .sync_process import _transport, windows_command
except ModuleNotFoundError as exc:
    if __name__ == "__main__" and exc.name in ("cryptography", "bleak"):
        raise SystemExit("Install the package with the recovery-drill extra.") from None
    raise


@contextmanager
def channel(command=None, *, expected=None):
    """One source-checked worker per role, even when both run on the same machine."""
    with TemporaryDirectory(prefix="hum-trial-") as folder:
        with _transport(command, Path(folder), trial=True) as (send, info, _):
            if expected is not None:
                _check(not expected or info == expected, "Peer changed during trial")
                expected.update(info)
            yield send
            _check(send(action="finish") == {"status": "closed"}, "Unexpected worker exit")
    _check(not Path(folder).exists(), "Worker temporary root survived cleanup")


def serve(reader, writer):
    root = Path(gettempdir()).resolve()
    _check("HUM_SYNC_TMP" in os.environ and root == Path(os.environ["HUM_SYNC_TMP"]).resolve(),
           "Unexpected worker temporary directory")
    write_line(writer, environment())
    first = read_line(reader)
    with TemporaryDirectory(dir=root, prefix="hum-worker-") as folder:
        if first.get("action") == "recover":
            from .sync_transfer import receive
            receive(first, Path(folder), reader, writer)
        elif first.get("action") == "restricted":
            from .sync_reader import receive
            receive(first, reader, writer)
        elif first.get("action") in ("conflict", "loss"):
            from .sync_conflict import receive
            receive(first, Path(folder), reader, writer)
        elif first.get("action") == "deposit":
            from .sync_custodian import receive
            receive(first, Path(folder), reader, writer)
        elif first.get("action") == "rebuild":
            from .sync_custody import receive
            receive(first, Path(folder), reader, writer)
        elif first.get("action") in ("original", "custody", "replacement", "generate", "survivor"):
            from .sync_coordinator import receive
            receive(first, Path(folder), reader, writer)
        else:
            raise ValueError("Unexpected trial")
        _check(read_line(reader) == {"action": "finish"}, "Expected end of trial")
    _check(not Path(folder).exists(), "Worker directory survived cleanup")
    write_line(writer, {"status": "closed"})


def run(command=None, *, recovery=True, restricted=True, conflict=False, loss=False,
        coordinator=False, custody=False, service=False, gui=False):
    info = {}

    def connect():
        return channel(command, expected=info)

    report = dict(host=environment(), peer=info)
    if restricted:
        from .sync_reader import trial
        report["restricted"] = trial(connect, gui=gui)
    if recovery:
        from .sync_transfer import transfer
        report["recovery"] = transfer(connect, gui=gui)
    if conflict:
        from .sync_conflict import trial
        report["conflict"] = trial(connect, gui=gui)
    if loss:
        from .sync_loss import trial
        report["loss"] = trial(connect, gui=gui)
    if coordinator:
        from .sync_coordinator import trial
        report["coordinator"] = trial(connect, gui=gui)
    if custody:
        from .sync_custody import trial
        report["custody"] = trial(connect, gui=gui)
    if service:
        from .sync_service_trial import trial
        report["service"] = trial(connect, gui=gui)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--recovery-only", action="store_true")
    modes.add_argument("--restricted-only", action="store_true")
    modes.add_argument("--conflict-only", action="store_true",
                       help="Exercise offline assignment corrections instead of the default two trials")
    modes.add_argument("--loss-only", action="store_true",
                       help="Recover a never-sent correction after another client changes the assignment")
    modes.add_argument("--coordinator-only", action="store_true",
                       help="Replace a lost coordinator using a trusted peer's current recovery inputs")
    modes.add_argument("--custody-only", action="store_true",
                       help="Keep encrypted history, keys and permissions with separate processes")
    modes.add_argument("--service-only", action="store_true",
                       help="Resume a synthetic upload and replace the service during offline review")
    modes.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--gui", action="store_true", help="Exercise Tk controls on each selected peer")
    parser.add_argument("--windows-ssh", nargs=2, metavar=("HOST_ALIAS", "TEMP_FOLDER"),
                        help="Use an existing trusted SSH alias and dedicated PowerShell workspace")
    args = parser.parse_args()
    if args.worker:
        try:
            serve(sys.stdin.buffer, sys.stdout.buffer)
        except Exception:
            raise SystemExit("Trial worker stopped.") from None
        return
    try:
        command = windows_command(*args.windows_ssh, trial=True) if args.windows_ssh else None
        default_trials = not (args.conflict_only or args.loss_only or args.coordinator_only
                              or args.custody_only or args.service_only)
        report = run(command, recovery=default_trials and not args.restricted_only,
                     restricted=default_trials and not args.recovery_only,
                     conflict=args.conflict_only, loss=args.loss_only, coordinator=args.coordinator_only,
                     custody=args.custody_only, service=args.service_only, gui=args.gui)
    except (OSError, EOFError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"Trial stopped ({type(error).__name__}). Check dependencies, source and peer.\n")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
