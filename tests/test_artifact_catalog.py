from datetime import date
from io import BytesIO
import unittest
from zipfile import ZipFile

from hum_local.artifact_catalog import CatalogView, check_copy, example, export, report, validate
from hum_local.shared_manifest import decode_manifest, encode_manifest


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.raw, self.objects = example()
        self.catalog = validate(self.raw, self.objects)
        self.items = self.catalog["artifacts"]
        self.app = self.items["app"]["object"]["sha256"]
        self.view = CatalogView((self.raw, self.objects))

    def rows(self, day="2026-01-31"):
        return report(self.catalog, date.fromisoformat(day), max_age_days=14)

    def test_rebuild_keeps_provenance_and_only_local_objects(self):
        self.assertEqual(len(self.objects), 4)
        self.assertEqual(len(self.items), 7)
        self.assertEqual(self.items["second-source"]["object"], self.items["app"]["object"])
        self.assertNotEqual(self.items["second-source"]["origin"], self.items["app"]["origin"])
        self.assertEqual(self.view.retrieve("second-source"), self.view.retrieve("app"))
        for key in ("loader", "notes"):
            with self.assertRaises(FileNotFoundError):
                self.view.retrieve(key)
        rebuilt = export(self.catalog, self.objects)
        self.objects.clear()
        self.assertEqual(validate(*rebuilt), self.catalog)
        self.assertEqual(rebuilt[0], self.raw)

    def test_clean_repack_preserves_members_but_cannot_replace_original(self):
        self.assertEqual(self.items["original"]["filename"], self.items["repack"]["filename"])
        self.assertEqual(self.items["repack"]["parents"], ["original"])
        original, repack = self.view.retrieve("original"), self.view.retrieve("repack")
        with ZipFile(BytesIO(original)) as archive:
            self.assertEqual(archive.getinfo("scene.txt").create_system, 3)
        self.assertNotEqual(original, repack)
        with ZipFile(BytesIO(original)) as a, ZipFile(BytesIO(repack)) as b:
            self.assertEqual(a.namelist(), b.namelist())
            self.assertEqual(a.read("scene.txt"), b.read("scene.txt"))
        self.objects[self.items["original"]["object"]["sha256"]] = repack
        with self.assertRaises(ValueError):
            self.view.retrieve("original")
        missing = BytesIO()
        with ZipFile(missing, "w"):
            pass
        check_copy(self.catalog, "repack", "mirror", "2026-01-31", missing.getvalue())
        self.assertEqual(self.rows()["repack"]["stores"]["mirror"]["status"], "corrupt")

    def test_missing_member_extra_data_or_wrong_bytes_block_export_and_retrieval(self):
        original = self.objects.pop(self.app)
        bad_sets = [self.objects.copy(), {**self.objects, self.app: original[::-1]},
                    {**self.objects, self.app: original, "0" * 64: b"extra"}]
        for bad in bad_sets:
            with self.assertRaises(ValueError):
                export(self.catalog, bad)
            with self.assertRaises(ValueError):
                validate(self.raw, bad)
            with self.assertRaises(ValueError):
                CatalogView((self.raw, bad)).retrieve("app")

    def test_bad_metadata_and_check_log_rejected_at_rebuild(self):
        for path, value in (
            (("artifacts", "loader", "object", "sha256"), "unknown"),
            (("artifacts", "second-source", "object", "size"), 100),
            (("artifacts", "app", "acquired"), "2026-02-30"),
            (("artifacts", "app", "restrictions"), ""),
            (("artifacts", "app", "parents"), ["absent"]),
            (("artifacts", "original", "parents"), ["repack"]),
            (("held",), [self.app] + self.catalog["held"]),
            (("stores", "vault"), "replica"),
            (("checks", 0, "store"), "absent"),
            (("checks", 0, "sha256"), "f" * 64),
            (("checks", 0, "day"), "20260130"),
            (("checks", 0, "result"), "restored-independently"),
        ):
            with self.subTest(path=path):
                payload = decode_manifest(self.raw, "research")
                target = payload
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.assertRaises(ValueError):
                    validate(encode_manifest("research", payload), self.objects)

    def test_family_has_no_research_inventory_or_existence_oracle(self):
        family = CatalogView()
        self.assertEqual(family.inventory(), {})
        self.assertIn("app", self.view.inventory())
        for key in ("app", self.app, "loader", "no-such-record"):
            with self.assertRaisesRegex(FileNotFoundError, "^Artifact unavailable[.]$"):
                family.retrieve(key)
        with self.assertRaises(ValueError):
            decode_manifest(self.raw, "family")
        with self.assertRaises(ValueError):
            validate(encode_manifest("family", self.catalog), self.objects)

    def test_copy_states_and_backup_gaps_are_per_digest_and_store(self):
        rows = self.rows()
        self.assertEqual(rows["app"], rows["second-source"])
        self.assertEqual(rows["loader"]["coverage"], "documented-only")
        self.assertEqual(rows["notes"]["stores"]["desk"]["status"], "missing")
        self.assertEqual(rows["image"]["stores"]["vault"]["status"], "corrupt")
        self.assertEqual(rows["original"]["stores"]["desk"]["status"], "present")
        self.assertEqual(rows["original"]["stores"]["mirror"]["status"], "stale")
        self.assertEqual(rows["app"]["stores"]["mirror"]["status"], "unknown")
        self.assertEqual(rows["app"]["stores"]["desk"]["status"], "verified")
        self.assertEqual(rows["app"]["stores"]["vault"]["status"], "restored-independently")
        self.assertEqual({k for k, row in rows.items() if not row["backup_gap"]},
                         {"app", "second-source"})

    def test_listing_neither_cancels_nor_renews_verified_restore(self):
        for day in ("2026-02-01", "2026-02-15"):
            self.catalog["checks"].append(dict(
                store="vault", sha256=self.app, day=day, method="listing", result="present"))
            row = self.rows(day)["app"]
            copy = row["stores"]["vault"]
            self.assertEqual(copy["last_present"], day)
            self.assertEqual(copy["last_verified"], "2026-01-31")
            self.assertEqual(copy["last_independent_restore"], "2026-01-31")
            self.assertEqual(row["backup_gap"], day == "2026-02-15")

    def test_replica_or_recent_checksum_cannot_substitute_for_a_restore(self):
        data = self.objects[self.app]
        with self.assertRaises(ValueError):
            check_copy(self.catalog, "app", "mirror", "2026-02-01", data, independent_restore=True)
        with self.assertRaises(ValueError):
            check_copy(self.catalog, "app", "vault", "2026-02-01", data, independent_restore="false")
        check_copy(self.catalog, "app", "vault", "2026-02-14", data)
        self.assertFalse(self.rows("2026-02-14")["app"]["backup_gap"])
        self.assertTrue(self.rows("2026-02-15")["app"]["backup_gap"])
        with self.assertRaises(ValueError):
            self.rows()
        check_copy(self.catalog, "app", "vault", "2026-01-01", data)
        with self.assertRaises(ValueError):
            export(self.catalog, self.objects)

    def test_format_checks_do_not_establish_sha256_or_restore_evidence(self):
        self.catalog["checks"].extend([
            dict(store="mirror", sha256=self.app, day="2026-01-31", method="crc", result="passed"),
            dict(store="vault", sha256=self.app, day="2026-01-31", method="signature", result="failed"),
        ])
        app = report(validate(*export(self.catalog, self.objects)), date(2026, 1, 31),
                     max_age_days=14)["app"]
        self.assertEqual(app["stores"]["mirror"]["status"], "present")
        self.assertIsNone(app["stores"]["mirror"]["last_verified"])
        self.assertEqual(app["stores"]["vault"]["status"], "check-failed")
        self.assertTrue(app["backup_gap"])

    def test_offline_and_failed_reads_preserve_history_and_flag_gaps(self):
        self.catalog["checks"].append(dict(store="vault", sha256=self.app, day="2026-02-01",
                                           method="listing", result="offline"))
        app = self.rows("2026-02-01")["app"]
        self.assertTrue(app["backup_gap"])
        self.assertEqual(app["stores"]["vault"]["status"], "unknown")
        check_copy(self.catalog, "app", "vault", "2026-02-02", b"bad")
        copy = self.rows("2026-02-02")["app"]["stores"]["vault"]
        self.assertEqual(copy["status"], "corrupt")
        self.assertEqual(copy["last_present"], "2026-02-02")
        self.assertEqual(copy["last_verified"], "2026-01-31")
        self.assertEqual(copy["last_independent_restore"], "2026-01-31")
        check_copy(self.catalog, "app", "vault", "2026-02-03", self.objects[self.app])
        self.assertTrue(self.rows("2026-02-03")["app"]["backup_gap"])
        export(self.catalog, self.objects)
