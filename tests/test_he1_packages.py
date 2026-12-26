from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from zipfile import ZipFile

from tools.verify_he1_packages import INVENTORY, M1_INVENTORY, inspect_m1, inspect_package, verify_pair


def make_example(path, *, wrong_digest=False, m1=False):
    image = b"synthetic payload" + (b"Connect_M1\0" if m1 else b"")
    digest = sha256(image).digest()[::-1] if not wrong_digest else bytes(32)
    init = (bytes(21) + bytes.fromhex("422408031220") + digest + bytes(2)
            + bytes.fromhex("521b0a07") + bytes(7) + bytes.fromhex("1210") + bytes(16)
            + bytes.fromhex("5a0408011200"))
    header = bytes.fromhex("12aa010a6408011260")
    stem = "encrypted"
    if m1:
        stem = "app_gru"
        init = bytes(20) + bytes.fromhex("422408031220") + digest + bytes.fromhex("4800")
        header = bytes.fromhex("1286010a400801123c")
    manifest = {"application": {"bin_file": stem + ".bin", "dat_file": stem + ".dat"}}
    members = {
        "manifest.json": json.dumps({"manifest": manifest}).encode(),
        stem + ".bin": image,
        stem + ".dat": header + init + bytes.fromhex("10001a40") + bytes(64),
    }
    with ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return {"bytes": path.stat().st_size, "sha256": sha256(path.read_bytes()).hexdigest(),
            "manifest_role": "application", "image": {"model_string_offset": len(b"synthetic payload")},
            "entries": [{"name": name, "bytes": len(data), "sha256": sha256(data).hexdigest()}
                        for name, data in members.items()]}


class PackageChecks(TestCase):
    def test_m1_inventory_is_separate_but_uses_he1_fingerprint(self):
        he1 = json.loads(INVENTORY.read_text(encoding="utf-8"))
        m1 = json.loads(M1_INVENTORY.read_text(encoding="utf-8"))
        self.assertEqual(m1["comparison"]["candidate_spki_der_sha256"],
                         he1["offline_review"]["signature_check"]["candidate_spki_der_sha256"])
        record = m1["package"]
        image, = (m for m in record["entries"] if m["name"] == "app_gru.bin")
        self.assertEqual(bytes.fromhex(record["descriptor"]["digest_hex"])[::-1].hex(), image["sha256"])
        self.assertEqual(image["bytes"], record["descriptor"]["image_bytes"])

    def test_m1_layout_and_negative_controls(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "m1.zip"
            record = make_example(path, m1=True)
            init, signature = inspect_m1(path, record)
            self.assertEqual((len(init), len(signature)), (60, 64))
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), record["sha256"])
            with self.assertRaisesRegex(ValueError, "manifest"):
                inspect_package(path, record)
            record["image"]["model_string_offset"] += 1
            with self.assertRaisesRegex(ValueError, "model label"):
                inspect_m1(path, record)
            with self.assertRaisesRegex(ValueError, "M1 image digest"):
                inspect_m1(path, make_example(path, m1=True, wrong_digest=True))

    def test_inventory_digest_order(self):
        records = json.loads(INVENTORY.read_text(encoding="utf-8"))["files"]
        self.assertEqual({item["component"] for item in records}, {"firmware", "bootloader"})
        for record in records:
            image, = (m for m in record["entries"] if m["name"] == "encrypted.bin")
            self.assertEqual(bytes.fromhex(record["descriptor"]["digest_hex"])[::-1].hex(), image["sha256"])

    def test_he1_inventory_component_slots(self):
        records = json.loads(INVENTORY.read_text(encoding="utf-8"))["files"]
        self.assertEqual(len(records), 2)
        for record in records:
            with self.subTest(component=record["component"]):
                image, = (m for m in record["entries"] if m["name"] == "encrypted.bin")
                descriptor = record["descriptor"]
                self.assertEqual(descriptor["image_bytes"], image["bytes"])
                role, kind, bl, app = {
                    "firmware": ("application", 0, 0, image["bytes"]),
                    "bootloader": ("bootloader", 2, image["bytes"], 0),
                }[record["component"]]
                self.assertEqual(record["manifest_role"], role)
                self.assertEqual(descriptor["image_type"], kind)
                self.assertEqual(descriptor["length_fields"],
                                 {"field6_bl_size": bl, "field7_app_size": app})

    def test_read_only_and_reject_archive_change(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "example.zip"
            record = make_example(path)
            init, signature = inspect_package(path, record)
            self.assertEqual((len(init), len(signature)), (96, 64))
            self.assertEqual(list(path.parent.iterdir()), [path])
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), record["sha256"])
            path.write_bytes(bytes(record["bytes"]))
            with self.assertRaisesRegex(ValueError, "ZIP digest"):
                inspect_package(path, record)

    def test_embedded_digest_independent_of_archive_inventory(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "example.zip"
            with self.assertRaisesRegex(ValueError, "image digest"):
                inspect_package(path, make_example(path, wrong_digest=True))

    @skipUnless(find_spec("cryptography") and find_spec("ecdsa"), "optional signature packages")
    def test_signer_and_independent_fingerprint(self):
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec, utils

        key = ec.generate_private_key(ec.SECP256R1())
        der = key.public_key().public_bytes(serialization.Encoding.DER,
                                            serialization.PublicFormat.SubjectPublicKeyInfo)
        fingerprint = sha256(der).hexdigest()
        packets = []
        for msg in (b"first synthetic message", b"second synthetic message"):
            r, s = utils.decode_dss_signature(key.sign(msg, ec.ECDSA(hashes.SHA256())))
            packets.append((msg, r.to_bytes(32, "little") + s.to_bytes(32, "little")))
        verify_pair(packets, fingerprint)
        third = b"independent comparison"
        r, s = utils.decode_dss_signature(key.sign(third, ec.ECDSA(hashes.SHA256())))
        signature = r.to_bytes(32, "little") + s.to_bytes(32, "little")
        verify_pair(packets, fingerprint, comparison=(third, signature))
        with self.assertRaisesRegex(ValueError, "descriptor signature"):
            verify_pair(packets, fingerprint, comparison=(third + b"!", signature))
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            verify_pair(packets, "0" * 64)
        with self.assertRaisesRegex(ValueError, "different messages"):
            verify_pair([packets[0], packets[0]], fingerprint)
        with self.assertRaisesRegex(ValueError, "common verification point"):
            verify_pair([packets[0], (b"altered", packets[1][1])], fingerprint)
