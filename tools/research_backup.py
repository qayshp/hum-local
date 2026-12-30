"""Create or verify an explicitly selected private research backup with age."""
import argparse
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

MANIFEST = "research-manifest.json"
LIMIT = 16 * 1024 * 1024
SERVICE = b"Hum Local Research Backup (age)"
ROOT = Path(__file__).resolve().parents[1]


def validate_name(name):
    if not isinstance(name, str) or not name or len(name) > 700 or name.casefold() == MANIFEST:
        raise ValueError("invalid archive name")
    for part in name.split("/"):
        if (not re.fullmatch(r"[A-Za-z0-9._ -]{1,200}", part)
                or part.endswith((" ", ".")) or part.startswith(" ")
                or re.fullmatch(r"(?i:con|prn|aux|nul|com\d|lpt\d)", part.split(".")[0].rstrip())):
            raise ValueError("unsafe file name")


def validate_records(records):
    if not isinstance(records, list) or not records:
        raise ValueError("empty or invalid selection")
    seen = set()
    for row in records:
        if not isinstance(row, dict) or set(row) != {"name", "sha256", "bytes"}:
            raise ValueError("invalid record")
        name = row["name"]
        validate_name(name)
        if (name.lower() in seen or type(row["bytes"]) is not int or row["bytes"] < 0
                or not isinstance(row["sha256"], str) or not re.fullmatch("[0-9a-f]{64}", row["sha256"])):
            raise ValueError("invalid size, hash or duplicate path")
        seen.add(name.lower())
    for name in seen:
        if any(str(p).replace("\\", "/") in seen for p in Path(name).parents):
            raise ValueError("file used as directory")


def member(name, size):
    info = tarfile.TarInfo(name)
    info.mode, info.size = 0o600, size
    return info


class HashReader:
    def __init__(self, source):
        self.source = source
        self.digest = hashlib.sha256()

    def read(self, count):
        block = self.source.read(count)
        self.digest.update(block)
        return block


def plain_file(path):
    # Reject indirect paths, including Windows directory junctions.
    path = Path(path).absolute()
    for part in [path, *path.parents]:
        st = part.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("indirect path")
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("not a regular file")
    return path


def write_archive(output, selection):
    records = [dict(name=name, sha256=digest, bytes=size) for name, _, digest, size in selection]
    validate_records(records)
    data = json.dumps(dict(version=1, files=records), separators=(",", ":")).encode()
    if len(data) > LIMIT:
        raise ValueError("manifest too large")
    with tarfile.open(fileobj=output, mode="w|", bufsize=1024 * 1024) as archive:
        archive.addfile(member(MANIFEST, len(data)), io.BytesIO(data))
        for name, path, digest, size in selection:
            with plain_file(path).open("rb") as stream:
                if os.fstat(stream.fileno()).st_size != size:
                    raise ValueError("size mismatch")
                reader = HashReader(stream)
                archive.addfile(member(name, size), reader)
                if reader.digest.hexdigest() != digest or stream.read(1):
                    raise ValueError("source changed or incorrect digest")


def _extract(stream, folder):
    with tarfile.open(fileobj=stream, mode="r|", bufsize=1024 * 1024) as archive:
        first = archive.next()
        if (not first or first.name != MANIFEST or first.type != tarfile.REGTYPE
                or first.sparse is not None or not 0 < first.size <= LIMIT):
            raise ValueError("missing manifest")
        with archive.extractfile(first) as data:
            manifest = json.load(data)
        if not isinstance(manifest, dict) or manifest.get("version") != 1:
            raise ValueError("unknown version")
        records = manifest.get("files")
        validate_records(records)
        total = 0
        for row in records:
            info = archive.next()
            if (not info or info.name != row["name"] or info.type != tarfile.REGTYPE
                    or info.sparse is not None or info.size != row["bytes"]):
                raise ValueError("wrong file, type or length")
            path = folder / info.name
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with archive.extractfile(info) as data, path.open("xb") as dest:
                shutil.copyfileobj(data, dest, 1024 * 1024)
            with path.open("rb") as restored:
                if (path.stat().st_size != info.size
                        or hashlib.file_digest(restored, "sha256").hexdigest() != row["sha256"]):
                    raise ValueError("incorrect restored file")
            total += info.size
        if archive.next() is not None:
            raise ValueError("extra file")
        # Drain the padding and force age to authenticate the entire input.
        while block := archive.fileobj.read(1024 * 1024):
            if block.strip(b"\0"):
                raise ValueError("unexpected trailing data")
        return len(records), total


def read_archive(stream, target):
    if os.path.lexists(target):
        raise FileExistsError("destination exists")
    with TemporaryDirectory(dir=target.parent) as tmp:
        staging = Path(tmp) / "contents"
        staging.mkdir(mode=0o700)
        try:
            result = _extract(stream, staging)
        except (tarfile.TarError, EOFError) as exc:
            raise ValueError("invalid archive") from exc
        if os.path.lexists(target):
            raise FileExistsError("destination exists")
        staging.rename(target)
    return result


def age_output(args, data=None):
    return subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout


