"""Offline research catalog. The demo uses only invented bytes and store IDs."""

from datetime import date
from graphlib import TopologicalSorter
from io import BytesIO
import re
from zipfile import ZipFile, ZipInfo

from .shared_manifest import (
    decode_manifest, encode_manifest, object_ref, validate_ref, verify_objects,
)


_METADATA = {"origin", "filename", "component", "build", "restrictions", "evidence"}
_TYPES = ("application", "game", "firmware", "bootloader", "research")
_RESULTS = {
    "listing": ("present", "missing", "offline"),
    "sha256": ("verified", "corrupt"),
    "independent-restore": ("restored-independently", "corrupt"),
    "format": ("passed", "failed"),
    "crc": ("passed", "failed"),
    "signature": ("passed", "failed"),
}


def _identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value)


def _day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Expected a calendar date in YYYY-MM-DD form.")
    return date.fromisoformat(value)


def _references(artifacts):
    """Distinct provenance records can refer to one content object."""
    if not isinstance(artifacts, dict):
        raise ValueError("Expected an artifact index.")
    refs = {}
    graph = TopologicalSorter()
    for key, item in artifacts.items():
        fields = _METADATA | {"type", "acquired", "parents", "object"}
        if not _identifier(key) or not isinstance(item, dict) or set(item) != fields:
            raise ValueError("Invalid artifact record.")
        if item["type"] not in _TYPES or any(
            not isinstance(item[k], str) or not item[k].strip() for k in _METADATA
        ):
            raise ValueError("Invalid artifact metadata.")
        if item["acquired"] is not None:
            _day(item["acquired"])
        parents = item["parents"]
        if (not isinstance(parents, list)
                or any(not _identifier(p) or p not in artifacts for p in parents)
                or len(set(parents)) != len(parents)):
            raise ValueError("Invalid parent artifacts.")
        graph.add(key, *parents)
        ref = item["object"]
        validate_ref(ref)
        if refs.setdefault(ref["sha256"], ref) != ref:
            raise ValueError("Conflicting sizes for one digest.")
    graph.prepare()  # Reject cyclic derivations.
    return refs


def validate(raw: bytes, objects: dict[str, bytes]) -> dict:
    """Rebuild from an export. Only the explicit local inventory travels with it."""
    catalog = decode_manifest(raw, "research")
    if set(catalog) != {"artifacts", "stores", "checks", "held"}:
        raise ValueError("Invalid catalog fields.")
    refs = _references(catalog["artifacts"])
    held = catalog["held"]
    if (not isinstance(held, list) or any(not isinstance(d, str) or d not in refs for d in held)
            or len(held) != len(set(held))):
        raise ValueError("Invalid local inventory.")
    stores = catalog["stores"]
    if not isinstance(stores, dict) or any(
        not _identifier(k) or v not in ("primary", "replica", "backup") for k, v in stores.items()
    ):
        raise ValueError("Invalid store.")
    if not isinstance(catalog["checks"], list):
        raise ValueError("Invalid check log.")
    last = {}
    for check in catalog["checks"]:
        fields = {"store", "sha256", "day", "method", "result"}
        if (not isinstance(check, dict) or set(check) != fields
                or not all(isinstance(v, str) for v in check.values())):
            raise ValueError("Invalid check.")
        store, digest, method = check["store"], check["sha256"], check["method"]
        if (store not in stores or digest not in refs
                or check["result"] not in _RESULTS.get(method, ())
                or (method == "independent-restore" and stores[store] != "backup")):
            raise ValueError("Inconsistent copy evidence.")
        day = _day(check["day"])
        if day < last.get((store, digest), date.min):
            raise ValueError("Checks for a copy must be chronological.")
        last[store, digest] = day
    verify_objects((refs[d] for d in held), objects)
    return catalog


def export(catalog: dict, objects: dict[str, bytes]) -> tuple[bytes, dict[str, bytes]]:
    """Verify the entire proposed local set before returning a portable copy."""
    raw = encode_manifest("research", catalog)
    copies = objects.copy()
    validate(raw, copies)
    return raw, copies


class CatalogView:
    """Supply the private bundle only to an authorized research reader."""

    def __init__(self, bundle: tuple[bytes, dict[str, bytes]] | None = None):
        self._bundle = bundle

    def inventory(self):
        return {} if self._bundle is None else validate(*self._bundle)["artifacts"]

    def retrieve(self, key: str) -> bytes:
        if self._bundle is not None:
            raw, objects = self._bundle
            copies = objects.copy()
            item = validate(raw, copies)["artifacts"].get(key)
            if item is not None and item["object"]["sha256"] in copies:
                return copies[item["object"]["sha256"]]
        raise FileNotFoundError("Artifact unavailable.")


def check_copy(catalog, key, store, day, data: bytes, *, independent_restore=False):
    """Record a readback. The operator must establish restore independence."""
    if type(independent_restore) is not bool:
        raise ValueError("Restore evidence needs a boolean assertion.")
    if store not in catalog["stores"]:
        raise ValueError("Unknown store.")
    _day(day)
    ref = catalog["artifacts"][key]["object"]
    method, success = "sha256", "verified"
    if independent_restore:
        if catalog["stores"][store] != "backup":
            raise ValueError("A replica cannot establish independent recovery.")
        method, success = "independent-restore", "restored-independently"
    result = success if object_ref(data) == ref else "corrupt"
    catalog["checks"].append(dict(store=store, sha256=ref["sha256"], day=day,
                                  method=method, result=result))


