"""Run the Android coaching lab against the marker-verified synthetic BLE brush."""

import argparse
import subprocess
from zipfile import BadZipFile

from replay import AndroidReplay, archived_code, replay_arguments, write_report


GUIDED_SEQUENCE = (
    "UpMolLeExt", "UpIncExt", "UpMolRiExt", "UpMolRiOcc", "UpMolRiInt", "UpIncInt", "UpMolLeInt", "UpMolLeOcc",
    "LoMolLeExt", "LoIncExt", "LoMolRiExt", "LoMolRiOcc", "LoMolRiInt", "LoIncInt", "LoMolLeInt", "LoMolLeOcc",
)


def verify_guidance(result):
    guide = result["guidance"]
    prompts = guide["prompts"]
    if (guide["mode"] != "guided" or guide["goal_ms"] != 120000 or guide["area_ms"] != 7500
            or tuple(prompt["target_zone"] for prompt in prompts) != GUIDED_SEQUENCE):
        raise ValueError("The guided session did not show the expected 16 areas.")
    completion = guide["completion"]
    motor = result["motor"]
    running_intervals = list(zip(motor[1:-1:2], motor[2::2], strict=True))
    if not completion or not 120000 <= completion["motor_on_ms"] <= result["motor_on_ms"]:
        raise ValueError("The guided session did not reach the two-minute motor-on goal.")
    for index, prompt in enumerate(prompts):
        if prompt["position"] != index + 1 or not index * 7500 <= prompt["motor_on_ms"] < (index + 1) * 7500:
            raise ValueError("A guided area changed outside its intended motor-on interval.")
        if not any(start["elapsed_ms"] <= prompt["elapsed_ms"] < stop["elapsed_ms"]
                   and prompt["motor_on_ms"] == start["motor_on_ms"] + prompt["elapsed_ms"] - start["elapsed_ms"]
                   for start, stop in running_intervals):
            raise ValueError("A guided area did not match the observed motor-on time.")
    if not prompts[-1]["elapsed_ms"] < completion["elapsed_ms"] <= motor[-1]["elapsed_ms"]:
        raise ValueError("The completion event did not follow the final guided area.")
    for update in result["updates"]:
        position = update["prompt_position"]
        if not 1 <= position <= len(GUIDED_SEQUENCE) or update["target_zone"] != GUIDED_SEQUENCE[position - 1]:
            raise ValueError("A native update was attributed to the wrong guided area.")
        if not update["paused"]:
            receipt = update["received_elapsed_ms"]
            motor_time = update["motor_on_ms"]
            if not any(start["elapsed_ms"] <= receipt <= stop["elapsed_ms"]
                       and motor_time == start["motor_on_ms"] + receipt - start["elapsed_ms"]
                       for start, stop in running_intervals):
                raise ValueError("A native update did not match the observed motor-on time.")
            if position != min(len(GUIDED_SEQUENCE), motor_time // 7500 + 1):
                raise ValueError("A native update arrived under the wrong motor-time prompt.")
        if update["motor_on_ms"] >= 120000 and update.get("cue"):
            raise ValueError("A movement cue was displayed after the two-minute goal.")


def verify_session(result, *, guided=False):
    if (result["fixture"] != "HumCoachLab" or result["brush_model"] != "HE1"
            or result["stream_disable_acknowledged"] is not True):
        raise ValueError("The isolated Bluetooth session did not complete on the expected fixture.")
    states = [item["state"] for item in result["motor"]]
    expected_states = ["IDLE", "RUNNING"] + ["PAUSED", "RUNNING"] * (2 if guided else 1) + ["ENDED"]
    if states != expected_states:
        raise ValueError("The fixture's full motor and pause sequence was not observed.")
    if (result["paused_sample_count"] <= 0 or result["sensor_tick_wraps"] != 1
            or result["motor_on_ms"] <= 0 or not result["updates"]):
        raise ValueError("The fixture did not supply the expected live motion and coaching updates.")
    feedback = 0
    for update in result["updates"]:
        if update["paused"] and (update["prompt_credit"] or update.get("movement_feedback")):
            raise ValueError("The coach credited feedback during a motor pause.")
        if update["active_contiguous_samples"] < 25 and update.get("cue") in (
                "Good movement", "Move the brush", "Slow down"):
            raise ValueError("The coach displayed movement feedback before a fresh 25-sample window.")
        if update.get("movement_feedback"):
            quality = update["quality"]
            if not update["prompt_credit"] or not quality["movement_correct"] or quality["speed"] != "Correct":
                raise ValueError("A movement cue did not match the required native quality outputs.")
            feedback += 1
    if feedback != result["movement_feedback_count"]:
        raise ValueError("Reported movement cue count did not match the feedback events.")
    if guided:
        verify_guidance(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    replay_arguments(parser)
    parser.add_argument("--guided", action="store_true", help="run the matching two-minute synthetic fixture")
    args = parser.parse_args()
    try:
        if args.output and args.output.exists():
            raise FileExistsError("Choose a new output file for the coaching session.")
        base, library = archived_code(args.xapk)
        guest = AndroidReplay(args.adb, args.adb_port, args.serial)
        result = guest.replay(args.lab_apk, (base, library), bluetooth=True, guided=args.guided)
        verify_session(result, guided=args.guided)
        write_report(result, args.output)
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"Could not run the Android Bluetooth coach. {error}\n")


if __name__ == "__main__":
    main()
