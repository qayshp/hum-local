from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import check_docs


class DocumentationChecks(TestCase):
    """Run the command against a synthetic tracked tree without requiring Git."""

    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        (self.root / "Intro page.md").write_text("# Start!\n## More\n## More\n", encoding="utf-8")
        (self.root / "local").write_text("untracked", encoding="utf-8")

    def check(self, text, errors=0, history=False):
        (self.root / "README.md").write_text(text, encoding="utf-8")
        objects = {
            ("ls-files", "-z"): b"README.md\0Intro page.md\0",
            ("cat-file", "-t", "1234567"): b"commit\n",
            ("cat-file", "-t", "1234567:old.md"): b"blob\n",
            ("cat-file", "blob", "1234567:old.md"): b"# Removed\n",
        }
        out = StringIO()
        args = ["check_docs.py", "--history"] if history else ["check_docs.py"]
        with (
            patch.object(check_docs, "ROOT", self.root),
            patch.object(check_docs, "git", side_effect=lambda *args: objects.get(args)),
            patch.object(sys, "argv", args),
            redirect_stdout(out),
        ):
            self.assertEqual(check_docs.main(), int(bool(errors)), out.getvalue())
        self.assertIn(f", {errors} errors", out.getvalue())
        self.assertNotIn("PRIVATE_VALUE", out.getvalue())

    def test_titles_duplicate_headings_and_ignored_code(self):
        self.check("""[Start](<Intro page.md#start> "title")
[Again](Intro%20page.md#more-1)
[Lines](Intro%20page.md#L2-L3)
[Live](https://github.com/qayshp/hum-local/blob/main/Intro%20page.md#more)
[External](https://example.invalid/PRIVATE_VALUE)
`[Inline](absent.md)`
```sh
[Example](absent.md)
```
""")

    def test_missing_targets_and_bad_ranges_omit_private_destinations(self):
        for href in ("local", "PRIVATE_VALUE.md", "%2e%2e/PRIVATE_VALUE", "#PRIVATE_VALUE",
                     "Intro%20page.md#L3-L2", "Intro%20page.md#L4"):
            with self.subTest(href=href):
                self.check(f"[Example]({href})", errors=1)

    def test_packaged_guide_moves_away_from_its_neighbors(self):
        guide = "docs/windows-quickstart.md"
        (self.root / "docs").mkdir()
        (self.root / guide).write_text("# Start\n", encoding="utf-8")
        targets = {guide, "Intro page.md"}
        with patch.object(check_docs, "ROOT", self.root):
            check_docs.check_link(guide, "#start", targets, False, Counter())
            with self.assertRaisesRegex(check_docs.LinkError, "packaged Windows guide"):
                check_docs.check_link(guide, "../Intro%20page.md", targets, False, Counter())

    def test_pinned_links_require_local_objects_only_when_requested(self):
        url = "https://github.com/qayshp/hum-local/blob/"
        links = f"[Old]({url}1234567/old.md#removed)\n[Other]({url}7654321/PRIVATE_VALUE)"
        self.check(links)
        self.check(links, errors=1, history=True)
