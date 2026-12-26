"""Verify the HE1 pair and optionally compare the archived Connect M1 ZIP offline."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile


INVENTORY = Path(__file__).resolve().parents[1] / "evidence" / "firmware-packages.json"
M1_INVENTORY = INVENTORY.with_name("firmware-kltb003.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_members(path, record, stem):
    """Check the whole ZIP against the inventory before reading members into memory."""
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
        require(manifest == {record["manifest_role"]: {"bin_file": stem + ".bin",
                                                        "dat_file": stem + ".dat"}}, "manifest differs")
        return archive.read(stem + ".dat"), archive.read(stem + ".bin")


def inspect_package(path, record):
    """Offsets apply only to the two HE1 packages."""
    dat, image = read_members(path, record, "encrypted")

    # Packet.signed_command.command.init occupies bytes [9, 105).
    require(len(dat) == 173 and dat[:9] == bytes.fromhex("12aa010a6408011260")
            and dat[105:109] == bytes.fromhex("10001a40"), "unexpected signed wrapper")
    init, signature = dat[9:105], dat[109:]
    require(init[21:27] == bytes.fromhex("422408031220")
            and init[27:59] == sha256(image).digest()[::-1], "image digest mismatch")
    require(init[61:65] == bytes.fromhex("521b0a07") and init[72:74] == bytes.fromhex("1210")
            and init[90:] == bytes.fromhex("5a0408011200"), "unexpected extension layout")
    return init, signature


def inspect_m1(path, record):
    """Check the archived M1 application's shorter signed message and embedded label."""
    dat, image = read_members(path, record, "app_gru")
    require(len(dat) == 137 and dat[:9] == bytes.fromhex("1286010a400801123c")
            and dat[69:73] == bytes.fromhex("10001a40"), "unexpected M1 signed wrapper")
    init = dat[9:69]
    require(init[20:26] == bytes.fromhex("422408031220") and init[58:] == bytes.fromhex("4800")
            and init[26:58] == sha256(image).digest()[::-1], "M1 image digest or layout differs")
    require(image.startswith(b"Connect_M1\0", record["image"]["model_string_offset"]),
            "M1 model label differs")
    return init, dat[73:]


def verify_pair(packets, expected_fingerprint, *, comparison=None):
    """Select the public point from the HE1 pair alone, then test any third signature."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    from ecdsa import NIST256p, VerifyingKey
    from ecdsa.util import sigdecode_string

    require(len(packets) == 2 and packets[0][0] != packets[1][0], "need two different messages")
    candidates = []
    for message, signature in packets:
        # Nordic stores the two signature integers separately in little-endian order.
        rs = signature[:32][::-1] + signature[32:][::-1]
        points = VerifyingKey.from_public_key_recovery(
            rs, message, curve=NIST256p, hashfunc=sha256, sigdecode=sigdecode_string)
        candidates.append({key.to_string("uncompressed") for key in points})

    common = candidates[0] & candidates[1]
    require(len(common) == 1, "expected one common verification point")
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), common.pop())
    der = public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    require(sha256(der).hexdigest() == expected_fingerprint, "verification key fingerprint differs")
    checks = list(packets)
    if comparison is not None:
        checks.append(comparison)
    for message, signature in checks:
        r = int.from_bytes(signature[:32], "little")
        s = int.from_bytes(signature[32:], "little")
        try:
            public.verify(utils.encode_dss_signature(r, s), message, ec.ECDSA(hashes.SHA256()))
        except InvalidSignature as error:
            raise ValueError("descriptor signature does not verify with the HE1 candidate") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="private directory containing both inventoried ZIP files")
    parser.add_argument("--signatures", action="store_true", help="requires ecdsa and cryptography")
    parser.add_argument("--compare-m1", type=Path, metavar="ZIP", help="local Connect M1 0.11.1 file")
    args = parser.parse_args()
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    try:
        packets = [inspect_package(args.folder / item["file"], item) for item in inventory["files"]]
        require(len(packets) == 2, "expected two packages")
        require(all(packets[0][0][start:end] != packets[1][0][start:end]
                    for start, end in ((65, 72), (74, 90))), "expected distinct field 10 values")
        print("Both ZIPs, all six members, manifest roles, embedded digests and field layouts match.")
        comparison = None
        if args.compare_m1 is not None:
            m1 = json.loads(M1_INVENTORY.read_text(encoding="utf-8"))
            comparison = inspect_m1(args.compare_m1, m1["package"])
            print("M1 ZIP, members, manifest, image digest and model label match.")
        if args.signatures:
            fingerprint = inventory["offline_review"]["signature_check"]["candidate_spki_der_sha256"]
            verify_pair(packets, fingerprint, comparison=comparison)
            count = "Both" if comparison is None else "All three"
            print(f"{count} signatures verify with the HE1 candidate. Publisher identity remains unknown.")
    except ImportError:
        parser.error("Install the optional signature dependencies or omit --signatures.")
    except (OSError, BadZipFile):
        parser.error("Cannot read a local ZIP or inventory. Check the supplied paths.")
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