def mac_identity(label, create=False):
    """Use a dedicated generic-password item in the default user keychain."""
    if sys.platform != "darwin" or not re.fullmatch("[a-zA-Z0-9_-]{1,64}", label):
        raise ValueError("invalid Keychain label or platform")
    security = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
    account = label.encode()
    args = (None, len(SERVICE), SERVICE, len(account), account)
    if create:
        generated = age_output(["age-keygen"])
        secret, = [line for line in generated.splitlines() if line.startswith(b"AGE-SECRET-KEY-")]
        if security.SecKeychainAddGenericPassword(*args, len(secret), secret, None):
            raise ValueError("cannot add Keychain entry")
    length, data = ctypes.c_uint32(), ctypes.c_void_p()
    if security.SecKeychainFindGenericPassword(*args, ctypes.byref(length), ctypes.byref(data), None):
        raise ValueError("cannot read Keychain entry")
    try:
        key = ctypes.string_at(data, length.value)
    finally:
        security.SecKeychainItemFreeContent(None, data)
    if not key.startswith(b"AGE-SECRET-KEY-") or (create and key != secret):
        raise ValueError("invalid Keychain entry")
    return key + b"\n"


def encrypt(selection, output, identity):
    if os.path.lexists(output):
        raise FileExistsError("output exists")
    recipient = age_output(["age-keygen", "-y"], identity)
    with TemporaryDirectory(dir=output.parent) as tmp:
        public = Path(tmp) / "recipient"
        public.write_bytes(recipient)
        temp = Path(tmp) / "ciphertext"
        with temp.open("xb") as dest, subprocess.Popen(
            ["age", "-R", str(public)], stdin=subprocess.PIPE, stdout=dest, stderr=subprocess.DEVNULL
        ) as proc:
            with proc.stdin as stream:
                write_archive(stream, selection)
            if proc.wait():
                raise ValueError("age failed")
            dest.flush()
            os.fsync(dest.fileno())
        # An exclusive hard link prevents replacing an existing generation.
        os.link(temp, output)


def check_selection(folder, selection):
    """Check a newly restored tree against the independent, private source list."""
    validate_records([dict(name=n, sha256=h, bytes=s) for n, _, h, s in selection])
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    if actual != {name for name, *_ in selection}:
        raise ValueError("selection mismatch")
    for name, _, digest, size in selection:
        path = folder / name
        with plain_file(path).open("rb") as stream:
            if path.stat().st_size != size or hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("independent digest mismatch")


def decrypt(archive, target, identity, selection=None):
    if os.path.lexists(target):
        raise FileExistsError("destination exists")
    with TemporaryDirectory(dir=target.parent) as tmp:
        staging = Path(tmp) / "verified"
        with subprocess.Popen(
            ["age", "-d", "-i", "-", str(plain_file(archive))],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ) as proc:
            with proc.stdin:
                proc.stdin.write(identity)
            with proc.stdout:
                result = read_archive(proc.stdout, staging)
            if proc.wait():
                raise ValueError("age authentication failed")
        if selection is not None:
            check_selection(staging, selection)
        if os.path.lexists(target):
            raise FileExistsError("destination exists")
        staging.rename(target)
    return result


def private_path(name):
    path = Path(name).expanduser().absolute()
    if path.resolve().is_relative_to(ROOT):
        raise ValueError("keep private files outside the checkout")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if sys.version_info < (3, 11):
        parser.error("use Python 3.11 or later")
    parser.add_argument("action", choices=("enroll", "create", "restore", "verify"))
    key = parser.add_mutually_exclusive_group(required=True)
    key.add_argument("--keychain", help="Mac Keychain item label")
    key.add_argument("--identity", type=private_path, help="existing, separately stored age identity file")
    parser.add_argument("--selection", type=private_path)
    parser.add_argument("--archive", type=private_path)
    parser.add_argument("--destination", type=private_path)
    parser.add_argument("--scratch", type=private_path, help="private local parent for verify only")
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "enroll":
        if not args.keychain or args.archive or args.selection or args.destination or args.scratch:
            parser.error("enroll requires only --keychain LABEL")
        mac_identity(args.keychain, create=True)
        print("New Keychain item confirmed.")
        return
    if (not args.archive or (args.action == "create" and not args.selection)
            or (args.action == "restore") != bool(args.destination)
            or (args.action == "verify") != bool(args.scratch)):
        parser.error("use --archive, --selection for create, --destination for restore, --scratch for verify")
    selection = None
    if args.selection:
        records = json.loads(plain_file(args.selection).read_text(encoding="utf-8"))
        selection = [(r["name"], r["source"], r["sha256"], r["bytes"]) for r in records]
    if args.action == "create":
        selection = [(n, private_path(p), h, s) for n, p, h, s in selection]
        if args.identity and any(os.path.samefile(args.identity, p) for _, p, _, _ in selection):
            raise ValueError("identity is part of the selection")
    identity = mac_identity(args.keychain) if args.keychain else plain_file(args.identity).read_bytes()
    if args.action == "create":
        encrypt(selection, args.archive, identity)
        print("Created encrypted file. Restore verification still required.")
        return
    if args.action == "verify":
        with TemporaryDirectory(dir=args.scratch.resolve(strict=True)) as tmp:
            result = decrypt(args.archive, Path(tmp) / "restored", identity, selection)
    else:
        result = decrypt(args.archive, args.destination, identity, selection)
    print(f"Verified {result[0]} files and {result[1]} bytes.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, tarfile.TarError):
        sys.exit("Research backup failed. Check inputs, space, key access, age and fresh destinations privately.")
