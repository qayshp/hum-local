"""Verify the Android preview's exported score for the published synthetic recording."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent.parent))
sys.path.insert(0, str(LAB.parent / "bluetooth-lab"))
from hum_local.surfaces import SurfacePass, surface_passes, validate_model_score
from stock_classic_fixture import stock_classic_frame


ENGINE = "Colgate Connect Android 2.27.0 ARM64"
EXPECTED_PASSES = {
    SurfacePass("UpMolRiInt", 1, 0, 4000),
    SurfacePass("UpMolLeInt", 1, 45, 3000),
    SurfacePass("UpIncInt", 1, 80, 2500),
    SurfacePass("UpIncInt", 2, 110, 4500),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("score", type=Path, help="JSON saved with Export score JSON")
    args = parser.parse_args()
    try:
        frame = stock_classic_frame()
        with args.score.open(encoding="utf-8-sig") as source:
            report = json.load(source)
        coverage = validate_model_score(report, frame, sha256(frame).hexdigest())
        if report.get("engine") != ENGINE:
            raise ValueError(f"Expected the {ENGINE} engine.")
        if (coverage, report["duration_ms"]) != (15, 15500):
            raise ValueError("Expected 15% coverage and 15,500 ms of model-processed time.")
        if set(surface_passes(report)) != EXPECTED_PASSES:
            raise ValueError("The model-assigned surface passes differ from the reference run.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Preview score check failed: {error}\n")
    print("Verified synthetic HE1 score: 15% coverage, 16 seconds motor-on, "
          "15.5 seconds processed, and four expected passes.")


if __name__ == "__main__":
    main()
