"""Generate a synthetic Classic v2 recording for stock app replay.

The three active bouts contain deliberately different orientations and variability
values. No pose or channel trace represents an observed mouth surface. A coverage
result from replay describes how the app interpreted these invented values.
"""

import argparse
from pathlib import Path
import struct
from zlib import crc32


STOCK_TIMESTAMP = 1796233406  # 2026-12-02 17:43:26 UTC
PERIOD_MS = 500

# (number of samples, motor active, central roll/pitch/yaw codes). One angle
# code represents two degrees. Pauses include motion as the orientation changes.
_SEGMENTS = (
    (9, True, (-32, -7, 20)),
    (2, False, (-3, 5, 4)),
    (13, True, (31, 16, -18)),
    (3, False, (7, 27, 9)),
    (10, True, (-14, 36, 32)),
)
_SWAY = (0, 1, 2, 1, 0, -1, -2, -1)


def stock_classic_frame(timestamp_seconds=STOCK_TIMESTAMP):
    """Return the complete file, including the little-endian transport CRC32."""
    if type(timestamp_seconds) is not int or not 0 <= timestamp_seconds <= 0xFFFFFFFF:
        raise ValueError("The fixture timestamp must be an unsigned 32-bit integer.")

    samples = []
    for count, active, (roll, pitch, yaw) in _SEGMENTS:
        for _ in range(count):
            i = len(samples)
            angles = (roll + _SWAY[i % 8], pitch + _SWAY[(i + 2) % 8], yaw + _SWAY[(i + 5) % 8])
            channels = (4 + i % 9, 12 + 3 * i % 11, 8 + i % 7, 24 + 2 * i % 15, 17 + 3 * i % 13)
            samples.append((active, struct.pack("<3b5B", *angles, *channels)))

    payload = bytearray(struct.pack("<IBHH", timestamp_seconds, 0, len(samples), PERIOD_MS))
    for start in range(0, len(samples), 8):
        group = samples[start:start + 8]
        payload.append(sum(1 << bit for bit, (active, _) in enumerate(group) if active))
        for _, sample in group:
            payload.extend(sample)
    frame = struct.pack("<BBI", 1, 2, len(payload)) + payload
    return frame + struct.pack("<I", crc32(frame))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new destination for the synthetic .brush file")
    parser.add_argument("--timestamp", type=int, default=STOCK_TIMESTAMP, help="fixture start in Unix seconds")
    args = parser.parse_args()
    try:
        frame = stock_classic_frame(args.timestamp)
        with args.output.open("xb") as stream:
            stream.write(frame)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not create the fixture. {error}\n")


if __name__ == "__main__":
    main()