def _copy_report(checks, today, max_age_days):
    status = "unknown"
    present = verified = restored = None
    restore_valid = False
    for check in checks:
        day, result = check["day"], check["result"]
        if _day(day) > today:
            raise ValueError("Report date predates a check.")
        if result not in ("missing", "offline"):
            present = day
        if result in ("verified", "restored-independently"):
            verified = day
        if result == "restored-independently":
            restored = day
            restore_valid = True
        if result in ("missing", "corrupt", "failed"):
            restore_valid = False
        if result == "offline":
            status = "unknown"
        elif result == "failed":
            status = "check-failed"
        elif result in ("passed", "present"):
            # A listing can confirm presence, but cannot replace a stronger
            # result or refresh the date of a hash check or independent restore.
            if status in ("unknown", "missing"):
                status = "present"
        else:
            status = result
    if status in ("present", "verified", "restored-independently"):
        last = present if status == "present" else verified
        if (today - _day(last)).days > max_age_days:
            status = "stale"
    current = (restore_valid and status in ("verified", "restored-independently")
               and (today - _day(restored)).days <= max_age_days)
    return dict(status=status, last_present=present, last_verified=verified,
                last_independent_restore=restored, current_restore=current)


def report(catalog: dict, today: date, *, max_age_days: int) -> dict:
    """Summarize a validated catalog, keeping historical evidence after a failure."""
    if type(max_age_days) is not int or max_age_days < 0:
        raise ValueError("Choose a nonnegative maximum age.")
    history = {}
    for check in catalog["checks"]:
        history.setdefault((check["sha256"], check["store"]), []).append(check)
    held = set(catalog["held"])
    rows = {}
    for key, item in catalog["artifacts"].items():
        digest = item["object"]["sha256"]
        stores = {store: _copy_report(history.get((digest, store), []), today, max_age_days)
                  for store in catalog["stores"]}
        coverage = "held" if digest in held else "documented-only"
        if digest not in held and any((digest, s) in history for s in stores):
            coverage = "external-checks"
        rows[key] = dict(coverage=coverage, stores=stores, backup_gap=not any(
            copy["current_restore"] for copy in stores.values()
        ))
    return rows


def _zip(comment):
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        entry = ZipInfo("scene.txt")
        entry.create_system = 3  # Fixed Unix metadata, including on Windows.
        archive.writestr(entry, b"invented scene")
        archive.comment = comment
    return output.getvalue()


def example() -> tuple[bytes, dict[str, bytes]]:
    """Synthetic fixture including a different repack and two origins for one app."""
    stores = {"desk": "primary", "mirror": "replica", "vault": "backup"}
    catalog = dict(artifacts={}, stores=stores, checks=[], held=[])
    objects = {}

    def add(key, kind, name, data, *, local=True, parents=()):
        ref = object_ref(data)
        catalog["artifacts"][key] = dict(
            type=kind, origin=f"invented source {key}", acquired="2026-01-01" if local else None,
            filename=name, component=kind, build="demo-1", restrictions="research only",
            evidence="docs/artifact-catalog.md#synthetic-inventory",
            parents=list(parents), object=ref,
        )
        if local:
            objects[ref["sha256"]] = data
        return ref["sha256"]

    app = add("app", "application", "app.pkg", b"invented app")
    add("second-source", "application", "app.pkg", b"invented app")
    game = add("original", "game", "scenes.zip", _zip(b"original"))
    add("repack", "game", "scenes.zip", _zip(b""), parents=["original"])
    add("image", "firmware", "demo.bin", b"invented image")
    add("loader", "bootloader", "loader.bin", b"only in an inventory", local=False)
    notes = add("notes", "research", "research.txt", b"absent notes", local=False)
    catalog["held"] = sorted(objects)
    check_copy(catalog, "app", "desk", "2026-01-30", objects[app])
    check_copy(catalog, "app", "vault", "2026-01-31", objects[app], independent_restore=True)
    check_copy(catalog, "original", "mirror", "2026-01-01", objects[game])
    check_copy(catalog, "image", "vault", "2026-01-31", b"wrong bytes")
    catalog["checks"].extend([
        dict(store="desk", sha256=game, day="2026-01-31", method="listing", result="present"),
        dict(store="desk", sha256=notes, day="2026-01-31", method="listing", result="missing"),
    ])
    return export(catalog, objects)


if __name__ == "__main__":
    payload = validate(*example())
    print("Synthetic research inventory. All stores and restore claims are simulated.")
    for name, row in report(payload, date(2026, 1, 31), max_age_days=14).items():
        states = " ".join(f"{store}={copy['status']}" for store, copy in row["stores"].items())
        print(name, row["coverage"], states, "backup gap" if row["backup_gap"] else "restore checked")
