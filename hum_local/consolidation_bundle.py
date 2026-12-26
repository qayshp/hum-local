"""Portable, unencrypted consolidated history. Never extract ZIP paths to disk."""

from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import stat
import struct
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_STORED, ZipFile, ZipInfo

from .shared_manifest import (
    decode_manifest, encode_manifest, object_ref, validate_ref, verify_objects,
)


MAX_OBJECTS = 10_000
MAX_MANIFEST_BYTES = 32 * 1024**2
MAX_OBJECT_BYTES = 128 * 1024**2
MAX_TOTAL_BYTES = 256 * 1024**2
_MANIFEST = "manifest.json"
_FOOTER = struct.Struct("<4s4H2LH")  # Single-disk ZIP, no ZIP64 or comment.
# The offset and directory limits in _preflight each allow 256 bytes per entry.
MAX_BUNDLE_BYTES = MAX_TOTAL_BYTES + 512 * (MAX_OBJECTS + 1) + _FOOTER.size


def _name(digest):
    return f"objects/sha256/{digest[:2]}/{digest}"


def _check_sizes(sizes):
    if _MANIFEST not in sizes or len(sizes) > MAX_OBJECTS + 1:
        raise ValueError("Missing manifest or too many objects")
    if (sizes[_MANIFEST] > MAX_MANIFEST_BYTES or sum(sizes.values()) > MAX_TOTAL_BYTES
            or any(size > MAX_OBJECT_BYTES for name, size in sizes.items() if name != _MANIFEST)):
        raise ValueError("Consolidated archive exceeds size limits")


def checked_manifest(payload: dict, objects: dict[str, bytes]) -> bytes:
    """Check exportability before allowing a database change to commit."""
    if type(payload) is not dict or type(objects) is not dict or len(objects) > MAX_OBJECTS:
        raise ValueError("Invalid consolidated state or object inventory")
    refs = []
    for digest, data in objects.items():
        ref = object_ref(data)
        if type(digest) is not str or digest != ref["sha256"]:
            raise ValueError("Object digest mismatch")
        refs.append(ref)
    refs.sort(key=lambda ref: ref["sha256"])
    try:
        manifest = encode_manifest("consolidated", {"state": payload, "objects": refs})
    except RecursionError as exc:
        raise ValueError("Collection nesting too deep") from exc
    _check_sizes({_MANIFEST: len(manifest),
                  **{_name(ref["sha256"]): ref["size"] for ref in refs}})
    return manifest


def _write(stream, payload, objects):
    manifest = checked_manifest(payload, objects)
    members = {_MANIFEST: manifest}
    members.update((_name(key), objects[key]) for key in sorted(objects))
    with ZipFile(stream, "w", allowZip64=False) as archive:
        for name, data in members.items():
            info = ZipInfo(name)  # Fixed timestamp and stored bytes.
            info.create_system = 3  # Same Unix metadata on Windows.
            info.external_attr = (stat.S_IFREG | 0o600) << 16
            archive.writestr(info, data)


def bundle_bytes(payload: dict, objects: dict[str, bytes]) -> bytes:
    """Generate the same portable file in memory for encryption."""
    with BytesIO() as stream:
        _write(stream, payload, objects)
        return stream.getvalue()


def publish_new(staged: Path, destination: Path) -> None:
    """Publish a closed file on the same filesystem without replacing another."""
    if os.name == "nt":
        staged.rename(destination)  # Windows rejects an existing destination.
    else:
        os.link(staged, destination)


@contextmanager
def new_output(destination: Path):
    """Stage privately, then publish only a complete new output."""
    temporary = NamedTemporaryFile(dir=destination.parent, prefix=".hum-export-", delete=False)
    staged = Path(temporary.name)
    try:
        with temporary:
            yield temporary
            temporary.flush()
            os.fsync(temporary.fileno())
        publish_new(staged, destination)
    finally:
        staged.unlink(missing_ok=True)


def write_bundle(destination: Path, payload: dict, objects: dict[str, bytes]) -> None:
    """Publish a complete new file in the caller's private folder, without replacing one."""
    with new_output(destination) as stream:
        _write(stream, payload, objects)


def _preflight(stream):
    # ZipFile reads the entire directory before exposing its members. Bound it first.
    size = stream.seek(0, os.SEEK_END)
    if size < _FOOTER.size + 20:
        raise ValueError("Truncated consolidated archive")
    stream.seek(-_FOOTER.size - 20, os.SEEK_END)
    locator = stream.read(20)
    magic, disk, start, entries, count, length, offset, comment = _FOOTER.unpack(
        stream.read(_FOOTER.size))
    if (magic != b"PK\x05\x06" or locator.startswith(b"PK\x06\x07")
            or disk or start or comment or entries != count or not 1 <= count <= MAX_OBJECTS + 1
            or length > 256 * count or offset > MAX_TOTAL_BYTES + 256 * count
            or offset + length + _FOOTER.size != size):
        raise ValueError("Unsupported or oversized ZIP directory")
    return count


def _read(archive, count):
    members = archive.infolist()
    sizes = {}
    for info in members:
        if (info.filename != info.orig_filename or info.filename in sizes
                or info.compress_type != ZIP_STORED or info.compress_size != info.file_size
                or info.flag_bits or info.extra or info.comment
                or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)):
            raise ValueError("Duplicate or unsupported ZIP member")
        sizes[info.filename] = info.file_size
    if len(sizes) != count:
        raise ValueError("Inconsistent ZIP directory")
    _check_sizes(sizes)
    doc = decode_manifest(archive.read(_MANIFEST), "consolidated")
    if (set(doc) != {"objects", "state"} or type(doc["state"]) is not dict
            or type(doc["objects"]) is not list or len(doc["objects"]) + 1 != count):
        raise ValueError("Invalid consolidated manifest")
    expected = {_MANIFEST: sizes[_MANIFEST]}
    for ref in doc["objects"]:
        validate_ref(ref)
        expected[_name(ref["sha256"])] = ref["size"]
    if sizes != expected:
        raise ValueError("Unexpected object names or lengths")
    objects = {ref["sha256"]: archive.read(_name(ref["sha256"])) for ref in doc["objects"]}
    verify_objects(doc["objects"], objects)
    return doc["state"], objects


def _read_stream(stream):
    try:
        count = _preflight(stream)
        with ZipFile(stream) as archive:
            return _read(archive, count)
    except (BadZipFile, EOFError, NotImplementedError, struct.error) as exc:
        raise ValueError("Corrupt or unsupported consolidated archive") from exc


def read_bundle_bytes(raw: bytes) -> tuple[dict, dict[str, bytes]]:
    """Use the same ZIP and object checks for an in-memory archive."""
    with BytesIO(raw) as stream:
        return _read_stream(stream)


def read_bundle(source: Path) -> tuple[dict, dict[str, bytes]]:
    """Verify archive integrity before passing state to the database validator."""
    with source.open("rb") as stream:
        return _read_stream(stream)
