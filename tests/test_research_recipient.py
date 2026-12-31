"""Renew synthetic research archives with disposable, in-memory age identities."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import research_backup as backup
from tools import research_copies, research_recipient


def snapshot(root):
    return {path.relative_to(root): sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            for path in root.rglob("*")}


@skipUnless(shutil.which("age") and shutil.which("age-keygen"), "Requires age and age-keygen on PATH")
class ResearchRecipientTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.root / "originals"
        self.source.mkdir()
        self.receipt = self.root / "original-receipt.json"
        self.recipient = self.root / "recipient.txt"
        self.destination = self.root / "renewed"
        self.original_key = backup.age_output(["age-keygen"])
        self.new_key = backup.age_output(["age-keygen"])
        self.recipient.write_bytes(backup.age_output(["age-keygen", "-y"], self.new_key))
        self.payloads = {
            "first.tar.age": b"first example",
            "second.tar.age": bytes(range(256)) * 1024,
        }
        self.rows = []
        for name, data in self.payloads.items():
            plain = self.root / "example.bin"
            plain.write_bytes(data)
            path = self.source / name
            selection = [("nested/example.bin", plain, sha256(data).hexdigest(), len(data))]
            backup.encrypt(selection, path, self.original_key)
            plain.unlink()
            ciphertext = path.read_bytes()
            self.rows.append({"name": name, "bytes": len(ciphertext), "sha256": sha256(ciphertext).hexdigest()})
        self.write_receipt()

    def write_receipt(self):
        self.receipt.write_text(json.dumps(self.rows), encoding="utf-8")

    def renew(self, identity):
        return research_recipient.renew(self.receipt, self.source, self.recipient, self.destination, identity)

    def assert_rejected(self, identity):
        before = snapshot(self.root)
        with self.assertRaises((OSError, ValueError)):
            self.renew(identity)
        self.assertEqual(snapshot(self.root), before)

    def test_restore_with_new_identity_without_originals(self):
        original = snapshot(self.source)
        original_receipt = self.receipt.read_bytes()
        self.assertEqual(self.renew(self.original_key), (len(self.rows), sum(r["bytes"] for r in self.rows)))
        self.assertEqual(snapshot(self.source), original)
        self.assertEqual(self.receipt.read_bytes(), original_receipt)
        self.assertEqual({p.name for p in self.destination.iterdir()}, {"ciphertext", "receipt.json"})
        renewed = self.destination / "ciphertext"
        receipt = self.destination / "receipt.json"
        self.assertEqual({p.name for p in renewed.iterdir()}, set(self.payloads))
        self.assertEqual(research_copies.check(receipt, renewed),
                         (len(self.rows), sum(p.stat().st_size for p in renewed.iterdir())))
        for name in self.payloads:
            self.assertNotEqual(sha256((renewed / name).read_bytes()).hexdigest(), original[Path(name)])

        shutil.rmtree(self.source)
        self.receipt.unlink()
        self.recipient.unlink()
        del self.original_key
        for index, (name, data) in enumerate(self.payloads.items()):
            restored = self.root / f"restored-{index}"
            self.assertEqual(backup.decrypt(renewed / name, restored, self.new_key), (1, len(data)))
            self.assertEqual((restored / "nested/example.bin").read_bytes(), data)

    def test_wrong_source_identity(self):
        self.assert_rejected(self.new_key)

    def test_trial_needs_only_recipient_and_leaves_no_origin(self):
        before = snapshot(self.root)
        research_recipient.trial(self.recipient, self.destination)
        after = snapshot(self.root)
        self.assertEqual({k: v for k, v in after.items() if k.parts[0] != self.destination.name}, before)
        self.assertEqual({p.relative_to(self.destination).as_posix() for p in self.destination.rglob("*")},
                         {"receipt.json", "ciphertext", "ciphertext/trial.tar.age"})
        folder = self.destination / "ciphertext"
        archive = folder / "trial.tar.age"
        self.assertEqual(research_copies.check(self.destination / "receipt.json", folder),
                         (1, archive.stat().st_size))
        self.recipient.unlink()
        restored = self.root / "restore"
        self.assertEqual(backup.decrypt(archive, restored, self.new_key), (1, 256))
        self.assertEqual((restored / "sample.bin").read_bytes(), bytes(range(256)))

    def test_trial_does_not_replace_a_destination_or_accept_real_inputs(self):
        before = snapshot(self.root)
        with self.assertRaises(FileExistsError):
            research_recipient.trial(self.recipient, self.source)
        for flags in (["--trial", "--source", self.source], ["--trial", "--receipt", self.receipt],
                      ["--trial", "--identity", self.recipient], ["--identity", self.recipient]):
            result = subprocess.run(
                [sys.executable, "-B", "-S", research_recipient.__file__, "--recipient", self.recipient,
                 "--destination", self.destination, *flags], capture_output=True,
            )
            self.assertEqual(result.returncode, 2)
        self.assertEqual(snapshot(self.root), before)

    def test_unmatched_digest(self):
        self.rows[-1]["sha256"] = "0" * 64
        self.write_receipt()
        self.assert_rejected(self.original_key)

    def test_late_authentication_failure_with_matching_receipt(self):
        # The first archive is intact. Only the final byte of the second changes.
        path = self.source / self.rows[-1]["name"]
        original = path.read_bytes()
        changed = original[:-1] + bytes([original[-1] ^ 1])
        path.write_bytes(changed)
        self.rows[-1]["sha256"] = sha256(changed).hexdigest()
        self.write_receipt()
        research_copies.check(self.receipt, self.source)
        self.assert_rejected(self.original_key)

    def test_existing_destination(self):
        self.destination.mkdir()
        self.assert_rejected(self.original_key)
        (self.destination / "receipt.json").write_bytes(b"keep")
        self.assert_rejected(self.original_key)

    def test_multiple_recipients(self):
        other = backup.age_output(["age-keygen", "-y"], self.original_key)
        self.recipient.write_bytes(self.recipient.read_bytes().rstrip() + b"\n" + other)
        self.assert_rejected(self.original_key)
