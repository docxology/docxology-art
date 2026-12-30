"""Check the manuscript navigation and the local Markdown edition."""

import re
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SOURCE = DOCS / "manuscript"
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ManuscriptLinks(unittest.TestCase):
    def test_reading_order_links_to_authored_sections(self) -> None:
        index = (DOCS / "documentation-index.md").read_text(encoding="utf-8")
        self.assertIn("(manuscript/README.md#source-order)", index)
        self.assertNotIn("manuscript/output/web/_combined_manuscript.md", index)
        for link in LINK.findall(index):
            if link.startswith("manuscript/"):
                self.assertTrue((DOCS / link).is_file(), link)

        guide = (SOURCE / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Source order", guide)
        sections = sorted(p.name for p in SOURCE.glob("[0-9]*.md"))
        self.assertTrue(sections)
        self.assertEqual([p for p in LINK.findall(guide) if p in sections], sections)

    @unittest.skipUnless(find_spec("yaml"), "install the development dependency PyYAML")
    def test_combined_markdown_reaches_source_assets(self) -> None:
        from scripts._docxology_standard.manuscript import render_manuscript

        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "nested" / "web"
            render_manuscript(ROOT, out, formats=("md",))
            text = (out / "_combined_manuscript.md").read_text(encoding="utf-8")
            links = {link for link in LINK.findall(text) if link.endswith((".png", ".bib"))}
            expected = {
                "figures/resolution.png", "figures/timeline.png",
                "figures/embedding-map.png", "references.bib",
            }
            self.assertEqual(
                {(out / unquote(link)).resolve(strict=True) for link in links},
                {(SOURCE / name).resolve(strict=True) for name in expected},
            )
