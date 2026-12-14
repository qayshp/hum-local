"""Read-only checks for the two inventoried HE1 ZIPs, without a brush or network."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile


INVENTORY = Path(__file__).resolve().parents[1] / "evidence" / "firmware-packages.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inspect_package(path, record):
    """Fail before opening an unrecognized ZIP. Offsets apply only to these two files."""
    require(path.stat().st_size == record["bytes"], "ZIP size differs")
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == record["sha256"], "ZIP digest differs")
    with ZipFile(BytesIO(raw)) as archive:
        expected = {entry["name"]: entry for entry in record["entries"]}
        require(sorted(archive.namelist()) == sorted(expected), "unexpected ZIP members")
        for name, entry in expected.items():
            require(archive.getinfo(name).file_size == entry["bytes"], "member size differs")
            require(sha256(archive.read(name)).hexdigest() == entry["sha256"], "member digest differs")
        manifest = json.loads(archive.read("manifest.json"))["manifest"]
        require(manifest == {record["manifest_role"]: {"bin_file": "encrypted.bin",
                                                        "dat_file": "encrypted.dat"}}, "manifest differs")
        dat = archive.read("encrypted.dat")
        image = archive.read("encrypted.bin")

    # Packet.signed_command.command.init occupies bytes [9, 105).
    require(len(dat) == 173 and dat[:9] == bytes.fromhex("12aa010a6408011260")
            and dat[105:109] == bytes.fromhex("10001a40"), "unexpected signed wrapper")
    init, signature = dat[9:105], dat[109:]
    require(init[21:27] == bytes.fromhex("422408031220")
            and init[27:59] == sha256(image).digest()[::-1], "image digest mismatch")
    require(init[61:65] == bytes.fromhex("521b0a07") and init[72:74] == bytes.fromhex("1210")
            and init[90:] == bytes.fromhex("5a0408011200"), "unexpected extension layout")
    return init, signature


def verify_pair(packets, expected_fingerprint):
    """Cross-check the signer inferred from the packages, without assigning trust."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    from ecdsa import NIST256p, VerifyingKey
    from ecdsa.util import sigdecode_string

    require(len(packets) == 2 and packets[0][0] != packets[1][0], "need two different messages")
    candidates = []
    checks = []
    for message, signature in packets:
        # Nordic stores the two signature integers separately in little-endian order.
        rs = signature[:32][::-1] + signature[32:][::-1]
        points = VerifyingKey.from_public_key_recovery(
            rs, message, curve=NIST256p, hashfunc=sha256, sigdecode=sigdecode_string)
        candidates.append({key.to_string("uncompressed") for key in points})
        checks.append((message, utils.encode_dss_signature(*sigdecode_string(rs, NIST256p.order))))

    common = candidates[0] & candidates[1]
    require(len(common) == 1, "expected one common verification point")
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), common.pop())
    der = public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    require(sha256(der).hexdigest() == expected_fingerprint, "verification key fingerprint differs")
    for message, signature in checks:
        public.verify(signature, message, ec.ECDSA(hashes.SHA256()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="private directory containing both inventoried ZIP files")
    parser.add_argument("--signatures", action="store_true", help="requires ecdsa and cryptography")
    args = parser.parse_args()
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    try:
        packets = [inspect_package(args.folder / item["file"], item) for item in inventory["files"]]
        require(len(packets) == 2, "expected two packages")
        require(all(packets[0][0][start:end] != packets[1][0][start:end]
                    for start, end in ((65, 72), (74, 90))), "expected distinct field 10 values")
        print("Both ZIPs, all six members, manifest roles, embedded digests and field layouts match.")
        if args.signatures:
            verify_pair(packets, inventory["offline_review"]["signature_check"]["candidate_spki_der_sha256"])
            print("Both signatures verify with the recorded candidate. Publisher identity remains unknown.")
    except ImportError:
        parser.error("Install the optional signature dependencies or omit --signatures.")
    except (OSError, BadZipFile):
        parser.error("Cannot read the two local ZIPs. Check the directory and inventory.")
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
