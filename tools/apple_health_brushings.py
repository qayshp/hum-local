"""Export toothbrushing intervals from an Apple Health XML file or export ZIP."""

import sys
from pathlib import Path

# The same launcher works in a source checkout and the portable Windows installation.
checkout = Path(__file__).resolve().parents[1]
if (checkout / "hum_local" / "apple_health.py").is_file():
    sys.path.insert(0, str(checkout))

from hum_local.apple_health import export_brushings, main


if __name__ == "__main__":
    main()
