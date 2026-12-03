import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from inventory_android_features import dex_evidence, string_pool


class AndroidArchiveInventoryTests(unittest.TestCase):
    def test_referenced_class_and_longer_literal_are_not_evidence(self):
        # Both candidate class descriptors have type IDs, only the pirate Activity has a class_def.
        descriptors = [b"Lcom/kolibree/android/pirate/PirateActivity;",
                       b"Lcom/kolibree/android/decommission/ui/DecommissionedActivity;",
                       b"Lcom/kolibree/android/app/decommission/ui/DecommissionedActivity;",
                       b"FILES_COMMAND_CHAR", b"prefix_FILES_DATA_CHAR"]
        table = bytearray(112 + len(descriptors) * 4 + 3 * 4 + 32)
        table[:8] = b"dex\n039\0"
        types = 112 + len(descriptors) * 4
        struct.pack_into("<4I", table, 56, len(descriptors), 112, 3, types)
        struct.pack_into("<2I", table, 96, 1, types + 12)
        struct.pack_into("<3I", table, types, 0, 1, 2)
        for index, text in enumerate(descriptors):
            struct.pack_into("<I", table, 112 + index * 4, len(table))
            table.extend(bytes([len(text)]) + text + b"\0")
        self.assertEqual(dex_evidence(bytes(table)), (1, {"com.kolibree.android.pirate.PirateActivity"},
                                                      {b"FILES_COMMAND_CHAR"}))

    def test_manifest_string_encodings_and_long_utf8_length(self):
        for utf8 in (True, False):
            text = "a" * 140
            encoding = "utf-8" if utf8 else "utf-16le"
            length = bytes([0x80, 140]) * 2 if utf8 else struct.pack("<H", 140)
            payload = length + text.encode(encoding) + (b"\0" if utf8 else b"\0\0")
            size = 32 + len(payload)
            header = struct.pack("<HH7I", 1, 28, size, 1, 0, 256 if utf8 else 0, 32, 0, 0)
            self.assertEqual(string_pool(header + payload, 0, size), [text])


if __name__ == "__main__":
    unittest.main()
