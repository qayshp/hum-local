import codecs
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from hum_local import ios_history_report
from hum_local.consolidation import HistoryStore


def realm_row(row, *, profile_type=None, **fields):
    record = {"source": "iOS Realm", "table": "KLBrushing", "row": row, "fields": fields}
    if profile_type is not None:
        record["profile_object_id_type"] = profile_type
    return record


def write_rows(path, *rows, bom=False):
    data = "".join(json.dumps(row, ensure_ascii=False) + "\r\n" for row in rows).encode("utf-8")
    path.write_bytes((codecs.BOM_UTF8 if bom else b"") + data)
    return path.read_bytes()


class IOSHistoryReportTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "iphone-brushings.jsonl"
        self.output = self.root / "report.json"

    def report(self, *, roster=None):
        count = ios_history_report.write_history_report(self.source, self.output, roster=roster)
        report = json.loads(self.output.read_bytes())
        self.assertEqual(count, len(report["records"]))
        return report

    def test_preserves_scalar_source_values_and_the_measured_subset_of_zones(self):
        payload = {"version": 1,
                   "UpIncExt": {"expected_time": 50, "passes": [
                       {"pass_datetime": 12, "effective_time": 20},
                       {"pass_datetime": 48, "effective_time": 14}]},
                   "LoIncExt": {"expected_time": 30, "passes": []}}
        exact = write_rows(
            self.source,
            realm_row(3, profileObjectId=17, createdByUserAt="2026-11-30",
                      endDate="2026-11-30T09:38:01.00Z", assignedDate="text from source",
                      timestamp=89, durationMs=17300.5, duration=17, checkupAverage=8.75,
                      kmlJson=json.dumps(payload)),
            realm_row(8, jsonData="unknown coverage", durationMs=-1, duration="original – unit unknown"),
            realm_row(9, endDate=True),
            bom=True,
        )
        report = self.report()
        self.assertEqual(set(report), {"format", "version", "source_file", "source_sha256", "records"})
        self.assertEqual((report["format"], report["version"], report["source_file"], report["source_sha256"]),
                         ("hum-local-colgate-recovered-history", 1, self.source.name, hashlib.sha256(exact).hexdigest()))
        first, second, third = report["records"]
        self.assertEqual(first.pop("surfaces"), [
            {"zone": "LoIncExt", "expected_ms": 3000, "effective_ms": 0, "pass_count": 0},
            {"zone": "UpIncExt", "expected_ms": 5000, "effective_ms": 3400, "pass_count": 2},
        ])
        self.assertEqual(first, {
            "realm_row": 3, "source_line": 1, "profile": {"type": "integer", "value": "17"},
            "created_by_user_at": "2026-11-30", "assigned_date": "text from source",
            "end_date": "2026-11-30T09:38:01.00Z", "reported_timestamp": "89", "reported_duration": "17",
            "duration_ms": 17300.5, "reported_checkup_average": "8.75", "coverage_status": "decoded",
        })
        self.assertEqual(second, {"realm_row": 8, "source_line": 2, "coverage_status": "unsupported",
                                  "reported_duration": "original – unit unknown", "surfaces": []})
        self.assertEqual(third, {"realm_row": 9, "source_line": 3, "coverage_status": "absent", "surfaces": []})
        self.assertEqual(self.source.read_bytes(), exact)

    def test_activity_is_preserved_across_recovery_import_and_restore(self):
        write_rows(self.source, realm_row(2, game="of", isRemoteBrushing=True),
                   realm_row(7, game="co+", isRemoteBrushing=True), realm_row(4, game="Future-v2.0"),
                   realm_row(3, game=None, isRemoteBrushing=False), realm_row(5))
        report = self.report()
        self.assertEqual([r.get("activity_code") for r in report["records"]],
                         ["of", "co+", "Future-v2.0", None, None])
        for row in report["records"][-2:]:
            self.assertNotIn("activity_code", row)
        bundle = self.root / "history.zip"
        with HistoryStore(self.root / "history.sqlite", create=True) as store:
            source = store.import_file(self.output, kind="recovered", installation="test")
            store.export(bundle)
        with HistoryStore(self.root / "restored.sqlite", create=True) as restored:
            restored.restore(bundle)
            rows = restored.snapshot()["recovered"].values()
            self.assertCountEqual([versions[source] for versions in rows], report["records"])
            self.assertEqual(restored.source_bytes(source), self.output.read_bytes())

    def test_rejects_invalid_game_instead_of_converting_it_to_text(self):
        for game in (True, 42, {"game": "co+"}, "", " of", "of\n", "a" * 41):
            with self.subTest(game=game):
                write_rows(self.source, realm_row(1, game=game))
                with self.assertRaisesRegex(ValueError, "activity code"):
                    self.report()
                self.assertFalse(self.output.exists())

    def test_maps_only_the_exact_source_path_and_stored_profile_type(self):
        identifier = "000000000000000000000042"
        uuid = "00000000-0000-4000-8000-000000000042"
        write_rows(self.source,
                   realm_row(1, profileObjectId=identifier),
                   realm_row(2, profile_type="objectId", profileObjectId=identifier),
                   realm_row(3, profileObjectId="42"),
                   realm_row(4, profileObjectId=42),
                   realm_row(5, profile_type="uuid", profileObjectId=uuid))
        roster = self.root / "roster.json"
        roster.write_text(json.dumps({"people": [
            {"id": "text owner", "handles": [], "ios_realm": [
                {"file": "other/" + self.source.name, "profile_object_id": identifier},
                {"file": self.source.name, "profile_object_id": "42"},
            ]},
            {"id": "typed owner", "handles": [], "ios_realm": [
                {"file": self.source.name, "profile_object_id": identifier, "profile_object_id_type": "objectId"},
                {"file": self.source.name, "profile_object_id": uuid, "profile_object_id_type": "uuid"},
            ]},
        ]}), encoding="utf-8")
        records = self.report(roster=roster)["records"]
        self.assertEqual([(r["profile"]["type"], r["profile"]["value"], r.get("person")) for r in records],
                         [("string", identifier, None), ("objectId", identifier, "typed owner"),
                          ("string", "42", "text owner"), ("integer", "42", None), ("uuid", uuid, "typed owner")])

    def test_rejects_empty_invalid_and_duplicate_sources_without_creating_a_report(self):
        for rows, error in (([], "no recovered brushing rows"),
                            ([realm_row(3), {"table": "Other"}], r"\.jsonl:2:.*KLBrushing"),
                            ([realm_row(3), realm_row(3)], "Duplicate Realm row 3 on source line 2"),
                            ([realm_row(0)], "positive integer Realm row"),
                            ([realm_row(1 << 63)], "Realm row number on source line 1 exceeds"),
                            ([realm_row(6, durationMs=10 ** 400)], "Millisecond values in Realm row 6 exceed")):
            with self.subTest(error=error):
                write_rows(self.source, *rows)
                with self.assertRaisesRegex(ValueError, error):
                    self.report()
                self.assertEqual(list(self.root.iterdir()), [self.source])
        self.source.write_bytes(b"\xff\n")
        with self.assertRaisesRegex(ValueError, "Source line 1 is not valid UTF-8"):
            self.report()
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_limits_serialized_bytes_and_rows_before_publishing(self):
        write_rows(self.source, realm_row(1), realm_row(2))
        self.report()
        exact = self.output.stat().st_size
        self.output.unlink()
        with patch.object(ios_history_report, "MAX_REPORT_BYTES", exact):
            self.report()
        self.output.unlink()
        with patch.object(ios_history_report, "MAX_REPORT_BYTES", exact - 1):
            with self.assertRaisesRegex(ValueError, "32 MiB"):
                self.report()
        with patch.object(ios_history_report, "MAX_RECORDS", 1):
            with self.assertRaisesRegex(ValueError, "at most 1 recovered records"):
                self.report()
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_keeps_an_existing_or_concurrently_created_output(self):
        write_rows(self.source, realm_row(1))
        existing = b"keep this file"
        self.output.write_bytes(existing)
        with self.assertRaises(FileExistsError):
            self.report()
        self.assertEqual(self.output.read_bytes(), existing)
        with self.assertRaises(FileExistsError):
            ios_history_report.write_history_report(self.source, self.source)
        self.output.unlink()

        original_publish = ios_history_report.publish_realm

        def concurrent_publish(temporary, destination):
            destination.write_bytes(existing)
            return original_publish(temporary, destination)

        with patch.object(ios_history_report, "publish_realm", concurrent_publish):
            with self.assertRaises(FileExistsError):
                self.report()
        self.assertEqual(self.output.read_bytes(), existing)
        self.assertCountEqual(self.root.iterdir(), [self.source, self.output])

    def test_digest_is_for_the_consumed_bytes_even_if_the_path_changes(self):
        original = write_rows(self.source, realm_row(1))
        original_rows = ios_history_report._ios_rows

        def changing_source(*args, **kwargs):
            yield from original_rows(*args, **kwargs)
            write_rows(self.source, realm_row(10))

        with patch.object(ios_history_report, "_ios_rows", changing_source):
            document = self.report()
        self.assertEqual(document["source_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(document["records"][0]["realm_row"], 1)
        self.assertNotEqual(self.source.read_bytes(), original)
