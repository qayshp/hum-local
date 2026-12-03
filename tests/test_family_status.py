from contextlib import asynccontextmanager
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase

from hum_local.device_info import decode_battery
from hum_local.family_status import read_roster, snapshot


def capture_alias(identifier):
    digest = sha256(identifier.casefold().encode("utf-8")).hexdigest()
    return f"hum-{digest[:16]}"


def write_roster(path, *people):
    path.write_text(json.dumps({"people": people}), encoding="utf-8")
    return path


def advertisement(identifier, name, model_code=6):
    device = SimpleNamespace(address=identifier, name=name)
    return ({"identifier": identifier, "name": name, "model_code": model_code,
             "model": "hum electric", "rssi": -49}, device)


class FamilyRosterTests(TestCase):
    def test_target_order_and_person_without_a_registered_handle(self):
        with TemporaryDirectory() as directory:
            identifier = "02:00:00:00:aa:02"
            path = write_roster(
                Path(directory) / "roster.json",
                {"id": "Ada", "handles": [{"id": "blue"}, {"id": "spare", "bluetooth_id": identifier}]},
                {"id": "Ben", "handles": []},
                {"id": "Casey", "handles": [{"id": "teal"}]},
            )
            self.assertEqual([(target.person, target.handle, target.bluetooth_id) for target in read_roster(path)],
                             [("Ada", "blue", None), ("Ada", "spare", identifier),
                              ("Ben", None, None), ("Casey", "teal", None)])

    def test_rejects_duplicate_alias_and_identity_across_registration_forms(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "roster.json"
            identifier = "02:00:00:00:BB:01"
            for first, second in (
                ({"id": "blue"}, {"id": "blue"}),
                ({"id": "blue", "bluetooth_id": identifier},
                 {"id": "green", "bluetooth_id": identifier.lower()}),
                ({"id": "blue", "bluetooth_id": identifier}, {"id": capture_alias(identifier)}),
            ):
                with self.subTest(first=first, second=second):
                    write_roster(path, {"id": "Ada", "handles": [first]}, {"id": "Ben", "handles": [second]})
                    with self.assertRaises(ValueError):
                        list(read_roster(path))


class FamilySnapshotTests(IsolatedAsyncioTestCase):
    async def test_one_scan_and_isolated_reads_keep_zero_counts_and_private_fields(self):
        failing_id = "02:00:00:00:CC:01"
        explicit_id = "02:00:00:00:CC:02"
        hashed_id = "AB342001-BAC0-0000-0000-000000000003"
        unrelated_id = "02:00:00:00:CC:04"
        missing_id = "02:00:00:00:CC:05"
        missing_hash = capture_alias("02:00:00:00:CC:06")
        hashed_alias = capture_alias(hashed_id)
        ads = [
            advertisement(unrelated_id, "same-name"),
            advertisement(hashed_id, "private-hash-name"),
            advertisement(explicit_id, "private-full-name"),
            advertisement(failing_id, "private-failed-name"),
        ]
        discoveries, attempts, released, reads = [], [], [], []

        async def discover(seconds):
            discoveries.append(seconds)
            return ads

        @asynccontextmanager
        async def connect(device):
            attempts.append(device)
            if device.address == failing_id:
                raise OSError(f"private-error {device.address}")
            try:
                yield device
            finally:
                released.append(device)

        async def inventory(client, model, *, advertised_name):
            reads.append((client, model.model_code, advertised_name))
            if client.address == explicit_id:
                return {
                    "versions": {"firmware": "2.0.18", "hardware": "3.2", "mode": "normal"},
                    "battery": {"percent": 0, "charging": True},
                    "pending_classic_brushings": 0,
                    "name": "private-device-name",
                }
            return {
                "versions": None,
                "battery": {"percent": 100, "charging": False},
                "pending_classic_brushings": None,
                "errors": {"versions": "private-inventory-error"},
                "name": "private-partial-name",
            }

        with TemporaryDirectory() as directory:
            path = write_roster(
                Path(directory) / "roster.json",
                {"id": "Ada", "handles": [{"id": "failed", "bluetooth_id": failing_id},
                                           {"id": "blue", "bluetooth_id": explicit_id.lower()}]},
                {"id": "Ben", "handles": [{"id": hashed_alias}, {"id": "same-name"},
                                           {"id": "spare", "bluetooth_id": missing_id}, {"id": missing_hash}]},
                {"id": "Casey", "handles": []},
            )
            report = await snapshot(path, seconds=6, discover=discover, connect=connect, inventory=inventory)

        self.assertEqual(discoveries, [6])
        self.assertCountEqual(attempts, [ads[1][1], ads[2][1], ads[3][1]])
        self.assertCountEqual(released, [ads[1][1], ads[2][1]])
        self.assertCountEqual(reads, [(ads[1][1], 6, "private-hash-name"),
                                     (ads[2][1], 6, "private-full-name")])
        self.assertEqual(report["unassigned_advertisements"], 1)
        brushes = report["brushes"]
        self.assertEqual([(row["person"], row["handle"], row["status"]) for row in brushes], [
            ("Ada", "failed", "not_readable"),
            ("Ada", "blue", "ok"),
            ("Ben", hashed_alias, "partial"),
            ("Ben", "same-name", "not_registered"),
            ("Ben", "spare", "not_advertising"),
            ("Ben", missing_hash, "not_advertising"),
            ("Casey", None, "not_registered"),
        ])
        self.assertEqual(brushes[1]["pending_brushings"], 0)
        self.assertIsNone(brushes[2].get("pending_brushings"))
        self.assertEqual(brushes[1]["battery"], {"percent": 0, "charging": True})
        self.assertEqual((brushes[1]["firmware"], brushes[1]["hardware"]), ("2.0.18", "3.2"))
        self.assertEqual(set(brushes[2]["unavailable"]), {"firmware", "hardware", "pending_brushings"})
        for row in brushes[3:]:
            self.assertFalse({"battery", "firmware", "hardware", "pending_brushings"} & row.keys())
        output = json.dumps(report).casefold()
        for value in (failing_id, explicit_id, hashed_id, unrelated_id, missing_id, "private-"):
            self.assertNotIn(value.casefold(), output)

    async def test_keeps_observed_fields_when_disconnect_fails(self):
        identifier = "02:00:00:00:DD:01"

        async def discover(_seconds):
            return [advertisement(identifier, "private-advertised-name", model_code=7)]

        @asynccontextmanager
        async def connect(device):
            try:
                yield device
            finally:
                raise OSError("private-disconnect-detail")

        async def inventory(client, model, *, advertised_name):
            self.assertEqual(client.address, identifier)
            self.assertEqual(model.model_code, 7)
            self.assertEqual(advertised_name, "private-advertised-name")
            return {
                "battery": {"level": "few_weeks", "level_code": 2, "raw_hex": "private-battery-data"},
                "versions": {"firmware": "1.2.3", "hardware": "4.5"},
                "pending_classic_brushings": 2,
            }

        with TemporaryDirectory() as directory:
            path = write_roster(Path(directory) / "roster.json",
                                {"id": "Ada", "handles": [{"id": "spare", "bluetooth_id": identifier}]})
            report = await snapshot(path, discover=discover, connect=connect, inventory=inventory)
        row, = report["brushes"]
        self.assertEqual((row["status"], row["firmware"], row["hardware"], row["pending_brushings"]),
                         ("partial", "1.2.3", "4.5", 2))
        self.assertTrue(row["disconnect_failed"])
        self.assertEqual(row["battery"], {"level": "few_weeks", "level_code": 2})
        self.assertNotIn("private-", json.dumps(report))

    async def test_verified_model_fallback_is_scoped_and_yields_to_current_advertisement(self):
        fallback_id = "02:00:00:00:EE:01"
        current_id = "02:00:00:00:EE:02"
        unknown_id = "02:00:00:00:EE:03"
        unrelated_id = "02:00:00:00:EE:04"
        battery_responses = {
            fallback_id: bytes.fromhex("2240000001"),
            current_id: bytes.fromhex("22000000000000000002"),
            unknown_id: bytes.fromhex("2200000000"),
        }
        read_models = {}

        async def discover(_seconds):
            return [
                advertisement(fallback_id, "sample1", model_code=None),
                advertisement(current_id, "sample2", model_code=7),
                advertisement(unknown_id, "sample3", model_code=None),
                advertisement(unrelated_id, "name-only", model_code=None),
            ]

        @asynccontextmanager
        async def connect(device):
            yield device

        async def inventory(client, model, *, advertised_name):
            model_code = model.model_code if model is not None else None
            read_models[client.address] = model_code
            return {
                "battery": decode_battery(battery_responses[client.address], model_code),
                "versions": {"firmware": "1.2.3", "hardware": "4.5"},
                "pending_classic_brushings": 1,
            }

        with TemporaryDirectory() as directory:
            path = write_roster(Path(directory) / "roster.json", {"id": "Ada", "handles": [
                {"id": "fallback", "bluetooth_id": fallback_id, "model_code": 6},
                {"id": "current", "bluetooth_id": current_id, "model_code": 6},
                {"id": "unknown", "bluetooth_id": unknown_id},
                {"id": "name-only", "model_code": 6},
            ]})
            report = await snapshot(path, discover=discover, connect=connect, inventory=inventory)

        fallback, current, unknown, unrelated = report["brushes"]
        self.assertEqual(read_models, {fallback_id: 6, current_id: 7, unknown_id: None})
        self.assertEqual((fallback["status"], fallback["model_source"], fallback["battery"]),
                         ("ok", "roster", {"percent": 64, "charging": True}))
        self.assertEqual((current["status"], current["model_source"], current["battery"]),
                         ("ok", "advertisement", {"level": "few_weeks", "level_code": 2}))
        self.assertEqual((unknown["status"], unknown["model"], unknown["battery"]), ("partial", None, None))
        self.assertIn("battery", unknown["unavailable"])
        self.assertNotIn("model_source", unknown)
        self.assertEqual(unrelated["status"], "not_registered")
        self.assertNotIn("model_source", unrelated)
        self.assertEqual(report["unassigned_advertisements"], 1)
