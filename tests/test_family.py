import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from hum_local.family import Family
from hum_local.family_status import read_roster
from hum_local.timeline import roster_handles
from hum_local.transport import handle_alias


def inspection(serial="sample-ABC123", model=6, mode="normal", identifier="one"):
    return dict(identifier=identifier, serial=serial, model_code=model, versions={"mode": mode},
                owner=123456789, profile=987654321, name="Private handle", pending_classic_brushings=12)


class FamilyTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory())) / "family"
        self.family = Family(self.folder)

    def test_multiple_people_and_replacement_brush_preserve_assignments(self):
        self.family.add("address-a", inspection(identifier="address-a"), " Zoë ")
        self.family.add("address-b", inspection("sample-B", identifier="address-b"), "Bob")
        self.family.add("address-c", inspection("sample-C", identifier="address-c"), "Zoë")
        reloaded = Family(self.folder)
        self.assertEqual(reloaded.person_for("ADDRESS-A"), "Zoë")
        self.assertEqual(reloaded.verify("address-b", "sample-B"), "Bob")
        self.assertEqual(reloaded.verify("ADDRESS-C", "sample-C"), "Zoë")
        expected = {handle_alias("address-" + key): person
                    for key, person in [("a", "Zoë"), ("b", "Bob"), ("c", "Zoë")]}
        self.assertEqual(roster_handles(reloaded.path), expected)
        self.assertEqual({t.capture_alias: t.person for t in read_roster(reloaded.path)}, expected)
        saved = reloaded.path.read_text(encoding="utf-8")
        for text in ("address-", "sample-", "Private handle", "123456789", "987654321"):
            self.assertNotIn(text, saved)
        self.assertFalse(reloaded.captures.exists())

    def test_registration_needs_normal_he1_and_usable_serial(self):
        for report in [inspection(model=7), inspection(model=None), inspection(mode="bootloader"),
                       {"identifier": "one", "model_code": 6, "versions": None}, inspection(None), inspection("000000"),
                       inspection(identifier="other"), inspection("00-00-00"),
                       dict(inspection(), errors={"owner": "disconnected"}),
                       inspection("unknown"), inspection(""), inspection("FFFF")]:
            with self.subTest(report=report), self.assertRaises(ValueError):
                self.family.add("one", report, "A")
        self.assertFalse(self.folder.exists())

    def test_marker_timeouts_do_not_prevent_local_assignment(self):
        report = dict(inspection(), owner=None, profile=None, pending_classic_brushings=None,
                      errors={"owner": "timeout", "profile": "timeout", "pending_classic_brushings": "unsupported"})
        self.family.add("one", report, "A")
        self.assertEqual(self.family.verify("one", "sample-ABC123"), "A")

    def test_refuse_reassignment_or_ambiguous_identity_even_for_same_person(self):
        self.family.add("one", inspection(), "A")
        original = self.family.path.read_bytes()
        for identifier, report, person in (("ONE", inspection("new"), "B"), ("one", inspection(), "B"),
                                           ("two", inspection(), "A"), ("two", inspection("new"), "a"),
                                           ("two", inspection("new"), "  ")):
            with self.assertRaises(ValueError):
                self.family.add(identifier, dict(report, identifier=identifier), person)
        for identifier, serial in (("one", None), ("one", "other"), ("other", "sample-ABC123")):
            with self.assertRaises(ValueError):
                self.family.verify(identifier, serial)
        self.assertEqual(original, self.family.path.read_bytes())

    def test_orphan_folder_and_non_coach_rosters_are_not_adopted(self):
        (self.family.captures / handle_alias("one")).mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "Existing captures"):
            self.family.add("one", inspection(), "A")
        self.family.path.write_text(json.dumps({"people": []}))
        with self.assertRaisesRegex(ValueError, "new folder"):
            Family(self.folder)

    def test_stale_or_failed_write_preserves_original_and_allows_retry(self):
        self.family.add("one", inspection(), "A")
        stale = Family(self.folder)
        self.family.add("two", inspection("sample-two", identifier="two"), "B")
        original = self.family.path.read_bytes()
        third = inspection("sample-three", identifier="three")
        with self.assertRaisesRegex(ValueError, "changed"):
            stale.add("three", third, "C")
        with self.assertRaisesRegex(ValueError, "changed"):
            stale.verify("one", "sample-ABC123")
        with patch.object(Path, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            self.family.add("three", third, "C")
        self.assertEqual(self.family.path.read_bytes(), original)
        self.assertFalse(self.family.path.with_suffix(".pending").exists())
        self.family.add("three", third, "C")
        self.assertEqual(Family(self.folder).person_for("three"), "C")
