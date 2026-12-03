from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from hum_local.checkups import add_checkup, read_checkups, save_screenshot, save_screenshots_zip


class CheckupArchive(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.archive = self.root / "private check-ups.sqlite3"

    def screenshot(self, name, contents):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        return path

    def test_retains_dates_blank_fields_and_zero_measurements(self):
        first = self.screenshot("front.PNG", b"first fictional view")
        second = self.screenshot("inside.jpg", b"second fictional view")
        third = self.screenshot("outside.jpeg", b"third fictional view")

        self.assertEqual(add_checkup(self.archive, screenshot=first, recorded_at="2026-12-03T08:00:12-08:00",
                                     person=" Person One ", duration="0:00", coverage="0%"), 1)
        add_checkup(self.archive, screenshots=(second,), recorded_at="2026-12-04", duration="2:05")
        add_checkup(self.archive, screenshot=third, recorded_at="2026-12-04 18:00", duration="126.5",
                    coverage="98.5 %")
        before = self.archive.read_bytes()

        first_row, second_row, third_row = read_checkups(self.archive)
        self.assertEqual(first_row, {"id": 1, "person": "Person One", "recorded_at": "2026-12-03T08:00:12-08:00",
                                     "duration_seconds": 0, "coverage_percent": 0,
                                     "screenshot_name": "front.PNG", "screenshot_count": 1})
        self.assertEqual((second_row["person"], second_row["recorded_at"], second_row["duration_seconds"],
                          second_row["coverage_percent"]), (None, "2026-12-04", 125, None))
        self.assertEqual((third_row["recorded_at"], third_row["duration_seconds"], third_row["coverage_percent"]),
                         ("2026-12-04 18:00", 126.5, 98.5))
        self.assertEqual(self.archive.read_bytes(), before)

    def test_multi_view_exports_original_bytes_under_distinct_names(self):
        front_bytes, back_bytes, edge_bytes = b"fictional front view", b"fictional back view", b"fictional edge view"
        front = self.screenshot("front/IMG.PNG", front_bytes)
        back = self.screenshot("back/IMG.PNG", back_bytes)
        edge = self.screenshot("side/IMG.HEIF", edge_bytes)
        row_id = add_checkup(self.archive, screenshot=front, screenshots=(back, edge))
        front.unlink()
        self.assertEqual([(row["screenshot_name"], row["screenshot_count"]) for row in read_checkups(self.archive)],
                         [("IMG.PNG", 3)])
        archive_original = self.archive.read_bytes()

        single_output = self.root / "original.png"
        save_screenshot(self.archive, row_id, single_output)
        self.assertEqual(single_output.read_bytes(), front_bytes)
        zip_output = self.root / "views.zip"
        save_screenshots_zip(self.archive, row_id, zip_output)
        with ZipFile(zip_output) as exported:
            members = exported.namelist()
            self.assertEqual(members, ["01-IMG.png", "02-IMG.png", "03-IMG.heif"])
            self.assertEqual([exported.read(name) for name in members], [front_bytes, back_bytes, edge_bytes])
        for save, path in ((save_screenshot, single_output), (save_screenshots_zip, zip_output)):
            with self.subTest(path=path.name):
                existing = path.read_bytes()
                with self.assertRaises(FileExistsError):
                    save(self.archive, row_id, path)
                self.assertEqual(path.read_bytes(), existing)
        self.assertEqual(self.archive.read_bytes(), archive_original)

    def test_duplicate_view_rejects_the_whole_checkup(self):
        original = self.screenshot("front.jpg", b"fictional front view")
        duplicate = self.screenshot("copy.jpg", b"fictional front view")
        novel = self.screenshot("side.heic", b"fictional side view")
        add_checkup(self.archive, screenshot=original)
        before = self.archive.read_bytes()

        with self.assertRaisesRegex(ValueError, "already in this archive"):
            add_checkup(self.archive, screenshots=(novel, duplicate))

        self.assertEqual(self.archive.read_bytes(), before)
        self.assertEqual(len(read_checkups(self.archive)), 1)
        self.assertEqual(add_checkup(self.archive, screenshot=novel), 2)

    def test_bad_entries_do_not_create_an_archive(self):
        valid = self.screenshot("front.png", b"fictional screenshot")
        empty = self.screenshot("empty.jpg", b"")
        wrong_type = self.screenshot("unsupported.webp", b"different format")
        for fields, message in (
            ({"recorded_at": "2026-02-30", "screenshot": valid}, "ISO"),
            ({"duration": "1:99", "screenshot": valid}, "m:ss"),
            ({"coverage": "100.0000000000000001", "screenshot": valid}, "0 to 100"),
            ({"coverage": "NaN", "screenshot": valid}, "0 to 100"),
            ({"screenshot": empty}, "empty"),
            ({"screenshot": wrong_type}, "PNG"),
            ({"screenshot": self.root / "missing.png"}, "existing"),
            ({"screenshots": (valid, valid)}, "more than once"),
            ({}, "at least one"),
        ):
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, message):
                add_checkup(self.archive, **fields)
        with patch("hum_local.checkups.MAX_SCREENSHOT_BYTES", 8), self.assertRaisesRegex(ValueError, "exceeds"):
            add_checkup(self.archive, screenshot=valid)
        self.assertFalse(self.archive.exists())

    def test_verifies_each_screenshot_before_publishing(self):
        first = self.screenshot("front.png", b"fictional front view")
        second = self.screenshot("side.png", b"fictional side view")
        row_id = add_checkup(self.archive, screenshots=(first, second))
        with closing(sqlite3.connect(self.archive)) as db, db:
            db.execute("UPDATE checkup_view SET image = ? WHERE position = 2", (b"changed image",))
        target = self.root / "views.zip"

        with self.assertRaisesRegex(ValueError, "view 2 failed screenshot verification"):
            save_screenshots_zip(self.archive, row_id, target)
        self.assertFalse(target.exists())
        with closing(sqlite3.connect(self.archive)) as db, db:
            db.execute("UPDATE checkup_view SET sha256 = ? WHERE position = 1", ("0" * 64,))
        single = self.root / "original.png"
        with self.assertRaisesRegex(ValueError, "view 1 failed screenshot verification"):
            save_screenshot(self.archive, row_id, single)
        self.assertFalse(single.exists())

    def test_rejects_unrelated_database_without_changing_it(self):
        with self.assertRaisesRegex(ValueError, "check-up archive"):
            read_checkups(self.archive)
        self.assertFalse(self.archive.exists())
        with closing(sqlite3.connect(self.archive)) as db, db:
            db.execute("CREATE TABLE unrelated (id INTEGER)")
        before = self.archive.read_bytes()

        with self.assertRaisesRegex(ValueError, "supported Hum Local check-up archive"):
            read_checkups(self.archive)
        image = self.screenshot("one.png", b"fictional screenshot")
        with self.assertRaisesRegex(ValueError, "supported Hum Local check-up archive"):
            add_checkup(self.archive, screenshot=image)
        self.assertEqual(self.archive.read_bytes(), before)
