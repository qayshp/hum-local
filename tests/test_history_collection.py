import json
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from hum_local.history_collection import (FORMAT, HUM_ARCHIVE, IPHONE_COACH, IPHONE_EXPORT, MAX_BYTES,
                                         read_collection, save_collection)


class HistoryCollectionTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.folder / "family list.json"

    def document(self, entries, **fields):
        document = {"format": FORMAT, "version": 1, "sources": entries, **fields}
        self.path.write_text(json.dumps(document), encoding="utf-8")

    def test_private_source_list_keeps_relative_paths_and_explicit_types(self):
        home = self.folder / "History"
        home.mkdir()
        archive, realm, roster = (home / name for name in ("Saved/archivé.db", "Original app.jsonl", "roster.json"))
        existing_external = self.folder / "other phone.json"
        source_list = home / "family.json"
        sources = ((archive, HUM_ARCHIVE), (realm, IPHONE_EXPORT), (existing_external, IPHONE_COACH))
        save_collection(source_list, sources, roster)

        payload = json.loads(source_list.read_text(encoding="utf-8"))
        self.assertEqual(payload["sources"], [
            {"kind": HUM_ARCHIVE, "path": "Saved/archivé.db"},
            {"kind": IPHONE_EXPORT, "path": "Original app.jsonl"},
            {"kind": IPHONE_COACH, "path": existing_external.resolve().as_posix()},
        ])
        self.assertEqual(payload["roster"], "roster.json")
        self.assertEqual(read_collection(source_list), (sources, roster))

        moved = self.folder / "Moved history"
        home.rename(moved)
        moved_sources = ((moved / "Saved/archivé.db", HUM_ARCHIVE),
                         (moved / "Original app.jsonl", IPHONE_EXPORT), (existing_external, IPHONE_COACH))
        self.assertEqual(read_collection(moved / source_list.name), (moved_sources, moved / "roster.json"))

    def test_rewrites_a_saved_list_and_preserves_other_files(self):
        first, second = self.folder / "first.json", self.folder / "second.json"
        save_collection(self.path, [(first, IPHONE_COACH)])
        save_collection(self.path, [(second, IPHONE_EXPORT)])
        self.assertEqual(read_collection(self.path), (((second, IPHONE_EXPORT),), None))

        second.write_bytes(b'{"original":true}')
        with self.assertRaisesRegex(ValueError, "new file or an existing"):
            save_collection(second, [(first, IPHONE_COACH)])
        with self.assertRaisesRegex(ValueError, "separate from"):
            save_collection(self.path, [(self.path, IPHONE_COACH)])
        with self.assertRaisesRegex(ValueError, "separate from"):
            save_collection(self.path, [(first, IPHONE_COACH)], self.path)
        self.assertEqual(second.read_bytes(), b'{"original":true}')
        self.assertEqual(read_collection(self.path), (((second, IPHONE_EXPORT),), None))
        self.assertFalse(list(self.folder.glob(".hum-history-list-*")))

    def test_rejects_malformed_documents_and_duplicate_canonical_sources(self):
        valid = {"kind": HUM_ARCHIVE, "path": "archive.db"}
        for entries, fields in (
            ([], {}),
            ([valid], {"version": True}),
            ([valid], {"version": 2}),
            ([valid], {"format": "other"}),
            ([valid], {"roster": ["roster.json"]}),
            ([valid], {"extra": "other file metadata"}),
            ([dict(valid, kind="unknown")], {}),
            ([dict(valid, path="")], {}),
            ([dict(valid, path="a\0b")], {}),
            ([valid, dict(valid, path=f"folder/../{valid['path']}")], {}),
            ([dict(valid, path=self.path.as_posix())], {}),
        ):
            with self.subTest(entries=entries, fields=fields):
                self.document(entries, **fields)
                with self.assertRaises(ValueError):
                    read_collection(self.path)

        self.path.write_text('{"format":"ignored", "format":"hum-local-history-collection"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "repeats"):
            read_collection(self.path)
        self.path.write_bytes(b" " * (MAX_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "1 MiB"):
            read_collection(self.path)

    def test_an_existing_source_list_changed_during_save_is_preserved(self):
        first = self.folder / "first.json"
        save_collection(self.path, [(first, IPHONE_COACH)])
        external = b'{"original":"external edit during save"}'

        def changed(*args, **kwargs):
            self.path.write_bytes(external)
            return NamedTemporaryFile(*args, **kwargs)

        with patch("hum_local.history_collection.NamedTemporaryFile", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "changed"):
                save_collection(self.path, [(self.folder / "next.json", IPHONE_COACH)])
        self.assertEqual(self.path.read_bytes(), external)
        self.assertFalse(list(self.folder.glob(".hum-history-list-*")))

    def test_new_destination_created_while_saving_is_preserved(self):
        def competing(*args, **kwargs):
            self.path.write_bytes(b"another writer")
            return NamedTemporaryFile(*args, **kwargs)

        with patch("hum_local.history_collection.NamedTemporaryFile", side_effect=competing):
            with self.assertRaises(FileExistsError):
                save_collection(self.path, [(self.folder / "backup.json", IPHONE_COACH)])
        self.assertEqual(self.path.read_bytes(), b"another writer")
        self.assertFalse(list(self.folder.glob(".hum-history-list-*")))
