"""Check known household brushes with one scan and count-only inventory reads."""

import argparse
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from math import isfinite
from pathlib import Path
import re

from bleak.exc import BleakError

from .device_info import read_inventory
from .protocol import Advertisement
from .transport import connect_device, discover_devices, handle_alias


CAPTURE_ALIAS = re.compile(r"hum-[0-9a-f]{16}")


@dataclass(frozen=True)
class Target:
    person: str
    handle: str | None
    bluetooth_id: str | None = None
    model_code: int | None = None

    @property
    def capture_alias(self):
        if self.bluetooth_id is not None:
            return handle_alias(self.bluetooth_id)
        if self.handle is not None and CAPTURE_ALIAS.fullmatch(self.handle):
            return self.handle
        return None


def read_roster(path: Path):
    """Read local path aliases and optional exact identities from the family roster."""
    with path.open(encoding="utf-8-sig") as stream:
        raw = json.load(stream)
    return roster_targets(raw)


def roster_targets(raw):
    """Validate the same local identities for the status reader and family coach."""
    if not isinstance(raw, dict) or not isinstance(raw.get("people"), list):
        raise ValueError("The roster must contain a people list.")
    targets = []
    people, aliases, identities = set(), set(), set()
    for entry in raw["people"]:
        person, handles = (entry.get("id"), entry.get("handles")) if isinstance(entry, dict) else (None, None)
        if not isinstance(person, str) or not person.strip() or person in people or not isinstance(handles, list):
            raise ValueError("Each roster person needs a unique, nonempty id and a handles list.")
        people.add(person)
        if not handles:
            targets.append(Target(person, None))
        for brush in handles:
            if not isinstance(brush, dict):
                raise ValueError("Each handle needs a unique, nonempty id.")
            alias, address, model_code = brush.get("id"), brush.get("bluetooth_id"), brush.get("model_code")
            if not isinstance(alias, str) or not alias.strip() or alias in aliases:
                raise ValueError("Each handle needs a unique, nonempty id.")
            if address is not None and (not isinstance(address, str) or not address.strip()):
                raise ValueError("A Bluetooth identifier must be a nonempty string from this computer's scan.")
            if model_code is not None and (type(model_code) is not int or not 0 <= model_code <= 255):
                raise ValueError("A roster model_code must be a previously verified Bluetooth model byte.")
            aliases.add(alias)
            target = Target(person, alias, address.strip() if address is not None else None, model_code)
            identity = target.capture_alias
            if identity is not None:
                if identity in identities:
                    raise ValueError("Duplicate Bluetooth identifier or capture alias in the family roster.")
                identities.add(identity)
            targets.append(target)
    return targets


def _public_fields(data):
    versions = data.get("versions") or {}
    raw_battery = data.get("battery") or {}
    battery = {field: raw_battery[field] for field in ("percent", "charging", "level", "level_code")
               if field in raw_battery}
    return {"firmware": versions.get("firmware"), "hardware": versions.get("hardware"),
            "battery": battery or None, "pending_brushings": data.get("pending_classic_brushings")}


async def snapshot(roster_path, *, seconds=12, discover=None, connect=None, inventory=None):
    """Check roster entries in order, connecting exclusively to exact identity matches."""
    if not isfinite(seconds) or seconds <= 0:
        raise ValueError("The scan duration must be finite and positive.")
    targets = read_roster(roster_path)
    discover = discover_devices if discover is None else discover
    connect = connect_device if connect is None else connect
    inventory = read_inventory if inventory is None else inventory
    visible = {handle_alias(row["identifier"]): (row, device) for row, device in await discover(seconds)}
    assigned = set()
    brushes = []
    for target in targets:
        row_out = {"person": target.person, "handle": target.handle}
        brushes.append(row_out)
        identity = target.capture_alias
        if identity is None:
            row_out["status"] = "not_registered"
            continue
        found = visible.get(identity)
        if found is None:
            row_out["status"] = "not_advertising"
            continue
        row, device = found
        if target.bluetooth_id is not None and row["identifier"].casefold() != target.bluetooth_id.casefold():
            row_out["status"] = "not_advertising"
            continue
        assigned.add(identity)
        model_code = row.get("model_code")
        if model_code is None:
            model_code = target.model_code
            model_source = "roster" if model_code is not None else None
        else:
            model_source = "advertisement"
        advertisement = Advertisement(model_code, False) if model_code is not None else None
        row_out["model"] = advertisement.model if advertisement is not None else None
        if model_source is not None:
            row_out["model_source"] = model_source
        data, teardown_failed = None, False
        try:
            async with connect(device) as client:
                data = await inventory(client, advertisement, advertised_name=row.get("name"))
        except (BleakError, OSError, ValueError):
            if data is None:
                row_out["status"] = "not_readable"
                continue
            teardown_failed = True
        fields = _public_fields(data)
        row_out.update(fields)
        unavailable = [field for field, value in fields.items() if value is None]
        if len(unavailable) == len(fields):
            row_out["status"] = "not_readable"
        elif unavailable or teardown_failed:
            row_out["status"] = "partial"
            row_out["unavailable"] = unavailable
            if teardown_failed:
                row_out["disconnect_failed"] = True
        else:
            row_out["status"] = "ok"
    return {"checked_at_utc": datetime.now(timezone.utc).isoformat(), "brushes": brushes,
            "unassigned_advertisements": len(visible.keys() - assigned)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster", type=Path, help="private family roster on this computer")
    parser.add_argument("--seconds", type=float, default=12, help="duration of the initial Bluetooth scan")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(asyncio.run(snapshot(args.roster, seconds=args.seconds)), indent=2))
    except BleakError:
        parser.exit(1, "Bluetooth scanning failed on this computer.\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not check family brush status. {error}\n")


if __name__ == "__main__":
    main()
