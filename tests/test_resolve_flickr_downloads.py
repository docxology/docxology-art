"""Tests for fresh Flickr download-link resolution (no network)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import resolve_flickr_downloads as resolver  # noqa: E402

PAGE_4K = """
<html><body>
<a href="https://www.flickr.com/photo_download.gne?size=4k&amp;id=123&amp;secret=abc">
Download the X-Large 4K size
</a>
<small>(4096 &times; 2802)</small>
</body></html>
"""

PAGE_NO_4K = """
<html><body><p>This photo has no 4K rendition.</p></body></html>
"""

INDEX_PAGE = """
<html><body>
<a href="/photos/daniel_friedman/123/sizes/l/">Large 1024</a>
<a href="/photos/daniel_friedman/123/sizes/k/">Large 2048</a>
</body></html>
"""

PAGE_2048 = """
<html><body>
<a href="https://www.flickr.com/photo_download.gne?size=k&amp;id=123&amp;secret=xyz">
Download the Large 2048 size
</a>
</body></html>
"""

INDEX_SMALL = """
<html><body>
<a href="/photos/daniel_friedman/123/sizes/z/">Medium 640</a>
<a href="/photos/daniel_friedman/123/sizes/m/">Small 240</a>
</body></html>
"""

PAGE_640 = """
<html><body>
<a href="https://www.flickr.com/photo_download.gne?size=z&amp;id=123&amp;secret=small">
Download the Medium 640 size
</a>
</body></html>
"""


class ParserTests(unittest.TestCase):
    def test_parse_download_unescapes_ampersands(self) -> None:
        parsed = resolver.parse_download(PAGE_4K, size_slug="4k")
        self.assertIsNotNone(parsed)
        slug, photo_id, url = parsed
        self.assertEqual((slug, photo_id), ("4k", "123"))
        self.assertIn("size=4k&id=123&secret=abc", url)
        self.assertNotIn("&amp;", url)

    def test_parse_download_filters_by_size(self) -> None:
        self.assertIsNone(resolver.parse_download(PAGE_4K, size_slug="k"))

    def test_parse_available_slugs_preserves_order(self) -> None:
        self.assertEqual(resolver.parse_available_slugs(INDEX_PAGE), ["l", "k"])


class ResolveTests(unittest.TestCase):
    def test_preferred_size_uses_one_page(self) -> None:
        with mock.patch.object(resolver, "fetch_html", return_value=PAGE_4K) as fetch:
            record = resolver.resolve_one(
                "123",
                base="https://www.flickr.com/photos/43693624@N07",
                tier="4k",
                timeout=1,
            )
        self.assertEqual(record["tier"], "X-Large 4K")
        self.assertEqual(record["size"], "4k")
        self.assertIn("secret=abc", record["url"])
        self.assertEqual(fetch.call_count, 1)

    def test_falls_back_to_index_and_next_size(self) -> None:
        pages = [PAGE_NO_4K, INDEX_PAGE, PAGE_2048]
        with mock.patch.object(resolver, "fetch_html", side_effect=pages) as fetch:
            record = resolver.resolve_one(
                "123",
                base="https://www.flickr.com/photos/43693624@N07",
                tier="4k",
                timeout=1,
            )
        self.assertEqual(record["tier"], "Large 2048")
        self.assertEqual(record["size"], "k")
        self.assertEqual(fetch.call_count, 3)

    def test_falls_back_to_small_size_when_no_highres_exists(self) -> None:
        pages = [PAGE_NO_4K, INDEX_SMALL, PAGE_640]
        with mock.patch.object(resolver, "fetch_html", side_effect=pages):
            record = resolver.resolve_one(
                "123",
                base="https://www.flickr.com/photos/43693624@N07",
                tier="4k",
                timeout=1,
            )
        self.assertEqual(record["tier"], "Medium 640")
        self.assertEqual(record["size"], "z")

    def test_raises_when_no_size_is_available(self) -> None:
        pages = [PAGE_NO_4K, INDEX_PAGE, PAGE_NO_4K, PAGE_NO_4K]
        with mock.patch.object(resolver, "fetch_html", side_effect=pages):
            with self.assertRaises(resolver.ResolveError):
                resolver.resolve_one(
                    "123",
                    base="https://www.flickr.com/photos/43693624@N07",
                    tier="4k",
                    timeout=1,
                )


class StoreTests(unittest.TestCase):
    def test_round_trip_and_failure_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "downloads.json"
            store = resolver.Store(path)
            store.failure("123", "temporary")
            store.success(
                "123",
                {
                    "tier": "X-Large 4K",
                    "size": "4k",
                    "url": "https://www.flickr.com/photo_download.gne?size=4k&id=123&secret=abc",
                },
            )
            reloaded = resolver.Store(path)
            self.assertIsNotNone(reloaded.get("123"))
            payload = reloaded._existing
            self.assertEqual(payload["count"], 1)
            self.assertEqual(payload["failures"], [])


if __name__ == "__main__":
    unittest.main()
