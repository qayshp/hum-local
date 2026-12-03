from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from hum_local.timeline import main, report_columns, timeline


XML = """<HealthData>
  <Record type="HKQuantityTypeIdentifierStepCount" sourceName="Synthetic unrelated source">
    <MetadataEntry key="synthetic-unrelated-key" value="synthetic-unrelated-value"/>
  </Record>
  <Record type="HKCategoryTypeIdentifierToothbrushingEvent" sourceName="Colgate Synthetic" sourceVersion="2.20.0"
          startDate="2026-11-01 01:59:00 -0700" endDate="2026-11-01 01:01:00 -0800"
          value="HKCategoryValueNotApplicable">
    <MetadataEntry key="synthetic-private-key" value="synthetic-private&amp;value"/>
    <MetadataEntry key="synthetic-private-key" value="synthetic-other-private-value"/>
    <Container><MetadataEntry key="synthetic-nested-key" value="synthetic-nested-value"/></Container>
  </Record>
  <Record type="HKCategoryTypeIdentifierToothbrushingEvent" sourceName="Other Synthetic Brush" sourceVersion="1.2"
          startDate="2026-11-01 09:30:00 +0200" endDate="2026-11-01 09:31:00 +0200"/>
</HealthData>"""


class DirectAppleHealthTimeline(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.roster = self.root / "roster.json"
        self.roster.write_text(json.dumps({"people": [{"id": "person-a", "handles": []}]}), encoding="utf-8")

    def assert_private_xml_data_excluded(self, serialized):
        for marker in ("synthetic-private", "synthetic-other-private", "synthetic-unrelated", "synthetic-nested",
                       "Synthetic unrelated source"):
            self.assertNotIn(marker, serialized)

    def test_plain_xml_provenance_offset_and_unassigned_owner(self):
        source = self.root / "export.xml"
        source.write_text(XML, encoding="utf-8")
        before = source.read_bytes()

        report = timeline(None, self.roster, apple_health=((None, source),))
        columns = report_columns(roster=True, apple_health=True)
        rows = [dict(zip(columns, row, strict=True)) for row in report]

        self.assertEqual([row["apple_health_record"] for row in rows], [2, 1])
        self.assertEqual([row["apple_health_metadata_count"] for row in rows], [0, 2])
        self.assertTrue(all(row["source"] == "Apple Health" and row["file"] == str(source) for row in rows))
        self.assertTrue(all(row[key] in (None, "") for row in rows
                            for key in ("person", "profile", "active_seconds", "source_line")))
        earlier, dst = rows
        self.assertEqual((earlier["start_utc"], earlier["apple_health_end_utc"],
                          earlier["apple_health_elapsed_seconds"]),
                         ("2026-11-01T07:30:00+00:00", "2026-11-01T07:31:00+00:00", "60"))
        self.assertEqual((dst["start_utc"], dst["apple_health_end_utc"], dst["apple_health_elapsed_seconds"],
                          dst["apple_health_source_name"], dst["apple_health_source_version"]),
                         ("2026-11-01T08:59:00+00:00", "2026-11-01T09:01:00+00:00", "120",
                          "Colgate Synthetic", "2.20.0"))
        self.assert_private_xml_data_excluded(repr(rows))
        self.assertEqual(source.read_bytes(), before)

    def test_cli_combines_original_zip_and_extracted_csv(self):
        archive = self.root / "Apple original.zip"
        with ZipFile(archive, "w") as destination:
            destination.writestr("apple_health_export/export_cda.xml", "not the relevant XML")
            destination.writestr("apple_health_export/export.xml", ('<?xml version="1.0" encoding="UTF-16"?>' + XML)
                                 .encode("utf-16"))
        extracted = self.root / "previously extracted.csv"
        extracted.write_text("start,end,duration_seconds,source_name,source_version\n"
                             "2026-11-01T10:11:00+00:00,2026-11-01T10:12:00+00:00,60,Colgate Synthetic,2.20.0\n",
                             encoding="utf-8")
        before = {path.name: path.read_bytes() for path in self.root.iterdir()}

        output = StringIO()
        with redirect_stdout(output):
            main(["--roster", str(self.roster), "--apple-health", "person-a", str(archive),
                  "--apple-health", "person-a", str(extracted)])
        text = output.getvalue()
        rows = list(csv.DictReader(StringIO(text)))

        self.assertEqual([(row["file"], row["source_line"], row["apple_health_record"],
                           row["apple_health_metadata_count"]) for row in rows],
                         [(str(archive), "", "2", "0"), (str(archive), "", "1", "2"),
                          (str(extracted), "2", "", "")])
        self.assertTrue(all(row["person"] == "person-a" and row["source"] == "Apple Health" for row in rows))
        self.assert_private_xml_data_excluded(text)
        self.assertEqual({path.name: path.read_bytes() for path in self.root.iterdir()}, before)
