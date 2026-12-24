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