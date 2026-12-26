from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import inspect_m1_services as m1


BASE, RAM, INIT = 0x1F000, 0x20004000, 0x1CD00


def example():
    """Invented services with tables and descriptors in both address ranges."""
    image = bytearray(0x1D000)
    pack_into("<I4xI", image, 0x3260, BASE + 0x1300, BASE + 0x1308)
    pack_into("<III", image, 0x1CC88, BASE + INIT, RAM, RAM + 0x80)
    pack_into("<II", image, 0x1300, BASE + 0x1400, RAM)
    pack_into("<BB2xI", image, 0x1400, 0xAB, 2, RAM + 0x10)
    pack_into("<II", image, INIT + 0x10, BASE + 0x1500, RAM + 0x7E)
    pack_into("<BB", image, 0x1500, 0x12, 7)
    pack_into("<BB", image, INIT + 0x7E, 0x0B, 18)
    pack_into("<BB2xI", image, INIT, 0x19, 1, BASE + 0x1420)
    pack_into("<I", image, 0x1420, RAM + 0x24)
    pack_into("<BB", image, INIT + 0x24, 0x12, 1)
    return image


class M1ServiceTests(TestCase):
    def test_follows_both_literal_pools_and_preserves_length_fields(self):
        self.assertEqual(m1.service_map(example()), {0xAB: {0x12: 7, 0x0B: 18}, 0x19: {0x12: 1}})

    def test_rejects_truncation_and_invalid_pointers(self):
        with self.assertRaisesRegex(ValueError, "Truncated"):
            m1.service_map(example()[:0x1CC93])
        for location, address in (
            (0x3268, BASE + 0x1300),  # empty service table
            (0x3260, BASE + 0x1302),  # unaligned
            (0x1CC88, BASE + 0x1CFFC),  # initializer would extend past image
            (0x1CC90, RAM - 4),  # reversed RAM range
            (0x1300, BASE - 4),  # avoid negative indexing
            (0x1304, RAM + 0x7C),  # partial service descriptor
            (0x1404, BASE + 0x1CFFC),  # only one of two pointers fits
            (INIT + 0x10, RAM + 0x7F),  # only ID fits
            (0x1420, RAM + 0x80),  # exclusive upper bound
        ):
            with self.subTest(location=location, address=address):
                image = example()
                pack_into("<I", image, location, address)
                with self.assertRaises(ValueError):
                    m1.service_map(image)

    def test_empty_or_duplicate_entries_cannot_silently_change_the_map(self):
        for location, value in ((0x1401, 0), (INIT, 0xAB), (INIT + 0x7E, 0x12)):
            with self.subTest(location=location):
                image = example()
                image[location] = value
                with self.assertRaises(ValueError):
                    m1.service_map(image)

    def test_cli_reads_only_inventoried_package_and_prints_hex_ids(self):
        output = StringIO()
        with (patch("sys.argv", ["inspect", "invented.zip"]), redirect_stdout(output),
              patch.object(m1, "read_members", return_value=(b"", example())) as check):
            m1.main()
        package = json.loads(m1.M1_INVENTORY.read_text(encoding="utf-8"))["package"]
        check.assert_called_once_with(Path("invented.zip"), package, "app_gru")
        self.assertEqual(output.getvalue().splitlines()[1:-1], ["AB -> 12 0B", "19 -> 12"])

    def test_wrong_archive_rejected_before_map_inspection(self):
        with TemporaryDirectory() as directory:
            archive = Path(directory) / "invented.zip"
            size = json.loads(m1.M1_INVENTORY.read_text(encoding="utf-8"))["package"]["bytes"]
            archive.write_bytes(bytes(size))
            errors = StringIO()
            with (patch("sys.argv", ["inspect", str(archive)]), redirect_stderr(errors),
                  patch.object(m1, "service_map") as inspect, self.assertRaises(SystemExit)):
                m1.main()
            inspect.assert_not_called()
            self.assertIn("ZIP digest differs", errors.getvalue())
            self.assertNotIn(directory, errors.getvalue())
