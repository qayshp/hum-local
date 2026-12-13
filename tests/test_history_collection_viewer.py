from base64 import b64decode
from collections import Counter
import csv
import gc
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import SkipTest, TestCase
from unittest.mock import patch
from zipfile import ZipFile

try:
    import tkinter as tk
    from tkinter import ttk

    from hum_local import history_viewer
except ModuleNotFoundError as error:
    if error.name not in {"tkinter", "_tkinter"}:
        raise
    raise SkipTest("Tk is not installed") from error

from hum_local.checkups import add_checkup
from hum_local.history_collection import read_collection
from hum_local.transport import handle_alias
from test_timeline_archive import STAMP, classic, write_archive


FIXTURES = Path(__file__).parent / "fixtures"
DATE = "2026-11-09T08:12:04+00:00"


class CombinedHistoryWindowTests(TestCase):
    def setUp(self):
        gc.collect()  # Finalize earlier Tk roots on this thread, before any file-reader worker starts.
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.scratch = Path(self.enterContext(TemporaryDirectory()))
        self.window = history_viewer.HistoryWindow(self.root)
        self.error_dialog = "hum_local.history_viewer.messagebox.showerror"
        self.open_dialog = "hum_local.history_viewer.filedialog.askopenfilename"
        self.save_dialog = "hum_local.history_viewer.filedialog.asksaveasfilename"

    def wait_for_reader(self):
        deadline = monotonic() + 6
        while self.window.phone_request is not None and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.assertIsNone(self.window.phone_request, "History file-reader did not finish")

    def open_file(self, method, path, **options):
        with patch(self.open_dialog, return_value=str(path) if path else ""):
            method(**options)
        self.wait_for_reader()

    def save_file(self, method, path):
        with patch(self.save_dialog, return_value=str(path) if path else ""):
            method()

    def select(self, **fields):
        item, = [key for key, row in self.window.visible.items()
                 if all(str(row.get(field)) == str(value) for field, value in fields.items())]
        self.window.table.selection_set(item)
        self.window.show_detail()
        return self.window.visible[item]

    def history_files(self):
        first = self.scratch / "first brush.sqlite3"
        second = self.scratch / "second brush.sqlite3"
        frames = classic(), classic(STAMP + 3600)
        write_archive(first, "fictional-first-handle", frames[0])
        write_archive(second, "fictional-second-handle", frames[1])
        coach = self.scratch / "new coach backup.json"
        copyfile(FIXTURES / "portable-iphone-history.json", coach)
        realm = self.scratch / "recovered Colgate.jsonl"
        record = {
            "source": "iOS Realm", "table": "KLBrushing", "row": 7,
            "fields": {"profileObjectId": 550, "durationMs": 124010, "createdByUserAt": DATE,
                       "kmlJson": (FIXTURES / "native-processed-v1.json").read_text(encoding="utf-8")},
        }
        realm.write_text(json.dumps(record) + "\n", encoding="utf-8")
        health = self.scratch / "apple-health.zip"
        with ZipFile(health, "w") as archive:
            archive.writestr("apple_health_export/export.xml", (
                '<HealthData><Record type="HKCategoryTypeIdentifierToothbrushingEvent" '
                'sourceName="Fictional old app" sourceVersion="1" '
                'startDate="2026-11-09 00:12:04 -0800" endDate="2026-11-09 00:12:41 -0800"/>'
                '</HealthData>'
            ))
        return first, second, coach, realm, health, frames

    def test_combined_sources_export_the_correct_original_with_overlapping_receipt_ids(self):
        first, second, coach, realm, health, frames = self.history_files()
        inputs = (first, second, coach, realm, health)
        originals = {path: path.read_bytes() for path in inputs}
        with patch(self.error_dialog, side_effect=AssertionError("Unexpected history error")):
            self.open_file(self.window.open_archive, first)
            self.assertEqual(self.window.loaded_input, (first, history_viewer.HUM_ARCHIVE))
            self.open_file(self.window.open_archive, second, add=True)
            self.open_file(self.window.open_iphone_coach, coach, add=True)
            self.open_file(self.window.open_iphone, realm, add=True)
            self.open_file(self.window.open_apple_health, health, add=True)

            self.assertIsNone(self.window.loaded_input)
            self.assertEqual([path for path, _ in self.window.loaded_sources], list(inputs))
            self.assertEqual(Counter(row["source"] for row in self.window.visible.values()), {
                "stored Classic": 2, "iPhone coach observation": 2, "iPhone coach recording": 2,
                "iOS Realm": 1, "Apple Health": 1,
            })
            self.assertIn("Synthetic fixture.", "\n".join(self.window.import_notices))

            for archive, frame in zip((first, second), frames, strict=True):
                row_id, = [key for key, row in self.window.visible.items()
                           if row["source"] == "stored Classic" and archive.name in row["file"]]
                self.window.table.selection_set(row_id)
                self.window.show_detail()
                self.assertIn("(receipt 1)", self.window.detail.get())
                self.assertTrue(self.window.save_record_button.winfo_manager())
                output = self.scratch / (archive.stem + ".brush")
                self.save_file(self.window.export_recording, output)
                self.assertEqual(output.read_bytes(), frame)

            self.select(source="iPhone coach recording", coach_frame_suffix=".bin")
            coach_export = self.scratch / "coach original.bin"
            self.save_file(self.window.export_recording, coach_export)
            expected_frame = json.loads(coach.read_text(encoding="utf-8"))["recordings"][1]["frame_base64"]
            self.assertEqual(coach_export.read_bytes(), b64decode(expected_frame))

            realm_row = self.select(source="iOS Realm")
            self.assertEqual(realm_row["ios_duration_ms"], 124010)
            self.assertTrue(self.window.surface_button.winfo_manager())
            self.assertFalse(self.window.save_record_button.winfo_manager())
            self.select(source="Apple Health")
            self.assertFalse(self.window.save_record_button.winfo_manager())
        self.assertEqual({path: path.read_bytes() for path in inputs}, originals)

    def test_duplicate_refresh_cancel_and_failed_add_keep_existing_sources(self):
        first, _, _, realm, _, _ = self.history_files()
        with patch(self.error_dialog, side_effect=AssertionError("Unexpected history error")):
            self.open_file(self.window.open_archive, first)
            self.open_file(self.window.open_iphone, realm, add=True)
            self.open_file(self.window.open_iphone, None, add=True)
            self.assertEqual(len(self.window.visible), 2)
            sibling = self.scratch / "path abbreviation"
            sibling.mkdir()
            row = json.loads(realm.read_text(encoding="utf-8"))
            row["fields"]["durationMs"] = 72000
            realm.write_text(json.dumps(row) + "\n", encoding="utf-8")
            self.open_file(self.window.open_iphone, sibling / ".." / realm.name, add=True)
            self.assertEqual(len(self.window.loaded_sources), 2)
            self.assertEqual(len(self.window.visible), 2)
            self.assertEqual(self.select(source="iOS Realm")["ios_duration_ms"], 72000)

        before = list(self.window.records), self.window.loaded_sources
        bad = self.scratch / "not-health.xml"
        bad.write_text("<unfinished", encoding="utf-8")
        with patch(self.error_dialog) as error:
            self.open_file(self.window.open_apple_health, bad, add=True)
        error.assert_called_once()
        self.assertEqual((self.window.records, self.window.loaded_sources), before)

    def test_reassigned_handle_keeps_each_archives_person_in_combined_view(self):
        first, second = self.scratch / "old.db", self.scratch / "new.db"
        alias = handle_alias("shared")
        for path in (first, second):
            write_archive(path, "shared", classic())
        roster = self.scratch / "family.json"
        people = [{"id": "Fern", "handles": [{"id": alias}]},
                  {"id": "Moss", "handles": []}]
        roster.write_text(json.dumps({"people": people}), encoding="utf-8")
        with patch(self.error_dialog, side_effect=AssertionError("Unexpected history error")):
            self.open_file(self.window.open_archive, first)
            self.open_file(self.window.open_archive, second, add=True)
            self.open_file(self.window.open_roster, roster)
            self.assertEqual([row["person"] for row in self.window.records], [None, None])
            for person, archive in zip(people, (first, second)):
                person["archives"] = [{"file": archive.name, "handle_id": alias}]
            roster.write_text(json.dumps({"people": people}), encoding="utf-8")
            self.open_file(self.window.open_roster, roster)
            self.assertEqual([row["person"] for row in self.window.records], ["Fern", "Moss"])

    def test_roster_reload_and_saved_source_list_restore_sources_and_export_actions(self):
        first, _, _, realm, health, frames = self.history_files()
        roster = self.scratch / "roster.json"
        roster.write_text(json.dumps({"people": [
            {"id": "Fern", "handles": [], "archives": [
                {"file": str(first), "handle_id": handle_alias("fictional-first-handle")}]},
            {"id": "Moss", "handles": [], "ios_realm": [{"file": realm.name, "profile_object_id": 550}]},
        ]}), encoding="utf-8")
        with patch(self.error_dialog, side_effect=AssertionError("Unexpected history error")):
            self.open_file(self.window.open_archive, first)
            self.open_file(self.window.open_iphone, realm, add=True)
            self.open_file(self.window.open_apple_health, health, add=True)
            self.open_file(self.window.open_roster, roster)
            self.assertEqual(self.select(source="stored Classic")["person"], "Fern")
            self.assertEqual(self.select(source="iOS Realm")["person"], "Moss")
            self.assertFalse(self.select(source="Apple Health").get("person"))

            source_list = self.scratch / "family history.json"
            snapshot = self.window.loaded_sources
            self.save_file(self.window.save_source_list, source_list)
            self.assertEqual(read_collection(source_list), (snapshot, roster))
            fresh = tk.Toplevel(self.root)
            fresh.withdraw()
            self.addCleanup(fresh.destroy)
            self.window = history_viewer.HistoryWindow(fresh)
            self.open_file(self.window.open_saved_sources, source_list)
            self.assertEqual(self.window.loaded_sources, snapshot)
            self.assertEqual(self.window.roster, roster)
            self.assertEqual(self.select(source="iOS Realm")["person"], "Moss")
            self.assertEqual(self.select(source="stored Classic")["person"], "Fern")
            output = self.scratch / "after reopening.brush"
            self.save_file(self.window.export_recording, output)
            self.assertEqual(output.read_bytes(), frames[0])

        before = list(self.window.records), self.window.loaded_sources, self.window.roster
        health.unlink()
        with patch(self.error_dialog) as error:
            self.open_file(self.window.open_saved_sources, source_list)
        error.assert_called_once()
        self.assertEqual((self.window.records, self.window.loaded_sources, self.window.roster), before)

    def test_checkups_preserve_each_screenshot_origin_and_csv_cannot_claim_it(self):
        archives = [self.scratch / name for name in ("left.sqlite3", "right.sqlite3")]
        originals = [self.scratch / name for name in ("left.png", "right.png")]
        photo = tk.PhotoImage(master=self.root, width=2, height=2)
        records = zip(archives, originals, ("Fern", "Moss"), ("green", "blue"), strict=True)
        for archive, path, person, color in records:
            photo.put(color, to=(0, 0, 2, 2))
            photo.write(str(path), format="png")
            self.assertEqual(add_checkup(archive, screenshot=path, person=person, coverage="73"), 1)

        with patch(self.error_dialog, side_effect=AssertionError("Unexpected history error")):
            self.open_file(self.window.open_checkups, archives[0])
            self.open_file(self.window.open_checkups, archives[1], add=True)
            for person, original in zip(("Fern", "Moss"), originals, strict=True):
                self.select(checkup_person=person)
                output = self.scratch / f"saved screenshot {person}.png"
                self.save_file(self.window.export_screenshot, output)
                self.assertEqual(output.read_bytes(), original.read_bytes())

            screenshot_row = dict(self.select(checkup_person="Moss"))
            screenshot_row["checkup_person"] = "CSV only"
            report = self.scratch / "summary.csv"
            with report.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, list(screenshot_row))
                writer.writeheader()
                writer.writerow(screenshot_row)
            self.open_file(self.window.open_report, report, add=True)
            self.select(checkup_person="CSV only")
            self.assertFalse(self.window.save_image_button.winfo_manager())
            with patch(self.save_dialog) as save:
                self.window.export_screenshot()
            save.assert_not_called()

    def test_add_menu_opens_a_second_source_and_open_still_replaces(self):
        first, second, _, _, _, _ = self.history_files()
        with patch(self.error_dialog, side_effect=AssertionError("Unexpected history error")):
            self.open_file(self.window.open_archive, first)
            level = [self.root]
            menus = []
            while level:
                widget = level.pop()
                if isinstance(widget, ttk.Menubutton) and widget.cget("text") == "Add source":
                    menus.append(self.root.nametowidget(widget.cget("menu")))
                level.extend(widget.winfo_children())
            menu, = menus
            index = next(index for index in range(menu.index("end") + 1)
                         if menu.type(index) == "command"
                         and "archive" in menu.entrycget(index, "label").lower()
                         and "check-up" not in menu.entrycget(index, "label").lower())
            with patch(self.open_dialog, return_value=str(second)):
                menu.invoke(index)
            self.wait_for_reader()
            self.assertEqual(len(self.window.visible), 2)
            self.open_file(self.window.open_archive, second)
            self.assertEqual(len(self.window.visible), 1)
            self.assertEqual(self.window.loaded_input, (second, history_viewer.HUM_ARCHIVE))
