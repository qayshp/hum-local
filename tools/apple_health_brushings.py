"""Export toothbrushing intervals from an Apple Health XML file or export ZIP."""

import argparse
import csv
import os
import sys
import tempfile
import xml.sax
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path, PurePosixPath
from xml.sax.handler import ContentHandler


TYPE = "HKCategoryTypeIdentifierToothbrushingEvent"
FIELDS = ("start", "end", "duration_seconds", "source_name", "source_version")


@contextmanager
def open_export(path):
    if path.suffix.casefold() == ".zip" or zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            matches = [entry for entry in archive.infolist()
                       if PurePosixPath(entry.filename).name == "export.xml" and not entry.is_dir()]
            if len(matches) != 1:
                raise ValueError(f"expected one export.xml in the ZIP, found {len(matches)}")
            with archive.open(matches[0]) as xml_file:
                yield xml_file
    else:
        with path.open("rb") as xml_file:
            yield xml_file


class BrushingHandler(ContentHandler):
    def __init__(self, writer, source):
        super().__init__()
        self.writer = writer
        self.source = source.casefold()
        self.written = 0
        self.seen = 0
        self.root = None

    def startElement(self, name, attrs):
        if self.root is None:
            self.root = name
            if name != "HealthData":
                raise ValueError("expected Apple Health export.xml with a HealthData root")
        if name != "Record" or attrs.get("type") != TYPE:
            return
        self.seen += 1
        source_name = attrs.get("sourceName", "")
        if self.source not in source_name.casefold():
            return

        try:
            start, end = (datetime.fromisoformat(attrs[key]) for key in ("startDate", "endDate"))
            if start.utcoffset() is None or end.utcoffset() is None or end < start:
                raise ValueError()
        except (KeyError, ValueError) as error:
            raise ValueError(f"invalid dates on toothbrushing record {self.seen}") from error

        seconds = f"{(end - start).total_seconds():.6f}".rstrip("0").rstrip(".")
        self.writer.writerow((start.isoformat(), end.isoformat(), seconds,
                              source_name, attrs.get("sourceVersion", "")))
        self.written += 1


def export_brushings(input_path, output_path, source=""):
    if input_path.resolve() == output_path.resolve():
        raise ValueError("choose a CSV destination different from the input")
    # Publish the CSV only after the entire XML has been parsed successfully.
    with open_export(input_path) as xml_file, tempfile.TemporaryDirectory(dir=output_path.parent) as tmp:
        staged = Path(tmp) / "brushings.csv"
        with staged.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(FIELDS)
            handler = BrushingHandler(writer, source)
            xml.sax.parse(xml_file, handler)
        os.replace(staged, output_path)
    return handler.written, handler.seen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Apple Health export ZIP or export.xml")
    parser.add_argument("output", type=Path, help="destination CSV")
    parser.add_argument("--source", default="", help="case-insensitive substring of Apple's sourceName")
    args = parser.parse_args()
    try:
        written, seen = export_brushings(args.input, args.output, args.source)
    except (ValueError, OSError, xml.sax.SAXException, zipfile.BadZipFile, RuntimeError) as error:
        parser.exit(1, f"Export failed: {error}\n")
    print(f"Wrote {written} of {seen} toothbrushing records.", file=sys.stderr)


if __name__ == "__main__":
    main()
