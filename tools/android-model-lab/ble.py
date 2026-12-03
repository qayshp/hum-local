"""Run the Android coaching lab against the marker-verified synthetic BLE brush."""

import argparse
import subprocess
from zipfile import BadZipFile

from replay import AndroidReplay, archived_code, replay_arguments, write_report


def verify_session(result):
    if (result["fixture"] != "HumCoachLab" or result["brush_model"] != "HE1"
            or result["stream_disable_acknowledged"] is not True):
        raise ValueError("The isolated Bluetooth session did not complete on the expected fixture.")
    states = [item["state"] for item in result["motor"]]
    if states != ["IDLE", "RUNNING", "PAUSED", "RUNNING", "ENDED"]:
        raise ValueError("The fixture's full motor and pause sequence was not observed.")
    if (result["paused_sample_count"] <= 0 or result["sensor_tick_wraps"] != 1
            or result["motor_on_ms"] <= 0 or not result["updates"]):
        raise ValueError("The fixture did not supply the expected live motion and coaching updates.")
    feedback = 0
    for update in result["updates"]:
        if update["paused"] and (update["prompt_credit"] or update.get("movement_feedback")):
            raise ValueError("The coach credited feedback during a motor pause.")
        if update.get("movement_feedback"):
            quality = update["quality"]
            if not update["prompt_credit"] or not quality["movement_correct"] or quality["speed"] != "Correct":
                raise ValueError("A movement cue did not match the required native quality outputs.")
            feedback += 1
    if feedback != result["movement_feedback_count"]:
        raise ValueError("Reported movement cue count did not match the feedback events.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    replay_arguments(parser)
    args = parser.parse_args()
    try:
        if args.output and args.output.exists():
            raise FileExistsError("Choose a new output file for the coaching session.")
        base, library = archived_code(args.xapk)
        guest = AndroidReplay(args.adb, args.adb_port, args.serial)
        result = guest.replay(args.lab_apk, (base, library), bluetooth=True)
        verify_session(result)
        write_report(result, args.output)
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"Could not run the Android Bluetooth coach. {error}\n")


if __name__ == "__main__":
    main()
