import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

from hum_local.timeline import timeline


class FamilyTimeline(unittest.TestCase):
    def test_duplicate_peek_and_independent_profiles(self):
        body = bytes.fromhex("04010b000000 01000000 00 0a00 f401 0200")
        record = body + zlib.crc32(body).to_bytes(4, "little")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("blue", "green"):
                folder = root / name
                folder.mkdir()
                (folder / "one.brush").write_bytes(record)
                (folder / "repeat.brush").write_bytes(record)
            rows = timeline(root)
        self.assertEqual([(r[0], r[2]) for r in rows], [("blue", 4.0), ("green", 4.0)])

    def test_observed_interruption_and_alias_check(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "blue"
            folder.mkdir()
            path = folder / "session.jsonl"
            first = dict(event="coach", kind="started", utc="2025-01-01T00:00:00+00:00",
                         profile="blue", elapsed_seconds=0)
            last = dict(first, kind="interrupted", elapsed_seconds=17)
            path.write_text("\n".join(map(json.dumps, [first, last])))
            self.assertEqual(timeline(root)[0][2:5], (17, "observed motor", "interrupted"))
            path.write_text(json.dumps(dict(first, profile="green")))
            with self.assertRaisesRegex(ValueError, "alias"):
                timeline(root)
