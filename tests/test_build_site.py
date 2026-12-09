"""Tests for scripts/build_site.py using a throwaway archive root."""

from __future__ import annotations

import base64
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import build_site  # noqa: E402

# A 1x1 JPEG, used only so the referenced paths are real files.
TINY_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRof"
    "Hh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAAB"
    "AAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AVN//2Q=="
)


class BuildSiteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "data").mkdir()
        for folder in ("images/highres", "images/thumbs"):
            (self.root / folder).mkdir(parents=True)

        self.artworks = [
            {
                "id": "1001",
                "title": "Harbor Light",
                "desc": "<p>Salt &amp; light</p>",
                "tags": ["sea", "light"],
                "date": "2021-04-03 10:00:00",
                "date_upload": "2021-04-05 12:00:00",
                "views": "1200",
                "flickr_url": "https://www.flickr.com/photos/docxology/1001",
                "license": "14",
                "license_name": "CC BY-NC 4.0",
                "license_url": "https://creativecommons.org/licenses/by-nc/4.0/",
                "slug": "harbor-light",
                "year": 2021,
                "decade": "2020s",
                "month": "2021-04",
                "collections": [{"slug": "harbors", "title": "Harbors"}],
                "highres": {"tier": "X-Large 4K", "file": "images/highres/1001.jpg"},
                "thumb": {"file": "images/thumbs/1001.jpg"},
            },
            {
                "id": "1002",
                "title": "Night Bloom",
                "desc": "Ink and moon.",
                "tags": ["moon", "night"],
                "date": "2019-02-01 09:30:00",
                "date_upload": "2019-02-02 09:30:00",
                "views": "77",
                "flickr_url": "https://www.flickr.com/photos/docxology/1002",
                "license": "15",
                "license_name": "CC BY-NC-SA 4.0",
                "license_url": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
                "slug": "night-bloom",
                "year": 2019,
                "decade": "2010s",
                "month": "2019-02",
                "highres": {"tier": "X-Large 4K", "file": "images/highres/1002.jpg"},
                "thumb": {"file": "images/thumbs/1002.jpg"},
            },
        ]
        self.manifest = {
            "schema_version": "docxology-art.images.v1",
            "generated_at": "2026-12-09T00:00:00Z",
            "tier": "4k",
            "count": 2,
            "complete": True,
            "totals": {"highres_bytes": 35801, "thumb_bytes": 5801},
            "images": {
                "1001": {
                    "file": "images/highres/1001.jpg",
                    "width": 1600,
                    "height": 900,
                    "bytes": 12345,
                    "tier": "X-Large 4K",
                    "thumb": {
                        "file": "images/thumbs/1001.jpg",
                        "width": 640,
                        "height": 360,
                        "bytes": 2345,
                    },
                },
                "1002": {
                    "file": "images/highres/1002.jpg",
                    "width": 900,
                    "height": 1600,
                    "bytes": 23456,
                    "tier": "X-Large 4K",
                    "thumb": {
                        "file": "images/thumbs/1002.jpg",
                        "width": 360,
                        "height": 640,
                        "bytes": 3456,
                    },
                },
            },
            "failures": [],
        }
        self.collections = {
            "schema_version": "docxology-art.collections.v1",
            "generated_at": "2026-12-09T00:00:00Z",
            "count": 1,
            "collections": [
                {
                    "slug": "harbors",
                    "title": "Harbors",
                    "intro": "Harbors and coasts.",
                    "tags": ["sea"],
                    "keywords": ["Harbor"],
                    "count": 2,
                    "member_ids": ["1001", "1002"],
                }
            ],
        }

        self.write_json(self.root / "data/artworks.json", self.artworks)
        self.write_json(self.root / "data/image-manifest.json", self.manifest)
        self.write_json(self.root / "data/collections.json", self.collections)
        for relative in (
            "images/highres/1001.jpg",
            "images/highres/1002.jpg",
            "images/thumbs/1001.jpg",
            "images/thumbs/1002.jpg",
        ):
            (self.root / relative).write_bytes(TINY_JPEG)

    def tearDown(self) -> None:
        self.temp.cleanup()

    # -- helpers -----------------------------------------------------------

    @staticmethod
    def write_json(path: Path, payload: object) -> None:
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def run_build(self, *extra: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = build_site.main(["--root", str(self.root), *extra])
        return code, stdout.getvalue(), stderr.getvalue()

    def load_site(self) -> dict:
        raw = (self.root / "data/artworks.js").read_text(encoding="utf-8")
        self.assertTrue(raw.startswith("window.DOCXOLOGY_ART = "))
        self.assertTrue(raw.rstrip().endswith(";"))
        return json.loads(raw[raw.index("{") : raw.rindex("}") + 1])

    def load_stats(self) -> dict:
        return json.loads((self.root / "data/stats.json").read_text(encoding="utf-8"))

    # -- tests -------------------------------------------------------------

    def test_build_output_shape(self) -> None:
        code, stdout, stderr = self.run_build()
        self.assertEqual(code, 0, stderr)
        self.assertIn("built 2 artworks", stdout)

        payload = self.load_site()
        self.assertEqual(payload["schema_version"], "docxology-art.site.v1")
        self.assertRegex(payload["generated_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertEqual(payload["count"], 2)

        self.assertEqual(len(payload["collections"]), 1)
        collection = payload["collections"][0]
        self.assertEqual(collection["slug"], "harbors")
        self.assertEqual(collection["title"], "Harbors")
        self.assertEqual(collection["intro"], "Harbors and coasts.")
        self.assertEqual(collection["count"], 2)

        self.assertEqual(len(payload["artworks"]), 2)
        artworks = {artwork["id"]: artwork for artwork in payload["artworks"]}
        first = artworks["1001"]
        self.assertEqual(first["title"], "Harbor Light")
        self.assertEqual(first["desc"], "Salt & light")
        self.assertEqual(first["tags"], ["sea", "light"])
        self.assertEqual(first["date"], "2021-04-03 10:00:00")
        self.assertEqual(first["year"], 2021)
        self.assertEqual(first["decade"], "2020s")
        self.assertEqual(first["month"], "2021-04")
        self.assertEqual(first["views"], "1200")
        self.assertEqual(first["license_name"], "CC BY-NC 4.0")
        self.assertEqual(first["license_url"], "https://creativecommons.org/licenses/by-nc/4.0/")
        self.assertEqual(first["slug"], "harbor-light")
        self.assertEqual(first["collections"], [{"slug": "harbors", "title": "Harbors"}])
        self.assertEqual(
            set(first["highres"]),
            {"file", "width", "height", "bytes", "tier"},
        )
        self.assertEqual(first["highres"]["file"], "images/highres/1001.jpg")
        self.assertEqual(first["highres"]["width"], 1600)
        self.assertEqual(first["highres"]["height"], 900)
        self.assertEqual(first["highres"]["bytes"], 12345)
        self.assertEqual(first["highres"]["tier"], "X-Large 4K")
        self.assertEqual(
            set(first["thumb"]),
            {"file", "width", "height", "bytes"},
        )
        self.assertEqual(first["thumb"]["file"], "images/thumbs/1001.jpg")
        self.assertEqual(first["thumb"]["width"], 640)
        self.assertEqual(first["thumb"]["height"], 360)

        second = artworks["1002"]
        self.assertEqual(second["collections"], [{"slug": "harbors", "title": "Harbors"}])

        self.assertEqual(payload["stats"], self.load_stats())

    def test_stats_counts_and_orientations(self) -> None:
        code, _, stderr = self.run_build()
        self.assertEqual(code, 0, stderr)
        stats = self.load_stats()

        self.assertEqual(stats["schema_version"], "docxology-art.stats.v1")
        self.assertEqual(stats["count"], 2)
        self.assertEqual(stats["image_count"], 2)
        self.assertEqual(stats["years"], {"min": 2019, "max": 2021})
        self.assertEqual(
            stats["decades"],
            [{"label": "2010s", "count": 1}, {"label": "2020s", "count": 1}],
        )
        self.assertEqual(
            stats["collections"],
            [{"slug": "harbors", "title": "Harbors", "count": 2}],
        )
        self.assertEqual(
            stats["top_tags"],
            [
                {"tag": "light", "count": 1},
                {"tag": "moon", "count": 1},
                {"tag": "night", "count": 1},
                {"tag": "sea", "count": 1},
            ],
        )
        self.assertEqual(
            stats["orientations"], {"landscape": 1, "portrait": 1, "square": 0}
        )
        self.assertEqual(stats["tag_count"], 4)
        self.assertEqual(
            stats["license_counts"],
            [
                {"name": "CC BY-NC 4.0", "count": 1},
                {"name": "CC BY-NC-SA 4.0", "count": 1},
            ],
        )
        self.assertEqual(
            stats["totals"],
            {"highres_bytes": 35801, "thumb_bytes": 5801, "all_bytes": 41602},
        )

    def test_check_stability_and_stale_detection(self) -> None:
        code, _, stderr = self.run_build()
        self.assertEqual(code, 0, stderr)

        site_path = self.root / "data/artworks.js"
        stats_path = self.root / "data/stats.json"
        site_before = site_path.read_bytes()
        stats_before = stats_path.read_bytes()

        code, _, stderr = self.run_build("--check")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(site_path.read_bytes(), site_before)
        self.assertEqual(stats_path.read_bytes(), stats_before)

        changed = json.loads((self.root / "data/artworks.json").read_text(encoding="utf-8"))
        records = changed["artworks"] if isinstance(changed, dict) else changed
        records[0]["title"] = "Harbor Night"
        self.write_json(self.root / "data/artworks.json", changed)

        code, _, stderr = self.run_build("--check")
        self.assertEqual(code, 1)
        self.assertIn("stale", stderr)
        self.assertIn("data/artworks.js", stderr)
        self.assertEqual(site_path.read_bytes(), site_before)
        self.assertEqual(stats_path.read_bytes(), stats_before)

        code, _, stderr = self.run_build()
        self.assertEqual(code, 0, stderr)
        code, _, stderr = self.run_build("--check")
        self.assertEqual(code, 0, stderr)

        stats_path.write_text(stats_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        code, _, stderr = self.run_build("--check")
        self.assertEqual(code, 1)
        self.assertIn("data/stats.json", stderr)

    def test_check_reports_missing_outputs(self) -> None:
        code, _, stderr = self.run_build("--check")
        self.assertEqual(code, 1)
        self.assertIn("stale", stderr)
        self.assertFalse((self.root / "data/artworks.js").exists())
        self.assertFalse((self.root / "data/stats.json").exists())

    def test_missing_image_fails_then_allow_missing_warns(self) -> None:
        (self.root / "images/highres/1001.jpg").unlink()

        code, _, stderr = self.run_build()
        self.assertEqual(code, 1)
        self.assertIn("missing image data", stderr)
        self.assertIn("missing high-res file", stderr)
        self.assertIn("1001", stderr)
        self.assertFalse((self.root / "data/artworks.js").exists())
        self.assertFalse((self.root / "data/stats.json").exists())

        code, _, stderr = self.run_build("--allow-missing")
        self.assertEqual(code, 0, stderr)
        self.assertIn("warning:", stderr)
        self.assertIn("missing high-res file", stderr)

        stats = self.load_stats()
        self.assertEqual(stats["count"], 2)
        # The manifest still records the image metadata, even though the
        # high-res file itself is absent from this partial preview.
        self.assertEqual(stats["image_count"], 2)
        self.assertEqual(
            stats["totals"],
            {"highres_bytes": 23456, "thumb_bytes": 5801, "all_bytes": 29257},
        )
        self.assertEqual(sum(stats["orientations"].values()), 2)
        self.assertEqual(len(self.load_site()["artworks"]), 2)

    def test_missing_manifest_entry_is_reported(self) -> None:
        manifest = json.loads(
            (self.root / "data/image-manifest.json").read_text(encoding="utf-8")
        )
        del manifest["images"]["1002"]
        self.write_json(self.root / "data/image-manifest.json", manifest)

        code, _, stderr = self.run_build()
        self.assertEqual(code, 1)
        self.assertIn("no entry in the image manifest", stderr)
        self.assertIn("1002", stderr)

        code, _, stderr = self.run_build("--allow-missing")
        self.assertEqual(code, 0, stderr)
        self.assertIn("warning:", stderr)
        self.assertIn("no entry in the image manifest", stderr)

    def test_custom_output_paths(self) -> None:
        out_js = self.root / "build/site.js"
        out_stats = self.root / "build/stats.json"
        code, _, stderr = self.run_build(
            "--out-js",
            str(out_js),
            "--out-stats",
            str(out_stats),
        )
        self.assertEqual(code, 0, stderr)
        self.assertTrue(out_js.is_file())
        self.assertTrue(out_stats.is_file())
        self.assertFalse((self.root / "data/artworks.js").exists())


if __name__ == "__main__":
    unittest.main()
