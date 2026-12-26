"""Small, synthetic, same-host rehearsal. No live stores, credentials or enrollment."""

import argparse
from base64 import b64decode, b64encode
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from . import artifact_catalog, shared_history
from .shared_manifest import decode_manifest, encode_manifest, object_ref


COLLECTIONS = {"family": shared_history, "research": artifact_catalog}


def _readers(values: list) -> frozenset[str]:
    if (type(values) is not list
            or any(type(value) is not str or not value.strip() for value in values)
            or len(values) != len(set(values))):
        raise ValueError("Expected distinct reader IDs")
    return frozenset(values)


@dataclass(frozen=True)
class Restored:
    kind: str
    manifest: bytes
    objects: dict[str, bytes]
    previous_readers: frozenset[str]

    def eligible(self, current: dict[str, set[str]] | None) -> frozenset[str]:
        """Model the review step only. Historical grants cannot enable access."""
        readers = current.get(self.kind) if type(current) is dict else None
        if type(readers) is not set or any(type(r) is not str or not r.strip() for r in readers):
            return frozenset()
        return self.previous_readers.intersection(readers)


def seal(kind: str, manifest: bytes, objects: dict[str, bytes],
         readers: list[str], key: bytes) -> bytes:
    """Take one consistent in-memory generation. The key stays with the caller."""
    from cryptography.fernet import Fernet

    if kind not in COLLECTIONS:
        raise ValueError("Unknown collection")
    # Copy the index before validation. Manifest and object values are immutable.
    files = objects.copy()
    COLLECTIONS[kind].validate(manifest, files)
    envelope = encode_manifest(kind, {
        "snapshot_version": 1,
        "manifest": manifest.decode("utf-8"),
        "objects": {digest: b64encode(data).decode("ascii") for digest, data in files.items()},
        "previous_readers": sorted(_readers(readers)),
    })
    return Fernet(key).encrypt(envelope)


def unseal(kind: str, token: bytes, key: bytes) -> Restored:
    """Authenticate and check the whole selected collection before returning data."""
    from cryptography.fernet import Fernet, InvalidToken

    if kind not in COLLECTIONS:
        raise ValueError("Unknown collection")
    try:
        envelope = decode_manifest(Fernet(key).decrypt(token), kind)
    except InvalidToken as exc:
        raise ValueError("Snapshot authentication failed") from exc
    if (set(envelope) != {"snapshot_version", "manifest", "objects", "previous_readers"}
            or type(envelope["snapshot_version"]) is not int
            or envelope["snapshot_version"] != 1
            or type(envelope["manifest"]) is not str
            or type(envelope["objects"]) is not dict
            or any(type(value) is not str for value in envelope["objects"].values())):
        raise ValueError("Unexpected snapshot layout")
    readers = _readers(envelope["previous_readers"])
    manifest = envelope["manifest"].encode("utf-8")
    files = {digest: b64decode(value, validate=True)
             for digest, value in envelope["objects"].items()}
    COLLECTIONS[kind].validate(manifest, files)
    return Restored(kind, manifest, files, readers)


def _empty_example(kind: str, raw: bytes) -> bytes:
    """Model an accidental deletion propagating before the next backup."""
    payload = decode_manifest(raw, kind)
    if kind == "family":
        return encode_manifest(kind, {table: [] for table in payload})
    return encode_manifest(kind, dict(stores=payload["stores"], artifacts={}, checks=[], held=[]))


def rehearse(kind: str) -> str:
    """Drop the source, then restore only from the older encrypted generation."""
    from cryptography.fernet import Fernet

    module = COLLECTIONS[kind]
    key = Fernet.generate_key()
    retained = f"{kind}-reader"
    revoked = f"{kind}-former-reader"
    with TemporaryDirectory(prefix="hum-synthetic-") as temp:
        root = Path(temp)
        first = root / "first.snapshot"
        latest = root / "second.snapshot"
        raw, objects = module.example()
        expected = object_ref(raw)
        inventory = {digest: len(data) for digest, data in objects.items()}
        first.write_bytes(seal(kind, raw, objects, [retained, revoked], key))
        latest.write_bytes(seal(kind, _empty_example(kind, raw), {}, [retained], key))
        del raw, objects
        current = {kind: {retained}}
        after = unseal(kind, latest.read_bytes(), key)
        cleared = module.validate(after.manifest, after.objects)
        if (after.objects or after.previous_readers != {retained}
                or any(rows for table, rows in cleared.items() if table != "stores")):
            raise ValueError("Second generation lost a deletion or permission change")
        old = unseal(kind, first.read_bytes(), key)
        if (old.previous_readers != {retained, revoked} or old.eligible(None)
                or old.eligible(current) != {retained}):
            raise ValueError("Historical access was not isolated")

        # Materialize an isolated portable export and verify what was read back.
        # Only validated digests become file names. No user paths are accepted.
        with TemporaryDirectory(prefix="hum-restored-") as dest:
            output = Path(dest)
            manifest_file = output / "manifest.json"
            manifest_file.write_bytes(old.manifest)
            for digest, data in old.objects.items():
                directory = output / "objects" / "sha256" / digest[:2]
                directory.mkdir(parents=True, exist_ok=True)
                (directory / digest).write_bytes(data)
            restored = manifest_file.read_bytes()
            originals = {h: (output / "objects" / "sha256" / h[:2] / h).read_bytes()
                         for h in inventory}
            if (object_ref(restored) != expected
                    or {h: len(data) for h, data in originals.items()} != inventory):
                raise ValueError("Restored inventory differs from source")
            payload = module.validate(restored, originals)
            field = "sessions" if kind == "family" else "artifacts"
            return (f"{kind}: {len(payload[field])} {field}, {len(originals)} objects. "
                    "First of two generations verified. Revoked reader excluded.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=COLLECTIONS, help="Rehearse just this collection")
    args = parser.parse_args()
    try:
        for kind in ([args.only] if args.only else COLLECTIONS):
            print(rehearse(kind))
    except ModuleNotFoundError as exc:
        if exc.name != "cryptography":
            raise
        parser.error("Install the recovery-drill extra to run this rehearsal")
    print("Synthetic same-host rehearsal only. Temporary files and keys are not retained.")


if __name__ == "__main__":
    main()
