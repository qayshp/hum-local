import csv
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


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
