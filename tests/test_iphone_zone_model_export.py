from importlib.util import find_spec
import json
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


@unittest.skipUnless(find_spec("sklearn") and find_spec("numpy"), "optional research dependencies")
class IPhoneZoneModelExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        try:
            import numpy
            import export_iphone_zone_model
        finally:
            sys.path.pop(0)
        cls.numpy = numpy
        cls.exporter = export_iphone_zone_model

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.output = self.root / "zone-model.json"
        self.manifest = self.root / "my-study.csv"

    def trials(self, sessions=2, *, model="HE1", hands=None, people=None, extra_surface=False, constant=False):
        with self.manifest.open("w", encoding="utf-8") as manifest:
            manifest.write("subject,model,file\n")
            for session in range(sessions):
                path = self.root / f"my-trial-{session}.jsonl"
                person = people[session] if people is not None else "my-private-alias"
                hand = hands[session] if hands is not None else "right"
                manifest.write(f"{person},{model},{path.name}\n")
                self.recording(path, session, hand, extra_surface and session == 0, constant)
        return self.manifest

    @staticmethod
    def recording(path, session, hand, extra_surface, constant):
        rng = random.Random(21 + session)
        zone_windows = ["UpIncExt", "LoIncExt"] * 8
        if extra_surface:
            zone_windows.append("UpMolLeExt")
        with path.open("w", encoding="utf-8") as stream:
            def emit(**row):
                print(json.dumps({"profile": "private-handle", "session": f"session-{session}", **row}), file=stream)

            emit(event="sensor_scales", hand=hand, factors={"accel": 0.5, "gyro": 0.25, "magnetometer": 0})
            for index, zone in enumerate(zone_windows):
                offset = rng.randrange(4, 20) + (6 if zone == "UpIncExt" else 0)
                for sample in range(50):
                    axes = [4] * 6 if constant else [offset + rng.randrange(-index, index + 1) for _ in range(6)]
                    emit(event="sample", interval=index + 1, segment=1, tick=session * 2000 + index * 50 + sample,
                         actual_zone=zone, accel=axes[:3], gyro=axes[3:])

    def votes(self, payload, row):
        scores = self.numpy.zeros(len(payload["classes"]))
        row = row.astype(self.numpy.float32)
        for tree in payload["trees"]:
            node = tree[0]
            while "votes" not in node:
                index = node["left"] if float(row[node["feature"]]) <= node["threshold"] else node["right"]
                node = tree[index]
            scores += node["votes"]
        return scores / len(payload["trees"])

    def test_export_is_private_and_matches_sklearn_probabilities(self):
        manifest = self.trials()
        forest, _ = self.exporter.fit_personal_forest(manifest)
        summary = self.exporter.export(manifest, self.output, min_vote_share=0.75, min_vote_margin=0.20)
        data = self.output.read_bytes()
        payload = json.loads(data)
        self.assertEqual(set(payload), {"format", "version", "brush_model", "hand", "classes",
                                       "trees", "min_vote_share", "min_vote_margin"})
        self.assertEqual((payload["format"], payload["version"], payload["brush_model"], payload["hand"]),
                         ("hum-local-iphone-zone-model", 1, "HE1", "right"))
        self.assertEqual((payload["min_vote_share"], payload["min_vote_margin"]), (0.75, 0.20))
        self.assertEqual(payload["classes"], forest.classes_.tolist())
        self.assertEqual(summary["trees"], len(forest.estimators_))
        self.assertEqual(summary["bytes"], len(data))
        for private in ("my-private-alias", "private-handle", "session-", "my-trial", "my-study"):
            self.assertNotIn(private.encode(), data)

        rng = self.numpy.random.default_rng(36)
        inputs = rng.uniform(0, 13, (100, 24))
        root = next(tree[0] for tree in payload["trees"] if "feature" in tree[0])
        # Values that straddle a split at sklearn's Float32 precision.
        center = self.numpy.float32(root["threshold"])
        inputs[:3, root["feature"]] = [self.numpy.nextafter(center, -self.numpy.float32(self.numpy.inf)),
                                       center, self.numpy.nextafter(center, self.numpy.float32(self.numpy.inf))]
        exported = self.numpy.array([self.votes(payload, row) for row in inputs])
        self.numpy.testing.assert_allclose(exported, forest.predict_proba(inputs), rtol=0, atol=1e-14)

    def test_rejects_unsuitable_calibration_manifests(self):
        cases = [({"sessions": 1}, "two independently recorded"), ({"model": "HB1"}, "Hum Electric HE1"),
                 ({"hands": ["left", "right"]}, "same brushing hand"),
                 ({"people": ["one", "two"]}, "exactly one participant"),
                 ({"extra_surface": True}, "Missing repeats for UpMolLeExt"),
                 ({"constant": True}, "could not separate any windows")]
        for options, pattern in cases:
            with self.subTest(options=options):
                with self.assertRaisesRegex(ValueError, pattern):
                    self.exporter.export(self.trials(**options), self.output)
                self.assertFalse(self.output.exists())
                self.assertEqual(list(self.root.glob(".hum-zone-model-*")), [])

    def test_size_thresholds_and_existing_destination(self):
        manifest = self.trials()
        with self.assertRaisesRegex(ValueError, "between zero and one"):
            self.exporter.export(manifest, self.output, min_vote_margin=float("nan"))
        with patch.object(self.exporter, "MAX_BYTES", 16):
            with self.assertRaisesRegex(ValueError, "8 MiB limit"):
                self.exporter.export(manifest, self.output)
        self.assertFalse(self.output.exists())
        self.output.write_bytes(b"keep this file")
        with self.assertRaisesRegex(FileExistsError, "already exists"):
            self.exporter.export(manifest, self.output)
        self.assertEqual(self.output.read_bytes(), b"keep this file")
        self.assertEqual(list(self.root.glob(".hum-zone-model-*")), [])
