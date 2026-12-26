from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import artifact_catalog, recovery_drill, shared_history
from hum_local.recovery_drill import rehearse, seal, unseal
from hum_local.shared_manifest import decode_manifest, encode_manifest


class RecoveryTests(TestCase):
    def setUp(self):
        self.key = Fernet.generate_key()
        self.raw, self.objects = shared_history.example()
        self.readers = ["one", "two"]
        self.token = seal("family", self.raw, self.objects, self.readers, self.key)

    def test_recover_earlier_generation_after_losing_both_live_copies(self):
        # Only these disposable stores ever contain the synthetic replicas.
        with TemporaryDirectory() as directory:
            for replica in ("a", "b"):
                store = Path(directory) / replica
                store.mkdir()
                (store / "manifest.json").write_bytes(self.raw)
                for digest, data in self.objects.items():
                    (store / digest).write_bytes(data)
            backup = Path(directory) / "first.snapshot"
            backup.write_bytes(self.token)
            empty = recovery_drill._empty_example("family", self.raw)
            newer = seal("family", empty, {}, ["one"], self.key)
            for replica in ("a", "b"):
                for file in (Path(directory) / replica).iterdir():
                    file.unlink()
            recovered = unseal("family", backup.read_bytes(), self.key)
            self.assertEqual(recovered.manifest, self.raw)
            self.assertEqual(recovered.objects, self.objects)
            self.assertEqual(recovered.previous_readers, {"one", "two"})
            latest = unseal("family", newer, self.key)
            self.assertEqual(latest.previous_readers, {"one"})
            self.assertEqual(shared_history.validate(latest.manifest, latest.objects)["sessions"], [])
            self.assertFalse(recovered.eligible(None))
            self.assertFalse(recovered.eligible({"research": {"one", "two"}}))
            self.assertEqual(recovered.eligible({"family": {"one", "three"}}), {"one"})
            original = shared_history.validate(self.raw, self.objects)
            rebuilt = shared_history.validate(recovered.manifest, recovered.objects)
            self.assertEqual(original, rebuilt)
            for session in original["sessions"]:
                self.assertEqual(shared_history.attribution(original, session["id"]),
                                 shared_history.attribution(rebuilt, session["id"]))

    def test_malformed_permissions_never_enable_a_reader(self):
        recovered = unseal("family", self.token, self.key)
        for invalid in ({"one": False}, "one", ["one"], {"one", None}, None):
            self.assertFalse(recovered.eligible({"family": invalid}))

    def test_separate_collection_and_key_are_required(self):
        research_key = Fernet.generate_key()
        raw, objects = artifact_catalog.example()
        token = seal("research", raw, objects, ["three"], research_key)
        self.assertEqual(unseal("research", token, research_key).objects, objects)
        for kind, key in (("family", research_key), ("research", self.key)):
            with self.assertRaises(ValueError):
                unseal(kind, token, key)
        with self.assertRaises(ValueError):
            seal("research", self.raw, self.objects, [], research_key)

    def test_tampering_and_truncation_fail_before_data_is_returned(self):
        for broken in (b"", self.token[:-12], self.token[:80] + b"!" + self.token[81:]):
            with self.assertRaises(ValueError):
                unseal("family", broken, self.key)

    def test_incomplete_or_corrupt_capture_cannot_be_sealed(self):
        digest = next(iter(self.objects))
        for bad in ({}, {**self.objects, digest: b""}, {**self.objects, "../extra": b""}):
            with self.assertRaises(ValueError):
                seal("family", self.raw, bad, self.readers, self.key)
        with self.assertRaises(ValueError):
            seal("family", self.raw, self.objects, ["one", "one"], self.key)

    def test_even_authenticated_invalid_exports_are_refused(self):
        cipher = Fernet(self.key)
        envelope = decode_manifest(cipher.decrypt(self.token), "family")
        for change in (dict(objects={}), dict(objects={"../file": "QQ=="}),
                       dict(snapshot_version=True), dict(snapshot_version=2),
                       dict(previous_readers=[None]), dict(manifest="{}"), dict(unknown=0)):
            with self.subTest(fields=list(change)), self.assertRaises(ValueError):
                raw = encode_manifest("family", {**envelope, **change})
                unseal("family", cipher.encrypt(raw), self.key)

    def test_standalone_drills_use_only_the_selected_inventory(self):
        with patch.object(shared_history, "example", side_effect=AssertionError):
            self.assertIn("artifacts", rehearse("research"))
        with patch.object(artifact_catalog, "example", side_effect=AssertionError):
            self.assertIn("sessions", rehearse("family"))

    def test_zero_objects_cannot_hide_undeleted_metadata(self):
        for kind, module in recovery_drill.COLLECTIONS.items():
            raw, _ = module.example()
            original = decode_manifest(raw, kind)
            empty = decode_manifest(recovery_drill._empty_example(kind, raw), kind)
            table = "people" if kind == "family" else "artifacts"
            empty[table] = original[table]
            incomplete = encode_manifest(kind, empty)
            module.validate(incomplete, {})
            with patch.object(recovery_drill, "_empty_example", return_value=incomplete):
                with self.assertRaisesRegex(ValueError, "Second generation"):
                    rehearse(kind)

    def test_validation_failure_cannot_report_success(self):
        with patch.object(recovery_drill, "unseal", side_effect=ValueError("invalid")):
            with self.assertRaises(ValueError):
                rehearse("family")
