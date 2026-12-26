from copy import deepcopy
from unittest import TestCase
from uuid import uuid4

from hum_local.shared_history import attribution, example, fingerprint_warnings, validate
from hum_local.shared_manifest import encode_manifest, object_ref


class SharedHistoryTests(TestCase):
    def setUp(self):
        self.raw, self.objects = example()
        self.family = validate(self.raw, self.objects)
        self.aliases = self.family["aliases"]
        self.sessions = [s["id"] for s in self.family["sessions"]]
        self.people = [p["id"] for p in self.family["people"]]

    def check(self):
        return validate(encode_manifest("family", self.family), self.objects)

    def invalid(self, row, **updates):
        original = row.copy()
        row.update(updates)
        with self.assertRaises(ValueError):
            self.check()
        row.clear()
        row.update(original)

    def test_three_transfers_one_recording_distinct_same_time_and_identical_bytes(self):
        self.assertEqual(self.raw, encode_manifest("family", self.family))
        first, second, replacement = self.family["recordings"]
        receipts = self.family["receipts"]
        self.assertEqual(len(self.objects), 2)
        self.assertEqual([r["id"] for r in receipts if r["kind"] == "transfer"], first["receipts"])
        self.assertEqual(len(first["receipts"]), 3)
        self.assertEqual({r["device_seconds"] for r in self.family["recordings"]}, {1700000000})
        self.assertEqual(first["handle"], second["handle"])
        self.assertNotEqual(first["handle"], replacement["handle"])
        self.assertEqual(receipts[0]["frame"], receipts[-1]["frame"])
        self.assertEqual(len(self.sessions), 3)
        self.invalid(first, receipts=first["receipts"][:2])
        self.invalid(first, receipts=first["receipts"] + replacement["receipts"])
        self.invalid(second, device_seconds=0)
        self.invalid(self.family["sessions"][1], recording=first["id"])
        self.invalid(receipts[1], local_id=receipts[0]["local_id"])

    def test_missing_conflicting_and_reused_serials_cannot_link_by_themselves(self):
        a, b, replacement = self.aliases[-3:]
        self.assertEqual(fingerprint_warnings(self.family), {b["id"]: "missing"})
        self.invalid(b, review=None)
        b["details"]["serial_sha256"] = replacement["details"]["serial_sha256"]
        self.assertEqual(fingerprint_warnings(self.check()),
                         {row["id"]: "conflict" for row in (a, b, replacement)})
        self.invalid(b, review=None)
        b["details"]["serial_sha256"] = a["details"]["serial_sha256"]
        self.invalid(b, target=None, review=None)  # Cannot keep sharing a recording.
        replacement.update(target=None, review=None)
        self.family["recordings"][-1]["handle"] = None
        self.assertIsNone(self.check()["recordings"][-1]["handle"])

    def test_duplicate_names_renamed_profiles_and_installation_scopes(self):
        old, renamed, other = self.aliases[:3]
        self.assertNotEqual(old["label"], renamed["label"])
        self.assertEqual(old["target"], renamed["target"])
        self.assertEqual(renamed["label"], other["label"])
        self.assertEqual(renamed["local_id"], other["local_id"])
        self.assertNotEqual(renamed["target"], other["target"])
        self.invalid(renamed, installation=other["installation"])
        self.invalid(self.family["receipts"][0], person_alias=renamed["id"])
        self.invalid(old, target=self.family["handles"][0]["id"])
        old.update(target=None, review=None)
        self.assertEqual(attribution(self.check(), self.sessions[0]), ("review", None))

    def test_shared_brush_replacement_and_unassignment_preserve_original_evidence(self):
        before, shared, after = self.family["assignments"]
        self.assertEqual(before["end"], after["start"])
        self.assertEqual(before["handle"], shared["handle"])
        self.assertNotEqual(before["handle"], after["handle"])
        self.invalid(before, end=before["start"])
        self.assertEqual([attribution(self.family, key) for key in self.sessions],
                         [("assigned", self.people[0]), ("unknown", None), ("unassigned", None)])
        self.family["corrections"].clear()
        self.assertEqual(attribution(self.check(), self.sessions[-1]), ("assigned", self.people[1]))
        self.family["assignments"].clear()
        self.assertEqual(attribution(self.check(), self.sessions[0]), ("assigned", self.people[0]))

    def test_competing_corrections_require_a_resolution_and_keep_both_edits(self):
        edits = self.family["corrections"]
        original = deepcopy(self.family["receipts"])
        edits.append(dict(edits[0], id=str(uuid4()), person=self.people[0]))
        self.assertEqual(attribution(self.check(), self.sessions[-1]), ("review", None))
        edits.append(dict(edits[1], id=str(uuid4()), replaces=[r["id"] for r in edits]))
        self.assertEqual(attribution(self.check(), self.sessions[-1]), ("assigned", self.people[0]))
        self.assertEqual(self.family["receipts"], original)
        self.assertIsNone(edits[0]["person"])
        self.invalid(edits[-1], session=self.sessions[0])
        self.invalid(edits[-1], replaces=[edits[-1]["id"]])
        self.invalid(edits[-1], review=None)

    def test_candidate_live_session_does_not_override_saved_person(self):
        event, = self.family["observations"]
        self.assertEqual(event["at"], "2023-11-14T14:13:20.125-08:00")
        self.assertEqual(attribution(self.family, event["candidate_session"]), ("assigned", self.people[0]))
        event["review"] = self.aliases[0]["review"]
        self.assertEqual(attribution(self.check(), event["candidate_session"]), ("review", None))
        self.invalid(event, candidate_session=self.sessions[-1])
        self.invalid(event, at="2024-01-02T12:00:00")

    def test_measured_zero_and_unknown_are_distinct_and_scores_bind_their_inputs(self):
        rows = self.family["measurements"]
        self.assertEqual([r["value"] for r in rows if r["metric"] == "surface"], [0, None])
        self.assertEqual([(r["version"], r["value"]) for r in rows if r["metric"] == "score"],
                         [("1", 0), ("2", 1)])
        self.assertEqual([r["unit"] for r in rows[:2]], ["s", "ms"])
        self.assertEqual([r["uncertainty_ms"] for r in self.family["recordings"]], [None, 200, None])
        for changes in (dict(engine=""), dict(value=False), dict(value=-1), dict(value=101),
                        dict(version=None), dict(unit="ms"), dict(input=self.sessions[0]),
                        dict(input=self.family["recordings"][1]["id"]),
                        dict(input=self.family["recordings"][2]["id"]),
                        dict(frame_sha256="c" * 64), dict(receipt=None)):
            with self.subTest(changes=changes):
                self.invalid(rows[-1], **changes)
        self.invalid(rows[4], zone="unknown")
        self.invalid(rows[1], receipt=rows[-1]["receipt"])

    def test_corrupt_crc_fails_even_after_recomputing_sha256_and_size(self):
        ref = self.family["receipts"][0]["frame"]
        data = self.objects.pop(ref["sha256"])
        with self.assertRaises(ValueError):
            self.check()
        corrupt = data[:-1] + bytes([data[-1] ^ 1])
        new = object_ref(corrupt)
        self.objects[new["sha256"]] = corrupt
        for receipt in self.family["receipts"]:
            if receipt["frame"] == ref:
                receipt["frame"] = new
        with self.assertRaisesRegex(ValueError, "CRC32"):
            self.check()

    def test_schema_and_global_identifiers_are_strict(self):
        self.invalid(self.family, extra=[])
        self.invalid(self.family, observations=None)
        self.invalid(self.family["people"][0], id=self.sessions[0])
        self.invalid(self.family["people"][0], id=str(uuid4()).upper().replace("-", ""))
        self.invalid(self.aliases[-1]["details"], serial_sha256="not a digest")
        self.invalid(self.aliases[0]["review"], by=" ")
        self.invalid(self.aliases[0]["review"], reason=None)
        self.invalid(self.family["recordings"][0], receipts=[[]])
