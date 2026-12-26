"""Read the static service registration map of the inventoried Connect M1 0.11.1 ZIP."""

import argparse
import json
from pathlib import Path
from struct import unpack_from
from zipfile import BadZipFile

from tools.verify_he1_packages import M1_INVENTORY, read_members, require


IMAGE_BASE = 0x1F000


def service_map(image: bytes) -> dict[int, dict[int, int]]:
    """Follow this build's two literal pools. Keep the descriptor length bytes raw."""
    require(len(image) >= 0x1CC94, "Truncated M1 literal pools")
    first, stop = unpack_from("<I4xI", image, 0x3260)
    source, ram_start, ram_stop = unpack_from("<III", image, 0x1CC88)
    limit = IMAGE_BASE + len(image)
    require(IMAGE_BASE <= first < stop <= limit and first % 4 == stop % 4 == 0,
            "Invalid service table bounds")
    require(0x20000000 <= ram_start < ram_stop <= 0x20100000
            and source % 4 == ram_start % 4 == ram_stop % 4 == 0
            and IMAGE_BASE <= source and source + (ram_stop - ram_start) <= limit,
            "Invalid initialized RAM mapping")

    def offset(address, size):
        if ram_start <= address < ram_stop:
            require(address + size <= ram_stop, "Descriptor crosses initialized RAM boundary")
            address = source + (address - ram_start)
        require(IMAGE_BASE <= address and address + size <= limit, "Pointer outside M1 image")
        return address - IMAGE_BASE

    def pointers(address, count):
        require(address % 4 == 0 and count > 0, "Invalid pointer table")
        return unpack_from(f"<{count}I", image, offset(address, 4 * count))

    services = {}
    for service in pointers(first, (stop - first) // 4):
        require(service % 4 == 0, "Unaligned service descriptor")
        sid, count, table = unpack_from("<BB2xI", image, offset(service, 8))
        require(sid not in services, "Duplicate service ID")
        characteristics = {}
        for descriptor in pointers(table, count):
            cid, length = unpack_from("<BB", image, offset(descriptor, 2))
            require(cid not in characteristics, "Duplicate characteristic ID")
            characteristics[cid] = length
        services[sid] = characteristics
    return services


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, metavar="PRIVATE_ZIP")
    args = parser.parse_args()
    try:
        package = json.loads(M1_INVENTORY.read_text(encoding="utf-8"))["package"]
        _, image = read_members(args.archive, package, "app_gru")
        services = service_map(image)
    except (OSError, BadZipFile):
        parser.error("Cannot read the local ZIP or inventory.")
    except ValueError as error:
        parser.error(str(error))

    print("Connect M1 0.11.1 static registration map (service -> characteristic IDs, hex)")
    for service, characteristics in services.items():
        print(f"{service:02X} ->", " ".join(f"{cid:02X}" for cid in characteristics))
    print("This table alone cannot establish runtime availability or HE1 behavior.")


if __name__ == "__main__":
    main()
