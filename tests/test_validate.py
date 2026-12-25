"""Tests for scripts/validate.py contract checks."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import validate as archive_validate  # noqa: E402


class ValidateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "data").mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_analysis(self, payload: dict) -> None:
        text = "window.DOCXOLOGY_ART_ANALYSIS = " + json.dumps(payload) + ";\n"
        (self.root / "data" / "analysis.js").write_text(text, encoding="utf-8")

    def _analysis(self) -> dict:
        ids = ["1", "2"]
        return {
            "count": len(ids),
            "points": {
                photo_id: {"x": 0.0, "y": 0.0, "z": 0.0, "px": 0.0, "py": 0.0, "cluster": 0}
                for photo_id in ids
            },
            "clusters": [{"id": 0, "label": "cluster", "representative": "1", "size": 2}],
            "neighbors": {
                photo_id: [{"id": other, "score": 0.9} for other in ids if other != photo_id]
                for photo_id in ids
            },
            "closest_pairs": [],
            "outliers": [],
            "metrics": {
                photo_id: {"palette": ["#ffffff"], "hash": "0" * 16} for photo_id in ids
            },
            "duplicates": {"groups": []},
            "aggregates": {"timeline": []},
        }

    def test_non_object_artworks_payload_reports_error(self) -> None:
        for payload in ("[]", '"text"', "5"):
            (self.root / "data" / "artworks.json").write_text(payload, encoding="utf-8")
            errors, _ = archive_validate.validate(self.root)
            self.assertIn("artworks.json: top level must be an object", errors)

    def _write_artworks(self) -> None:
        payload = {"count": 2, "artworks": [{"id": "1"}, {"id": "2"}]}
        (self.root / "data" / "artworks.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )

    def _licensed_record(self, photo_id: str) -> dict:
        return {
            "id": photo_id,
            "title": f"Work {photo_id}",
            "slug": f"work-{photo_id}",
            "highres": {"url": "https://example.invalid/highres.jpg"},
            "thumb": {"url": "https://example.invalid/thumb.jpg"},
            "collections": [],
            "license": "2",
            "license_name": "CC BY-NC 2.0",
            "license_url": "https://creativecommons.org/licenses/by-nc/2.0/",
            "flickr_url": f"https://www.flickr.com/photos/docxology/{photo_id}",
        }

    def test_license_and_attribution_fields_are_required(self) -> None:
        for field in ("license", "license_name", "license_url", "flickr_url"):
            record = self._licensed_record("1")
            del record[field]
            payload = {"count": 1, "artworks": [record]}
            (self.root / "data" / "artworks.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )
            errors, _ = archive_validate.validate(self.root)
            self.assertIn(f"artwork 1: missing {field}", errors)

    def test_invalid_license_url_and_flickr_url_are_rejected(self) -> None:
        record = self._licensed_record("1")
        record["license_url"] = "https://example.invalid/license"
        record["flickr_url"] = "https://example.invalid/1"
        payload = {"count": 1, "artworks": [record]}
        (self.root / "data" / "artworks.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )
        errors, _ = archive_validate.validate(self.root)
        self.assertTrue(any("license_url must be a CC BY-NC URL" in e for e in errors))
        self.assertTrue(any("flickr_url is not a Flickr URL" in e for e in errors))

    def test_license_summary_must_match_artworks(self) -> None:
        payload = {"count": 1, "artworks": [self._licensed_record("1")]}
        (self.root / "data" / "artworks.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )
        (self.root / "LICENSE-IMAGES.md").write_text(
            "- 1 work: [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)\n",
            encoding="utf-8",
        )
        errors, _ = archive_validate.validate(self.root)
        self.assertIn("LICENSE-IMAGES.md: license summary does not match artworks.json", errors)

    def test_analysis_requires_documented_counts(self) -> None:
        self._write_artworks()
        self._write_analysis(self._analysis())
        errors, _ = archive_validate.validate(self.root)
        self.assertIn("data/analysis.js: expected 12 clusters, found 1", errors)
        self.assertTrue(any("has 1 neighbours, expected 12" in message for message in errors))
        self.assertTrue(any("closest_pairs must contain 24 pairs" in message for message in errors))
        self.assertTrue(any("outliers must contain 12 ids" in message for message in errors))

    def test_analysis_rejects_duplicate_and_self_neighbours(self) -> None:
        self._write_artworks()
        payload = self._analysis()
        payload["neighbors"]["1"] = [{"id": "1", "score": 0.9}] * 2 + [
            {"id": "2", "score": 0.9}
        ] * 10
        self._write_analysis(payload)
        errors, _ = archive_validate.validate(self.root)
        self.assertIn("data/analysis.js: 1 has duplicate neighbours", errors)
        self.assertIn("data/analysis.js: 1 is its own neighbour", errors)


if __name__ == "__main__":
    unittest.main()