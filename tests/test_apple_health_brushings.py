import csv
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from hum_local.apple_health import read_health_export


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "apple_health_brushings.py"
EVENT = "HKCategoryTypeIdentifierToothbrushingEvent"


def record(source="Colgate Connect", event=EVENT):
    return (
        f'<Record type="{event}" sourceName="{source}" sourceVersion="2.0" '
        'startDate="2026-11-01 01:59:00 -0700" endDate="2026-11-01 01:01:00 -0800" '
        'value="HKCategoryValueNotApplicable"><MetadataEntry key="example" value="1"/></Record>'
    )


class AppleHealthExportTests(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.folder = Path(temp_dir.name)
        self.output = self.folder / "output.csv"
        self.input = self.folder / "export.xml"
        self.xml = ("<HealthData>" + record() + record(source="Other Brush")
                    + record(event="HKQuantityTypeIdentifierStepCount") + "</HealthData>")
        self.input.write_text(self.xml, encoding="utf-8")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True)

    def read_csv(self):
        with self.output.open(encoding="utf-8", newline="") as csv_file:
            return list(csv.DictReader(csv_file))

    def test_plain_xml_all_sources_and_elapsed_duration_across_dst(self):
        result = self.run_cli(self.input, self.output)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = self.read_csv()
        self.assertEqual([r["source_name"] for r in rows], ["Colgate Connect", "Other Brush"])
        self.assertEqual(rows[0], {
            "source_name": "Colgate Connect", "source_version": "2.0",
            "duration_seconds": "120", "start": "2026-11-01T01:59:00-07:00",
            "end": "2026-11-01T01:01:00-08:00",
        })

    def test_zip_filter_and_unmatched_source(self):
        archive = self.folder / "export.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
            zip_file.writestr("apple_health_export/export_cda.xml", "irrelevant")
            zip_file.writestr("apple_health_export/export.xml", self.xml)
        result = self.run_cli(archive, self.output, "--source", "cOlGaTe")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([r["source_name"] for r in self.read_csv()], ["Colgate Connect"])
        result = self.run_cli(archive, self.output, "--source", "Unseen")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Wrote 0 of 2", result.stderr)
        self.assertEqual(self.read_csv(), [])

    def test_library_keeps_unfiltered_brushing_ordinals_and_matches_sidecar(self):
        other = record(source="Other Brush").replace("01:59:00 -0700", "invalid")
        matched = record().replace('value="1"/>', 'value="1"/><MetadataEntry key="example" value="2"/>')
        xml = ("<HealthData>" + record(event="HKQuantityTypeIdentifierStepCount") + other
               + matched + record(source="Other Brush") + matched + "</HealthData>")
        archive = self.folder / "fictional.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            zipped.writestr("apple_health_export/export.xml", xml)
        sidecar = self.folder / "sidecar.jsonl"
        result = self.run_cli(archive, self.output, "--source", "gate", "--metadata-jsonl", sidecar)
        self.assertEqual(result.returncode, 0, result.stderr)
        records = read_health_export(archive, source="GATE")
        self.assertEqual([ordinal for ordinal, _ in records], [2, 4])
        self.assertEqual([row for _, row in records],
                         [json.loads(line) for line in sidecar.read_text(encoding="utf-8").splitlines()])
        self.assertEqual(records[0][1]["metadata_entries"], [{"key": "example", "value": "1"},
                                                           {"key": "example", "value": "2"}])
        self.assertEqual(read_health_export(archive, source="unknown"), [])

    def test_library_errors_name_the_source_and_do_not_echo_unrelated_xml(self):
        for document in ('<HealthData><PrivateMeasurement></HealthData>',
                         '<PrivateMeasurement/>',
                         "<HealthData>" + record().replace("01:59:00 -0700", "invalid") + "</HealthData>"):
            with self.subTest(document=document):
                self.input.write_text(document, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "export.xml") as failure:
                    read_health_export(self.input)
                self.assertNotIn("PrivateMeasurement", str(failure.exception))
        corrupt = self.folder / "corrupt.zip"
        corrupt.write_bytes(b"fictional invalid container")
        with self.assertRaisesRegex(ValueError, "corrupt.zip"):
            read_health_export(corrupt)
        with self.assertRaisesRegex(OSError, "absent.xml"):
            read_health_export(self.folder / "absent.xml")

    def test_opt_in_metadata_preserves_matching_brushing_values_only(self):
        metadata = self.folder / "brush-metadata.jsonl"
        first = record().replace(
            '<MetadataEntry key="example" value="1"/>',
            '<MetadataEntry key="example" value="&quot;A&amp;B&quot;"/>'
            '<MetadataEntry key="example" value="2"/>'
            '<Other><MetadataEntry key="nested" value="unrelated"/></Other>',
        )
        no_metadata = record().replace('<MetadataEntry key="example" value="1"/>', "")
        unrelated = record(event="HKQuantityTypeIdentifierStepCount")
        self.input.write_text("<HealthData>" + first + no_metadata
                              + record(source="Other Brush") + unrelated + "</HealthData>", encoding="utf-8")
        baseline = self.run_cli(self.input, self.output, "--source", "colgate")
        self.assertEqual(baseline.returncode, 0, baseline.stderr)
        original_csv = self.output.read_bytes()
        result = self.run_cli(self.input, self.output, "--source", "colgate", "--metadata-jsonl", metadata)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.output.read_bytes(), original_csv)
        rows = [json.loads(line) for line in metadata.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], {
            **self.read_csv()[0],
            "metadata_entries": [{"key": "example", "value": '"A&B"'}, {"key": "example", "value": "2"}],
        })
        self.assertEqual(rows[1]["metadata_entries"], [])

    def test_metadata_stages_until_parse_succeeds_and_requires_new_destination(self):
        metadata = self.folder / "brush-metadata.jsonl"
        self.output.write_text("retain", encoding="utf-8")
        self.input.write_text(self.xml[:-5], encoding="utf-8")
        result = self.run_cli(self.input, self.output, "--metadata-jsonl", metadata)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(metadata.exists())
        self.assertEqual(self.output.read_text(encoding="utf-8"), "retain")
        self.input.write_text(self.xml, encoding="utf-8")
        metadata.write_text("preserve sidecar", encoding="utf-8")
        result = self.run_cli(self.input, self.output, "--metadata-jsonl", metadata)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(metadata.read_text(encoding="utf-8"), "preserve sidecar")
        self.assertEqual(self.output.read_text(encoding="utf-8"), "retain")
        result = self.run_cli(self.input, self.output, "--metadata-jsonl", self.input)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.input.read_text(encoding="utf-8"), self.xml)

    def test_malformed_xml_or_date_preserves_existing_destination(self):
        self.output.write_text("retain", encoding="utf-8")
        for invalid in (self.xml[:-5], self.xml.replace("01:01:00 -0800", "00:01:00 -0700"),
                        self.xml.replace("01:01:00 -0800", "missing")):
            with self.subTest(invalid=invalid):
                self.input.write_text(invalid, encoding="utf-8")
                result = self.run_cli(self.input, self.output)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.output.read_text(encoding="utf-8"), "retain")

    def test_rejects_ambiguous_archives_and_overwriting_xml(self):
        result = self.run_cli(self.input, self.input)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.input.read_text(encoding="utf-8"), self.xml)
        archive = self.folder / "ambiguous.zip"
        with zipfile.ZipFile(archive, "w") as zip_file:
            zip_file.writestr("person1/export.xml", self.xml)
            zip_file.writestr("person2/export.xml", self.xml)
        result = self.run_cli(archive, self.output)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
