"""Export toothbrushing intervals from an Apple Health XML file or export ZIP."""

import argparse
import csv
import json
import os
import sys
import tempfile
import xml.sax
import zipfile
import zlib
from contextlib import ExitStack, contextmanager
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
    def __init__(self, source, consume, include_metadata):
        super().__init__()
        self.consume = consume
        self.source = source.casefold()
        self.include_metadata = include_metadata
        self.written = 0
        self.seen = 0
        self.root = None
        self.depth = 0
        self.pending = {}

    def startElement(self, name, attrs):
        self.depth += 1
        if self.root is None:
            self.root = name
            if name != "HealthData":
                raise ValueError("expected Apple Health export.xml with a HealthData root")
        if name == "MetadataEntry" and self.include_metadata and self.depth - 1 in self.pending:
            _, record = self.pending[self.depth - 1]
            record["metadata_entries"].append({"key": attrs.get("key"), "value": attrs.get("value")})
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
        row = (start.isoformat(), end.isoformat(), seconds, source_name, attrs.get("sourceVersion", ""))
        self.pending[self.depth] = self.seen, dict(zip(FIELDS, row), metadata_entries=[])

    def endElement(self, name):
        if self.depth in self.pending:
            self.consume(*self.pending.pop(self.depth))
            self.written += 1
        self.depth -= 1


def _parse(path, source, consume, *, include_metadata):
    handler = BrushingHandler(source, consume, include_metadata)
    try:
        with open_export(path) as stream:
            xml.sax.parse(stream, handler)
    except xml.sax.SAXParseException as error:
        raise ValueError(f"{path.name}: malformed Apple Health XML at line "
                         f"{error.getLineNumber()}, column {error.getColumnNumber()}") from error
    except (zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as error:
        raise ValueError(f"{path.name}: unable to read export.xml from the ZIP") from error
    except LookupError as error:
        raise ValueError(f"{path.name}: unsupported XML encoding") from error
    except ValueError as error:
        raise ValueError(f"{path.name}: {error}") from error
    return handler.written, handler.seen


def read_health_export(path: Path, *, source: str = "") -> list[tuple[int, dict]]:
    """Read matching toothbrushing records, numbered before applying the source filter."""
    records = []
    try:
        _parse(path, source, lambda ordinal, row: records.append((ordinal, row)), include_metadata=True)
    except OSError as error:
        raise OSError(f"{path.name}: {error.strerror or 'could not read Apple Health export'}") from error
    return records


def export_brushings(input_path, output_path, source="", *, metadata_path=None):
    source_file = input_path.resolve()
    csv_file = output_path.resolve()
    if source_file == csv_file:
        raise ValueError("choose a CSV destination different from the input")
    if metadata_path is not None:
        if metadata_path.resolve() in (source_file, csv_file):
            raise ValueError("choose a metadata destination different from the input and CSV")
        if metadata_path.exists():
            raise FileExistsError(f"choose a new metadata destination: {metadata_path}")

    # Stage both outputs until the complete XML has been parsed successfully.
    with ExitStack() as staging:
        tmp = staging.enter_context(tempfile.TemporaryDirectory(dir=output_path.parent))
        staged_csv = Path(tmp) / "brushings.csv"
        staged_metadata = None
        if metadata_path is not None:
            tmp = staging.enter_context(tempfile.TemporaryDirectory(dir=metadata_path.parent))
            staged_metadata = Path(tmp) / "brushing-metadata.jsonl"
        with ExitStack() as streams:
            csv_stream = streams.enter_context(staged_csv.open("w", encoding="utf-8", newline=""))
            metadata_stream = (streams.enter_context(staged_metadata.open("w", encoding="utf-8"))
                               if staged_metadata is not None else None)
            writer = csv.writer(csv_stream)
            writer.writerow(FIELDS)
            def write_row(ordinal, row):
                writer.writerow(row[field] for field in FIELDS)
                if metadata_stream is not None:
                    print(json.dumps(row, ensure_ascii=False), file=metadata_stream)

            counts = _parse(input_path, source, write_row, include_metadata=metadata_stream is not None)
        if staged_metadata is not None:
            if os.name == "nt":
                staged_metadata.rename(metadata_path)
            else:
                os.link(staged_metadata, metadata_path)
        os.replace(staged_csv, output_path)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Apple Health export ZIP or export.xml")
    parser.add_argument("output", type=Path, help="destination CSV")
    parser.add_argument("--source", default="", help="case-insensitive substring of Apple's sourceName")
    parser.add_argument("--metadata-jsonl", type=Path, help="also preserve matching toothbrushing metadata in a new private file")
    args = parser.parse_args()
    try:
        written, seen = export_brushings(args.input, args.output, args.source, metadata_path=args.metadata_jsonl)
    except (ValueError, OSError, xml.sax.SAXException, zipfile.BadZipFile, RuntimeError) as error:
        parser.exit(1, f"Export failed: {error}\n")
    print(f"Wrote {written} of {seen} toothbrushing records.", file=sys.stderr)


if __name__ == "__main__":
    main()
