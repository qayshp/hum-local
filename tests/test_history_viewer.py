from base64 import b64decode
import csv
from contextlib import closing
import gc
import json
from pathlib import Path
from shutil import copyfile
import sqlite3
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import SkipTest, TestCase
from unittest.mock import patch
from zipfile import ZipFile

try:
    import tkinter as tk

    from hum_local.history_viewer import HistoryWindow, read_report
except ModuleNotFoundError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    raise SkipTest("Tk is not installed") from exc


BASE_FIELDS = ("profile", "start_utc", "active_seconds", "source", "status", "file")
START = "2026-11-09T08:12:04+00:00"
COACH_FIXTURE = Path(__file__).parent / "fixtures" / "portable-iphone-history.json"


def write_report(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fieldnames)
        writer.writerows(rows)


def record(source, *, person="", profile="", start=START, active="", status="cached", **metadata):
    return {
        "profile": profile, "start_utc": start, "active_seconds": active, "source": source,
        "status": status, "file": "synthetic.csv", "person": person, **metadata,
    }


class HistoryReportReader(TestCase):
    def test_combines_native_coach_backup_with_apple_health_without_guessing_owners(self):
        from hum_local.timeline import report_columns, timeline

        with TemporaryDirectory() as directory:
            health = Path(directory) / "phone-health.jsonl"
            health.write_text(json.dumps(dict(start=START, end="2026-11-09T08:12:41+00:00",
                                              duration_seconds=37, source_name="Synthetic", source_version="1")) + "\n",
                              encoding="utf-8")
            notices = []
            rows = timeline(None, iphone_coach=COACH_FIXTURE, apple_health=[(None, health)],
                            on_coach_warning=notices.append)
        fields = report_columns(iphone_coach=True, apple_health=True)
        records = [dict(zip(fields, row, strict=True)) for row in rows]
        self.assertEqual(len(records), 5)
        self.assertEqual(notices, ["Synthetic fixture."])
        observed = [row for row in records if row["source"] == "iPhone coach observation"]
        self.assertEqual([row["person"] for row in observed], ["Robin", None])
        self.assertEqual([row["active_seconds"] for row in observed], [35.25, 24.75])
        self.assertEqual(records[-1]["apple_health_elapsed_seconds"], "37")
        self.assertIsNone(records[-1]["person"])

    def test_reads_generated_columns_and_preserves_metadata_as_text(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "family.csv"
            fields = (*BASE_FIELDS, "person", "ios_duration_ms")
            values = ("", "", "", "iOS Realm", "cached", "phone, export.jsonl", "Person Á", "124010")
            write_report(path, fields, [values])
            self.assertEqual(read_report(path), [dict(zip(fields, values))])

    def test_rejects_missing_duplicate_and_wrong_width_columns(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "family.csv"
            good_row = ("teal", START, "90", "observed motor", "ended", "live.jsonl")
            for fields, row in (
                (BASE_FIELDS[:-1], good_row[:-1]),
                ((*BASE_FIELDS, "profile"), (*good_row, "teal")),
                (BASE_FIELDS, good_row[:-1]),
                (BASE_FIELDS, (*good_row, "unexpected")),
            ):
                with self.subTest(fields=fields, row=row), self.assertRaises(ValueError):
                    write_report(path, fields, [row])
                    read_report(path)


class HistoryWindowIntegration(TestCase):
    def setUp(self):
        gc.collect()  # Finalize old Tk test windows on the main thread before starting a file reader.
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()

    def visible_rows(self):
        return [self.window.table.item(item, "values") for item in self.window.table.get_children()]

    def apply_filters(self, person, source):
        self.window.person_filter.set(person)
        self.window.source_filter.set(source)
        self.window.refresh()

    def test_weekly_recaps_open_and_save_from_the_history_window(self):
        from email.message import EmailMessage

        from hum_local.weekly_email import read_recaps_csv

        self.window = HistoryWindow(self.root)
        self.window.load_records([record("stored legacy", active="20")], "Existing sessions")
        initial_rows = self.visible_rows()
        message = EmailMessage()
        message["Subject"] = "Your results are in! Let's see how you did"
        message["Message-ID"] = "<weekly-test@example.invalid>"
        message.set_content(
            "<p>Week of 4/6/2025 - 4/13/2025 . .</p><p>62% average coverage</p>"
            "<p>1:05 average duration (mins)</p><p>17 smile points earned</p>"
            "<p>1.7 average frequency (per day)</p><p>11 offline brushings</p><p>1 brushing activities</p>",
            subtype="html",
        )
        with TemporaryDirectory() as directory:
            source = Path(directory) / "recap.eml"
            source.write_bytes(message.as_bytes())
            with (
                patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(source)),
                patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError),
            ):
                recap = self.window.open_weekly_recaps()
                deadline = monotonic() + 5
                while recap.poll is not None and monotonic() < deadline:
                    self.root.update()
                    sleep(0.01)
            row, = recap.table.get_children()
            self.assertEqual(recap.table.item(row, "values"),
                             ("2025-04-06 to 2025-04-13", "62%", "1:05", "1.7", "17", "11", "1"))
            self.assertEqual(self.visible_rows(), initial_rows)
            output = Path(directory) / "recaps.csv"
            with patch("hum_local.history_viewer.filedialog.asksaveasfilename", return_value=str(output)):
                recap.save_csv()
            self.assertEqual(read_recaps_csv(output), recap.recaps)

    def test_opens_native_coach_backup_and_exports_unfamiliar_original(self):
        self.window = HistoryWindow(self.root)
        original = COACH_FIXTURE.read_bytes()
        unknown = json.loads(original)["recordings"][1]
        with (
            patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(COACH_FIXTURE)),
            patch("hum_local.history_viewer.messagebox.showerror") as showerror,
        ):
            self.window.open_iphone_coach()
            deadline = monotonic() + 5
            while self.window.phone_request and monotonic() < deadline:
                self.root.update()
                sleep(0.02)
            showerror.assert_not_called()
        self.assertEqual(len(self.visible_rows()), 4)
        self.assertIn("Synthetic fixture.", self.window.detail.get())
        self.apply_filters("Unassigned", "iPhone coach recording")
        self.assertEqual(len(self.visible_rows()), 1)
        (selection,) = self.window.table.get_children()
        self.window.table.selection_set(selection)
        self.window.show_detail()
        self.assertIn("Saved to the iPhone", self.window.detail.get())
        self.assertEqual(self.window.save_record_button.winfo_manager(), "pack")
        with TemporaryDirectory() as directory:
            output = Path(directory) / "original.bin"
            with patch("hum_local.history_viewer.filedialog.asksaveasfilename", return_value=str(output)):
                self.window.export_recording()
            self.assertEqual(output.read_bytes(), b64decode(unknown["frame_base64"]))
        self.assertEqual(COACH_FIXTURE.read_bytes(), original)

    def test_opens_saved_android_database_and_wal_with_surface_times(self):
        from test_android_room import FIXTURE, INSERT, TABLE

        with TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "source.db"
            database = base / "com.kolibree.sdkws.db"
            wal = database.with_name(database.name + "-wal")
            roster = base / "roster.json"
            processed = json.loads(FIXTURE.read_text(encoding="utf-8"))
            processed.pop("UpIncInt")
            with closing(sqlite3.connect(source)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("PRAGMA wal_autocheckpoint=0")
                db.execute(TABLE)
                db.commit()
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                db.execute(INSERT, (5, 17, json.dumps(processed), 1, "synthetic-session"))
                db.commit()
                copyfile(source, database)
                copyfile(source.with_name(source.name + "-wal"), wal)
            original = tuple(path.read_bytes() for path in (database, wal))
            roster.write_text(json.dumps({"people": [{"id": "Alex", "handles": [], "android_room": [
                {"file": database.name, "profile_id": 17}]}]}), encoding="utf-8")
            self.window = HistoryWindow(self.root, roster=roster)
            with (
                patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(database)),
                patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError),
            ):
                self.window.open_android()
                deadline = monotonic() + 5
                while self.window.phone_request is not None and monotonic() < deadline:
                    self.root.update()
                    sleep(0.01)
            self.assertIsNotNone(self.window.loaded_input)
            visible, = self.visible_rows()
            self.assertTrue({"Alex", "Android Room", "1m 30s", "15 surfaces"}.issubset(visible))
            self.window.table.selection_set(self.window.table.get_children()[0])
            self.window.show_detail()
            self.assertIn("Room row 5", self.window.detail.get())
            self.assertIn("Marked deleted in the app cache", self.window.detail.get())
            self.assertEqual(self.window.surface_button.winfo_manager(), "pack")
            table = self.window.show_surfaces()
            self.addCleanup(table.winfo_toplevel().destroy)
            timings = {row[0]: row[1:] for item in table.get_children() if (row := table.item(item, "values"))}
            self.assertEqual(len(timings), 16)
            self.assertEqual(timings["Lower left molars, chewing"], ("2.5 s", "5 s", "1"))
            self.assertEqual(timings["Lower left molars, outer"], ("0 s", "5 s", "0"))
            self.assertEqual(timings["Upper front teeth, inner"], ("—", "—", "—"))
            self.assertEqual(tuple(path.read_bytes() for path in (database, wal)), original)
            self.assertFalse(database.with_name(database.name + "-shm").exists())

    def test_shows_saved_iphone_surfaces_and_hides_panel_for_undecoded_row(self):
        from test_android_room import FIXTURE

        with TemporaryDirectory() as directory:
            path = Path(directory) / "iphone.jsonl"
            partial = json.loads(FIXTURE.read_text(encoding="utf-8"))
            partial.pop("UpIncInt")
            rows = (
                dict(source="iOS Realm", table="KLBrushing", row=1, fields={"kmlJson": json.dumps(partial)}),
                dict(source="iOS Realm", table="KLBrushing", row=2, fields={"kmlJson": "unverified format"}),
            )
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            self.window = HistoryWindow(self.root)
            with patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(path)):
                self.window.open_iphone()
            covered = {row["ios_realm_row"]: item for item, row in self.window.visible.items()}
            self.window.table.selection_set(covered[1])
            self.window.show_detail()
            self.assertIn("15 surfaces have saved time data", self.window.detail.get())
            self.assertEqual(self.window.surface_button.winfo_manager(), "pack")
            self.window.table.selection_set(covered[2])
            self.window.show_detail()
            self.assertIn("could not decode", self.window.detail.get())
            self.assertFalse(self.window.surface_button.winfo_manager())

    def test_opens_watch_database_and_labels_elapsed_and_reported_duration_separately(self):
        from hum_local.history_viewer import WATCH_CORE
        from hum_local.watch_history import WATCH_SOURCE
        from test_watch_history import HEALTH_UUID, PAYLOAD, make_watch_store

        with TemporaryDirectory() as directory:
            base = Path(directory)
            current = base / "watch3.sqlite"
            previous = base / "watch1.sqlite"
            make_watch_store(current, version=3)
            make_watch_store(previous, version=1)
            roster = base / "roster.json"
            roster.write_text(json.dumps({"people": [{"id": "Alex", "handles": [], "watch_coredata": [
                {"file": current.name, "profile_remote_id": 8765}]}]}), encoding="utf-8")
            self.window = HistoryWindow(self.root, roster=roster)
            for path, person, elapsed in ((current, "Alex", "1m 0.25s"), (previous, "Unassigned", "—")):
                with patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(path)), \
                     patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError):
                    self.window.open_watch()
                    deadline = monotonic() + 5
                    while self.window.phone_request is not None and monotonic() < deadline:
                        self.root.update()
                        sleep(0.01)
                self.assertEqual(self.window.loaded_input, (path, WATCH_CORE))
                visible, = self.visible_rows()
                self.assertEqual(visible[1:], (person, elapsed, WATCH_SOURCE, "—"))
                self.window.table.selection_set(self.window.table.get_children()[0])
                self.window.show_detail()
                detail = self.window.detail.get()
                self.assertIn("Watch reported duration · 123 (unit unverified)", detail)
                self.assertIn(f"Saved Watch payload · {len(PAYLOAD)} bytes", detail)
                self.assertIn("Watch row 1", detail)
                self.assertNotIn(HEALTH_UUID, detail)
                self.assertFalse(self.window.surface_button.winfo_manager())
                if path == current:
                    self.assertIn("Elapsed interval between saved Watch dates · 60.25 s", detail)

    def test_legacy_surface_panel_uses_device_times(self):
        with TemporaryDirectory() as directory:
            captures = Path(directory)
            brush = captures / "teal"
            brush.mkdir()
            legacy = dict(timestamp_utc=START, motor_on_ms=900, motor_on_primary_zone_ms={"LoMolLeOcc": 600},
                          pending_count_before=1, pending_count_after=1)
            (brush / "first.legacy.json").write_text(json.dumps(legacy), encoding="utf-8")
            self.window = HistoryWindow(self.root)
            with patch("hum_local.history_viewer.filedialog.askdirectory", return_value=str(captures)):
                self.window.open_captures()
            visible, = self.visible_rows()
            self.assertTrue({"stored legacy", "0.9s", "Surface times"}.issubset(visible))
            self.window.table.selection_set(self.window.table.get_children()[0])
            self.window.show_detail()
            table = self.window.show_surfaces()
            self.addCleanup(table.winfo_toplevel().destroy)
            self.assertEqual(table.cget("columns"), ("surface", "time"))
            self.assertIn(("Lower left molars, chewing", "0.6 s"),
                          [table.item(item, "values") for item in table.get_children()])

    def test_opens_original_apple_health_archive_without_exposing_other_health_data(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "health.zip"
            xml = ('<HealthData><Record type="HKQuantityTypeIdentifierStepCount" value="private synthetic step"/>'
                   '<Record type="HKCategoryTypeIdentifierToothbrushingEvent" sourceName="Example Brush App" '
                   'sourceVersion="2.20.0" startDate="2026-11-09 00:12:04 -0800" '
                   'endDate="2026-11-09 00:13:49 -0800">'
                   '<MetadataEntry key="unverified-key" value="private synthetic value"/></Record></HealthData>')
            with ZipFile(path, "w") as archive:
                archive.writestr("apple_health_export/export.xml", xml)
            original = path.read_bytes()
            self.window = HistoryWindow(self.root)
            with (
                patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(path)),
                patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError),
            ):
                self.window.open_apple_health()
                deadline = monotonic() + 5
                while self.window.loaded_input is None and monotonic() < deadline:
                    self.root.update()
                    sleep(0.01)
            visible, = self.visible_rows()
            self.assertTrue({"Unassigned", "Apple Health", "1m 45s"}.issubset(visible))
            item, = self.window.table.get_children()
            self.window.table.selection_set(item)
            self.window.show_detail()
            detail = self.window.detail.get()
            self.assertIn("Written to Apple Health by Example Brush App · 2.20.0", detail)
            self.assertIn("Toothbrushing record 1", detail)
            self.assertIn("Metadata entries in export · 1", detail)
            self.assertNotIn("private synthetic", detail)
            self.assertEqual(path.read_bytes(), original)

    def test_a_new_file_takes_precedence_over_pending_apple_health_import(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "live.csv"
            write_report(report, BASE_FIELDS, [("teal", START, "90", "observed motor", "ended", "live.jsonl")])
            self.window = HistoryWindow(self.root)
            original_response = (None, START, None, "Apple Health", "exported", "health.zip", None,
                                 "2026-11-09T08:14:04+00:00", "120", "Example Brush App", "", 1, 0)
            with (
                patch("hum_local.history_viewer.Thread") as thread,
                patch("hum_local.history_viewer.timeline", return_value=[original_response]),
                patch.object(self.root, "after") as after,
            ):
                self.window._load(root / "health.zip", "Apple Health export")
                worker = thread.call_args.kwargs
                _, check_for_result, request = after.call_args.args
                self.window._load(report, "report")
                worker["target"](*worker["args"])
                check_for_result(request)
            self.assertEqual(self.window.loaded_input, (report, "report"))
            visible, = self.visible_rows()
            self.assertIn("observed motor", visible)

    def test_record_open_and_export_screenshot_checkups(self):
        errors = patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError)
        errors.start()
        self.addCleanup(errors.stop)
        with TemporaryDirectory() as directory:
            base = Path(directory)
            archive = base / "fictional-checkups.sqlite3"
            images = [base / "front.png", base / "back.png"]
            for path, color in zip(images, ("green", "blue"), strict=True):
                image = tk.PhotoImage(master=self.root, width=4, height=4)
                image.put(color, to=(0, 0, 4, 4))
                image.write(str(path), format="png")
            self.window = HistoryWindow(self.root)
            with (
                patch("hum_local.history_viewer.filedialog.asksaveasfilename", return_value=str(archive)),
                patch("hum_local.history_viewer.filedialog.askopenfilenames",
                      return_value=tuple(map(str, images))),
            ):
                form = self.window.record_checkup()
                form.choose_new()
                form.choose_images()
                self.assertEqual(form.thumbnail.width(), 4)
                for key, value in dict(person="Casey", recorded_at="2026-11-09T23:30+05:30",
                                       duration="1:04", coverage="87").items():
                    form.fields[key].set(value)
                form.save()
            row, = self.window.visible.values()
            self.assertEqual(row["checkup_person"], "Casey")
            self.assertEqual(str(row["checkup_image_count"]), "2")
            visible, = self.visible_rows()
            self.assertIn("Casey", visible)
            self.assertIn("09 Nov 2026, 23:30 +05:30", visible)
            self.assertIn("Displayed check-up duration · 64 s", self.window.detail.get())
            self.assertIn("Displayed check-up coverage", self.window.detail.get())
            self.assertEqual(self.window.save_image_button.winfo_manager(), "pack")
            complete = base / "two-views.zip"
            with patch("hum_local.history_viewer.filedialog.asksaveasfilename", return_value=str(complete)):
                self.window.export_screenshot()
            with ZipFile(complete) as saved:
                self.assertEqual([saved.read(name) for name in saved.namelist()],
                                 [path.read_bytes() for path in images])

            form = self.window.record_checkup()
            self.assertEqual(form.archive, archive)
            form.fields["person"].set("Morgan")
            form.fields["recorded_at"].set("2026-11-10")
            other = base / "second-session.png"
            image.put("red", to=(0, 0, 4, 4))
            image.write(str(other), format="png")
            with patch("hum_local.history_viewer.filedialog.askopenfilenames", return_value=(str(other),)):
                form.choose_images()
            form.save()
            self.window = HistoryWindow(self.root)
            with patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(archive)):
                self.window.open_checkups()
            self.apply_filters("Person · Morgan", "Colgate check-up")
            item, = self.window.table.get_children()
            self.window.table.selection_set(item)
            self.window.show_detail()
            self.assertIn("10 Nov 2026", self.visible_rows()[0])
            self.assertIn("No percentage was entered", self.window.detail.get())
            one = base / "original.png"
            with patch("hum_local.history_viewer.filedialog.asksaveasfilename", return_value=str(one)):
                self.window.export_screenshot()
            self.assertEqual(one.read_bytes(), other.read_bytes())

            report = base / "summary.csv"
            write_report(report, list(row), [row.values()])
            with patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(report)):
                self.window.open_report()
            self.window.table.selection_set(self.window.table.get_children()[0])
            self.window.show_detail()
            self.assertIn("Displayed check-up coverage", self.window.detail.get())
            self.assertFalse(self.window.save_image_button.winfo_manager())
            with patch("hum_local.history_viewer.filedialog.asksaveasfilename") as save:
                self.window.export_screenshot()
                save.assert_not_called()

    def test_family_and_source_filters_intersect_without_claiming_unassigned_records(self):
        self.window = HistoryWindow(self.root)
        self.assertEqual(self.visible_rows(), [])
        self.assertEqual(self.window.person_filter.get(), "All people")
        self.assertEqual(self.window.source_filter.get(), "All sources")
        self.window.load_records([
            record("observed motor", person="Alex", profile="teal", active="90"),
            record("Apple Health", person="Alex", profile="health-a", apple_health_elapsed_seconds="124"),
            record("Android Room", person="Morgan", app_duration_seconds="103"),
            record("stored Classic", profile="spare-handle", active="91"),
            record("Apple Health", profile="health-unmapped", apple_health_elapsed_seconds="122"),
            record("iOS Realm", start="", ios_profile_object_id="unmapped", ios_duration_ms="124010"),
        ], "Synthetic family")
        self.assertEqual(len(self.visible_rows()), 6)
        for person, source, expected_sources in (
            ("Person · Alex", "Apple Health", ["Apple Health"]),
            ("Person · Alex", "All sources", ["Apple Health", "observed motor"]),
            ("Person · Morgan", "Apple Health", []),
            ("Person · Morgan", "All sources", ["Android Room"]),
            ("Handle · spare-handle", "All sources", ["stored Classic"]),
            ("Profile · health-unmapped", "All sources", ["Apple Health"]),
            ("Unassigned", "All sources", ["iOS Realm"]),
            ("All people", "Apple Health", ["Apple Health", "Apple Health"]),
        ):
            with self.subTest(person=person, source=source):
                self.apply_filters(person, source)
                rows = self.visible_rows()
                self.assertEqual(len(rows), len(expected_sources))
                for native_source in set(expected_sources):
                    self.assertEqual(sum(native_source in values for values in rows),
                                     expected_sources.count(native_source))

    def test_selecting_a_row_describes_its_own_duration(self):
        self.window = HistoryWindow(self.root)
        self.window.load_records([
            record("observed motor", person="Alex", active="90"),
            record("Apple Health", person="Alex", apple_health_elapsed_seconds="124"),
            record("Android Room", person="Alex", app_duration_seconds="103"),
            record("iOS Realm", person="Alex", start="", ios_duration_ms="124010", ios_reported_duration="124"),
        ], "Synthetic family")
        for source, shown, provenance in (
            ("observed motor", "1m 30s", "Motor time · 90 s"),
            ("Apple Health", "2m 4s", "Apple Health interval · 124 s"),
            ("Android Room", "1m 43s", "Saved Android duration · 103 s"),
            ("iOS Realm", "2m 4.01s", "Saved iPhone duration · 124.01 s"),
        ):
            with self.subTest(source=source):
                self.apply_filters("Person · Alex", source)
                item, = self.window.table.get_children()
                self.assertIn(shown, self.window.table.item(item, "values"))
                self.window.table.selection_set(item)
                self.root.update()
                detail = self.window.detail.get()
                self.assertIn(provenance, detail)
                if source == "iOS Realm":
                    self.assertIn("Date unavailable", detail)
                    self.assertNotIn("Recorded start", detail)

    def test_open_actions_load_actual_captures_and_iphone_export_with_roster(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            captures = base / "captures"
            handle = captures / "teal"
            handle.mkdir(parents=True)
            events = (
                dict(event="coach", kind="started", profile="teal", utc=START, elapsed_seconds=0),
                dict(event="coach", kind="ended", profile="teal", utc=START, elapsed_seconds=90),
            )
            (handle / "live.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events),
                                               encoding="utf-8")
            iphone = base / "iphone.jsonl"
            rows = (
                dict(source="iOS Realm", table="KLBrushing", row=1,
                     fields=dict(profileObjectId="phone-profile", durationMs=124010, createdByUserAt=START)),
                dict(source="iOS Realm", table="KLBrushing", row=2,
                     fields=dict(profileObjectId="unknown-profile", durationMs=36000)),
            )
            iphone.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            roster = base / "roster.json"
            people = [
                {"id": "Alex", "handles": [{"id": "teal"}]},
                {"id": "Morgan", "handles": [], "ios_realm": [
                    {"file": iphone.name, "profile_object_id": "phone-profile"},
                ]},
            ]
            roster.write_text(json.dumps({"people": people}), encoding="utf-8")
            self.window = HistoryWindow(self.root)

            with (
                patch("hum_local.history_viewer.filedialog.askdirectory", return_value=str(captures)),
                patch("hum_local.history_viewer.filedialog.askopenfilename",
                      side_effect=[str(roster), str(iphone)]),
                patch("hum_local.history_viewer.messagebox.showerror",
                      side_effect=AssertionError("Opening the test files unexpectedly raised an error")),
            ):
                self.window.open_captures()
                self.assertEqual(tuple(self.window.source_menu.cget("values")),
                                 ("All sources", "observed motor"))
                capture, = self.visible_rows()
                self.assertIn("Handle · teal", capture)

                self.window.open_roster()
                self.assertEqual(tuple(self.window.person_menu.cget("values")), ("All people", "Person · Alex"))
                self.apply_filters("Person · Alex", "observed motor")
                capture, = self.visible_rows()
                self.assertTrue({"Alex", "1m 30s", "observed motor"}.issubset(capture))

                self.window.open_iphone()
                self.assertEqual(self.window.person_filter.get(), "All people")
                self.assertEqual(self.window.source_filter.get(), "All sources")
                self.assertEqual(tuple(self.window.source_menu.cget("values")), ("All sources", "iOS Realm"))
                self.assertEqual(len(self.visible_rows()), 2)
                self.apply_filters("Person · Morgan", "iOS Realm")
                mapped, = self.visible_rows()
                self.assertTrue({"Morgan", "2m 4.01s", "iOS Realm"}.issubset(mapped))
                self.apply_filters("Unassigned", "iOS Realm")
                unmapped, = self.visible_rows()
                self.assertTrue({"Unassigned", "36s", "iOS Realm"}.issubset(unmapped))

    def test_open_archive_displays_a_saved_receipt_and_refreshes_its_roster(self):
        from hum_local.history_archive import open_for_capture, record_frame
        from hum_local.transport import handle_alias
        from test_history_archive import classic

        with TemporaryDirectory() as directory:
            base = Path(directory)
            archive = base / "synthetic.sqlite3"
            identifier = "fictional-brush"
            with open_for_capture(archive, identifier) as connection:
                record_frame(connection, classic(), 1)
            roster = base / "roster.json"
            alias = handle_alias(identifier)
            roster.write_text(json.dumps({"people": [{"id": "Alex", "handles": [], "archives": [
                {"file": archive.name, "handle_id": alias}]}]}),
                              encoding="utf-8")
            self.window = HistoryWindow(self.root)
            with patch("hum_local.history_viewer.filedialog.askopenfilename",
                       side_effect=[str(archive), str(roster)]):
                self.window.open_archive()
                item, = self.window.table.get_children()
                self.assertTrue({f"Handle · {alias}", "0.5s", "stored Classic"}
                                .issubset(self.window.table.item(item, "values")))
                self.window.open_roster()
            self.apply_filters("Person · Alex", "stored Classic")
            item, = self.window.table.get_children()
            self.window.table.selection_set(item)
            self.window.show_detail()
            detail = self.window.detail.get()
            self.assertIn("synthetic.sqlite3 (receipt 1)", detail)
            self.assertNotIn(identifier, detail)

    def test_open_mixed_archive_and_save_original_unsupported_recording(self):
        from hum_local.timeline import UNRECOGNIZED_STORED
        from test_timeline_archive import classic, unrecognized_frame, write_archive

        with TemporaryDirectory() as directory:
            base = Path(directory)
            archive = base / "mixed archive.sqlite3"
            raw = unrecognized_frame()
            write_archive(archive, "fictional-device", classic(), raw)
            before = archive.read_bytes()
            self.window = HistoryWindow(self.root)
            with (
                patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(archive)),
                patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError),
            ):
                self.window.open_archive()
            self.assertEqual(len(self.visible_rows()), 2)
            self.apply_filters("All people", UNRECOGNIZED_STORED)
            item, = self.window.table.get_children()
            self.window.table.selection_set(item)
            self.window.show_detail()
            date, _, duration, source, coverage = self.window.table.item(item, "values")
            self.assertEqual((date, duration, coverage), ("—", "—", "—"))
            self.assertEqual(source, UNRECOGNIZED_STORED)
            self.assertIn("Unsupported file family 254, version 1", self.window.detail.get())
            self.assertIn("mixed archive.sqlite3 (receipt 2)", self.window.detail.get())
            self.assertEqual(self.window.save_record_button.winfo_manager(), "pack")
            output = base / "original.bin"
            with patch("hum_local.history_viewer.filedialog.asksaveasfilename", return_value=str(output)) as dialog:
                self.window.export_recording()
            self.assertEqual(dialog.call_args.kwargs["initialfile"], "record-000002.bin")
            self.assertEqual(output.read_bytes(), raw)
            self.assertEqual(archive.read_bytes(), before)

            report = base / "history.csv"
            raw_row = self.window.visible[item]
            write_report(report, BASE_FIELDS, [tuple(raw_row[key] for key in BASE_FIELDS)])
            self.window._load(report, "report")
            self.window.table.selection_set(self.window.table.get_children()[0])
            self.window.show_detail()
            self.assertFalse(self.window.save_record_button.winfo_manager())
            with patch("hum_local.history_viewer.filedialog.asksaveasfilename") as dialog:
                self.window.export_recording()
            dialog.assert_not_called()

    def test_reports_saved_pause_activity_separately_from_surface_coverage(self):
        from test_stored_activity import masked_record
        from test_timeline_archive import write_archive

        with TemporaryDirectory() as directory:
            archive = Path(directory) / "fictional.sqlite3"
            write_archive(archive, "fictional pause test", masked_record(1, 8, [0x66]))
            self.window = HistoryWindow(self.root)
            with (
                patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(archive)),
                patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError),
            ):
                self.window.open_archive()
            (selection,) = self.window.table.get_children()
            self.window.table.selection_set(selection)
            self.window.show_detail()
            detail = self.window.detail.get()
            self.assertIn("4 s total span, 2 s inactive", detail)
            self.assertIn("Active stretches · 2 (longest 1 s)", detail)
            self.assertIn("Internal pauses · 1 (1 s)", detail)
            self.assertIn("Inactive time outside internal pauses · 1 s", detail)
            self.assertIn("Coverage unavailable", detail)
            self.assertFalse(self.window.surface_button.winfo_manager())

    def test_open_archive_shows_verified_model_coverage_and_surface_times(self):
        from hum_local.history_archive import ARCHIVE_SCORE_SOURCE, save_model_score
        from test_timeline_archive import scored_fixture, write_archive

        with TemporaryDirectory() as directory:
            archive = Path(directory) / "fictional.sqlite3"
            frame, score = scored_fixture()
            write_archive(archive, "fictional scored brush", frame)
            save_model_score(archive, 1, score)
            before = archive.read_bytes()
            self.window = HistoryWindow(self.root)
            with (
                patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(archive)),
                patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError),
            ):
                self.window.open_archive()
            (visible,) = self.visible_rows()
            self.assertEqual(visible[2:], ("16s", "stored Classic", "8%"))
            (selection,) = self.window.table.get_children()
            self.window.table.selection_set(selection)
            self.window.show_detail()
            detail = self.window.detail.get()
            self.assertIn("Motor time · 16 s", detail)
            self.assertIn(f"8% · Estimated coverage from {ARCHIVE_SCORE_SOURCE}", detail)
            self.assertIn("Model-processed duration · 15.5 s", detail)
            self.assertEqual(self.window.surface_button.winfo_manager(), "pack")
            table = self.window.show_surfaces()
            self.addCleanup(table.winfo_toplevel().destroy)
            self.assertEqual(table.heading("time", "text"), "Model-assigned time")
            timings = {row[0]: row[1:] for item in table.get_children() if (row := table.item(item, "values"))}
            self.assertEqual(len(timings), 16)
            self.assertEqual(timings["Lower left molars, chewing"], ("2.5 s", "5 s", "1"))
            self.assertEqual(timings["Upper front teeth, inner"], ("3.5 s", "5 s", "1"))
            self.assertEqual(archive.read_bytes(), before)

    def test_opens_model_score_and_surface_times_in_an_iphone_backup(self):
        from hum_local.history_archive import ARCHIVE_SCORE_SOURCE
        from test_iphone_coach_history import scored_backup

        self.window = HistoryWindow(self.root)
        with TemporaryDirectory() as directory:
            backup = Path(directory) / "fictional-phone.json"
            document, _ = scored_backup()
            document["recordings"][0]["brush_model_code"] = 6
            document["recordings"][1]["brush_model_code"] = 255
            backup.write_text(json.dumps(document), encoding="utf-8")
            with (
                patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(backup)),
                patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError),
            ):
                self.window.open_iphone_coach()
                deadline = monotonic() + 5
                while self.window.phone_request and monotonic() < deadline:
                    self.root.update()
                    sleep(0.02)
            self.apply_filters("Unassigned", "iPhone coach recording")
            (selection,) = self.window.table.get_children()
            self.assertEqual(self.window.table.item(selection, "values")[2:],
                             ("16s", "iPhone coach recording", "8%"))
            self.window.table.selection_set(selection)
            self.window.show_detail()
            detail = self.window.detail.get()
            self.assertIn("Motor time · 16 s", detail)
            self.assertIn(f"8% · Estimated coverage from {ARCHIVE_SCORE_SOURCE}", detail)
            self.assertIn("Model-processed duration · 15.5 s", detail)
            self.assertIn("Brush model · Hum Electric HE1 (BLE code 6)", detail)
            table = self.window.show_surfaces()
            self.addCleanup(table.winfo_toplevel().destroy)
            self.assertEqual(table.heading("time", "text"), "Model-assigned time")
            self.assertEqual(len(table.get_children()), 16)
            self.apply_filters("Person · Sam (a1000000)", "iPhone coach recording")
            (unidentified,) = self.window.table.get_children()
            self.window.table.selection_set(unidentified)
            self.window.show_detail()
            self.assertIn("Brush model · BLE code 255", self.window.detail.get())

    def test_opens_extensionless_android_orphan_database_and_retains_unassigned_sessions(self):
        from hum_local.timeline import ROOM_ORPHAN_SOURCE
        from test_android_room import FIXTURE, ORPHAN_INSERT, ORPHAN_TABLE

        with TemporaryDirectory() as directory:
            base = Path(directory)
            database = base / "kolibree-room-db"
            payload = FIXTURE.read_text(encoding="utf-8")
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute(ORPHAN_TABLE)
                connection.executemany(ORPHAN_INSERT, [(1, None, payload, 0, 0), (2, 42, None, 0, 1)])
            roster = base / "roster.json"
            roster.write_text(json.dumps({"people": [{"id": "Casey", "handles": [], "android_room": [
                {"file": database.name, "profile_id": 42},
            ]}]}), encoding="utf-8")
            original = database.read_bytes()
            self.window = HistoryWindow(self.root, roster)
            with (
                patch("hum_local.history_viewer.filedialog.askopenfilename", return_value=str(database)) as picker,
                patch("hum_local.history_viewer.messagebox.showerror", side_effect=AssertionError),
            ):
                self.window.open_android()
                deadline = monotonic() + 5
                while self.window.phone_request and monotonic() < deadline:
                    self.root.update()
                    sleep(0.02)
                self.assertIn(database.name, picker.call_args.kwargs["filetypes"][0][1].split())
            self.assertEqual(len(self.visible_rows()), 2)
            self.apply_filters("Unassigned", ROOM_ORPHAN_SOURCE)
            (selection,) = self.window.table.get_children()
            self.window.table.selection_set(selection)
            self.window.show_detail()
            self.assertIn("No profile assignment saved in Android", self.window.detail.get())
            self.assertIn("Room row 1", self.window.detail.get())
            self.assertTrue(self.window.surface_button.winfo_manager())
            self.apply_filters("Person · Casey", ROOM_ORPHAN_SOURCE)
            (selection,) = self.window.table.get_children()
            self.window.table.selection_set(selection)
            self.window.show_detail()
            self.assertIn("Saved Android profile assignment · 42", self.window.detail.get())
            self.assertIn("Room row 2", self.window.detail.get())
            self.assertFalse(self.window.surface_button.winfo_manager())
            self.assertEqual(database.read_bytes(), original)
