"""Give selected age archives a new independent recipient without exporting the old identity."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

if __package__:
    from .research_backup import age_output, encrypt, mac_identity, plain_file, private_path
    from .research_copies import check
    from .research_inventory import _directory
else:
    from research_backup import age_output, encrypt, mac_identity, plain_file, private_path
    from research_copies import check
    from research_inventory import _directory


def _stream(source, public, output, identity):
    # The original plaintext passes between the two age processes only.
    with output.open("xb") as dest, subprocess.Popen(
        ["age", "-d", "-i", "-", str(plain_file(source))],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as reader:
        with reader.stdout:
            with reader.stdin:
                reader.stdin.write(identity)
            writer = subprocess.run(
                ["age", "-R", str(public)], stdin=reader.stdout, stdout=dest,
                stderr=subprocess.DEVNULL,
            )
        if reader.wait() or writer.returncode:
            raise ValueError("incomplete decryption or encryption")
        dest.flush()
        os.fsync(dest.fileno())


def renew(receipt, source, recipient, destination, identity):
    """Publish a new, separate encrypted set. A restore must still be checked."""
    source, destination = private_path(source), private_path(destination)
    _directory(destination.parent)
    if os.path.lexists(destination):
        raise FileExistsError("destination exists")
    public = plain_file(private_path(recipient)).read_bytes().strip()
    if not re.fullmatch(rb"age1[a-z0-9]+", public):
        raise ValueError("one native age recipient required")
    with TemporaryDirectory(dir=destination.parent) as tmp:
        scratch = Path(tmp)
        public_file = scratch / "recipient"
        public_file.write_bytes(public + b"\n")
        original = scratch / "source.json"
        original.write_bytes(plain_file(private_path(receipt)).read_bytes())
        totals = check(original, source)
        staged = scratch / "new"
        ciphertext = staged / "ciphertext"
        ciphertext.mkdir(parents=True, mode=0o700)
        rows = []
        for row in json.loads(original.read_text(encoding="utf-8")):
            name = row["name"]
            path = ciphertext / name
            _stream(source / name, public_file, path, identity)
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            rows.append(dict(name=name, bytes=path.stat().st_size, sha256=digest))
        new_receipt = staged / "receipt.json"
        new_receipt.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        check(new_receipt, ciphertext)
        # Verify the original set is still the generation we intended to read.
        check(original, source)
        if os.path.lexists(destination):
            raise FileExistsError("destination exists")
        staged.rename(destination)
    return totals


def trial(recipient, destination):
    """Exercise renewal on a disposable origin. Only the new recipient can open the result."""
    destination = private_path(destination)
    _directory(destination.parent)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        root = Path(tmp)
        payload = bytes(range(256))
        sample = root / "sample.bin"
        sample.write_bytes(payload)
        selection = [(sample.name, sample, hashlib.sha256(payload).hexdigest(), len(payload))]
        identity = age_output(["age-keygen"])
        archive = root / "trial.tar.age"
        encrypt(selection, archive, identity)
        receipt = root / "receipt.json"
        receipt.write_text(json.dumps([dict(
            name=archive.name, bytes=archive.stat().st_size,
            sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        )]), encoding="utf-8")
        renew(receipt, root, recipient, destination, identity)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if sys.version_info < (3, 11):
        parser.error("use Python 3.11 or later")
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--recipient", type=Path, required=True, help="verified public age recipient file")
    parser.add_argument("--destination", type=Path, required=True, help="new private directory")
    key = parser.add_mutually_exclusive_group(required=True)
    key.add_argument("--keychain", help="existing Hum Local research key label on Mac")
    key.add_argument("--identity", type=Path, help="existing separately held native identity file")
    key.add_argument("--trial", action="store_true", help="use a disposable key and 256 generated bytes")
    args = parser.parse_args()
    if args.trial:
        if args.source or args.receipt:
            parser.error("--trial takes no source or receipt")
    elif not args.source or not args.receipt:
        parser.error("provide both --source and --receipt for existing archives")
    os.umask(0o077)
    try:
        if args.trial:
            trial(args.recipient, args.destination)
            print("Created trial.tar.age. Verify one file of 256 bytes with the recovery identity.")
            return
        identity = (mac_identity(args.keychain) if args.keychain
                    else plain_file(private_path(args.identity)).read_bytes())
        count, size = renew(args.receipt, args.source, args.recipient, args.destination, identity)
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        sys.exit("Renewal failed. Check the trusted receipt, recipient, identity, space and paths privately.")
    print(f"Re-encrypted {count} archives from {size} input bytes. Verify a separate restore before use.")


if __name__ == "__main__":
    main()
