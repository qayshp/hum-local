from unittest import TestCase

from hum_local.shared_manifest import (
    decode_manifest, encode_manifest, object_ref, validate_ref, verify_objects,
)


class CollectionTests(TestCase):
    def test_bytes_preserve_distinct_values_and_order_keys(self):
        values = {"b": ["É", None, 0, False], "a": {"value": 1.75}}
        raw = encode_manifest("family", values)
        self.assertEqual(raw, encode_manifest("family", dict(reversed(values.items()))))
        self.assertEqual(values, decode_manifest(raw, "family"))
        self.assertIn(b"null,0,false", raw)
        with self.assertRaises(ValueError):
            decode_manifest(raw, "research")

    def test_refuse_unsupported_or_ambiguous_input(self):
        raw = encode_manifest("family", {"x": 1})
        for change in (b'1.0', b'true', b'2'):
            with self.assertRaises(ValueError):
                decode_manifest(raw.replace(b'"version":1', b'"version":' + change), "family")
        for change in (b'1,"x":1', b'NaN', b'1e500', b'"\\ud800"', b'"\xff"'):
            with self.assertRaises(ValueError):
                decode_manifest(raw.replace(b'"x":1', b'"x":' + change), "family")
        with self.assertRaises(ValueError):
            decode_manifest(raw[:-1] + b',"extra":null}', "family")
        for payload in ([1], {"nested": {0: 1}}, {"x": (1,)}, {"x": float("inf")}):
            with self.assertRaises(ValueError):
                encode_manifest("family", payload)
        with self.assertRaises(ValueError):
            encode_manifest("future", {})

    def test_references_are_strict_and_never_paths(self):
        ref = object_ref(b"a")
        for change in (dict(size=True), dict(size=-1), dict(sha256="../x"),
                       dict(sha256=ref["sha256"].upper()), dict(path="here")):
            with self.assertRaises(ValueError):
                validate_ref({**ref, **change})

    def test_identical_bytes_can_be_referenced_twice_but_only_exact_sets_pass(self):
        ref = object_ref(b"sample")
        objects = {ref["sha256"]: b"sample"}
        verify_objects(iter([ref, ref]), objects)
        verify_objects([], {})
        for refs, data in (([], objects), ([ref], {}), ([ref], {ref["sha256"]: b"SAMPLE"}),
                           ([dict(ref, size=0)], objects), ([dict(ref, size=0), ref], objects)):
            with self.assertRaises(ValueError):
                verify_objects(refs, data)
