from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from hum_local.consolidation import HistoryStore
from hum_local.consolidation_demo import CLASSIC


class ReadOnlyHistoryTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "History #1.sqlite"

    def test_never_creates_or_initializes_a_database(self):
        with self.assertRaisesRegex(ValueError, "read-only"):
            HistoryStore(self.path, create=True, read_only=True)
        with self.assertRaises(sqlite3.OperationalError):
            HistoryStore(self.path, read_only=True)
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "consolidated history"):
            HistoryStore(self.path, read_only=True)
        self.assertEqual(self.path.read_bytes(), b"")

    def test_reads_validated_snapshot_and_refuses_changes(self):
        bundle = self.root / "history.zip"
        with HistoryStore(self.path, create=True) as writer:
            key = writer.import_bytes(CLASSIC, kind="frame", installation="desk", handle="blue")
            expected = writer.snapshot()
            writer.export(bundle)
        original = self.path.read_bytes()
        with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
            with HistoryStore(self.path, read_only=True) as reader:
                self.assertTrue(connect.call_args.args[0].endswith("?mode=ro"))
                self.assertTrue(connect.call_args.kwargs["uri"])
                self.assertEqual(reader._db.execute("PRAGMA query_only").fetchone(), (1,))
                self.assertEqual(reader.snapshot(), expected)
                self.assertEqual(reader.source_bytes(key), CLASSIC)
                state, objects = reader.collection()
                self.assertEqual(set(state["sources"]), {key})
                self.assertEqual(list(objects.values()), [CLASSIC])
                with self.assertRaisesRegex(PermissionError, "read-only"):
                    reader.restore_collection(state, objects)
                with self.assertRaisesRegex(PermissionError, "read-only"):
                    reader.import_bytes(CLASSIC, kind="frame", installation="desk", handle="other")
                with self.assertRaisesRegex(PermissionError, "read-only"):
                    reader.assign(next(iter(expected["receipts"])), None, review={})
                with self.assertRaisesRegex(PermissionError, "read-only"):
                    reader.restore(bundle)
                self.assertEqual(reader.snapshot(), expected)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(set(self.root.iterdir()), {self.path, bundle})

    def test_rejects_inconsistent_history_index(self):
        with HistoryStore(self.path, create=True) as writer:
            writer.import_bytes(CLASSIC, kind="frame", installation="desk", handle="blue")
            writer._db.execute("DELETE FROM history WHERE category='sessions'")
        with HistoryStore(self.path, read_only=True) as reader:
            with self.assertRaisesRegex(ValueError, "index disagrees"):
                reader.snapshot()
