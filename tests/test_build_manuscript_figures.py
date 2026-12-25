"""Tests for scripts/build_manuscript_figures.py input validation.

The module imports matplotlib; the whole test class is skipped when the
optional analysis dependencies are not installed.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from scripts import build_manuscript_figures as figures
except ImportError:  # matplotlib is an optional analysis dependency
    figures = None


def _analysis_payload() -> dict:
    return {
        "count": 1,
        "points": {"1": {"x": 0.0, "y": 0.0, "cluster": 0}},
        "clusters": [{"id": 0, "label": "cluster"}],
        "projection": {"tsne": {}},
    }


def _artworks_payload() -> dict:
    return {
        "count": 1,
        "artworks": [
            {
                "id": "1",
                "year": 2021,
                "highres": {"tier": "X-Large 4K"},
            }
        ],
    }


def _stats_payload() -> dict:
    return {"count": 1, "years": {"min": 2021, "max": 2021}}


@unittest.skipIf(figures is None, "matplotlib is not installed")
class ManuscriptFigureInputTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.analysis_path = root / "analysis.js"
        self.artworks_path = root / "artworks.js"
        self.stats_path = root / "stats.json"
        self.analysis_path.write_text(
            "window.DOCXOLOGY_ART_ANALYSIS = "
            + json.dumps(_analysis_payload())
            + ";\n",
            encoding="utf-8",
        )
        self.artworks_path.write_text(
            "window.DOCXOLOGY_ART = " + json.dumps(_artworks_payload()) + ";\n",
            encoding="utf-8",
        )
        self.stats_path.write_text(
            json.dumps(_stats_payload()), encoding="utf-8"
        )
        self.patches = [
            mock.patch.object(figures, "ANALYSIS_PATH", self.analysis_path),
            mock.patch.object(figures, "ARTWORKS_PATH", self.artworks_path),
            mock.patch.object(figures, "STATS_PATH", self.stats_path),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self) -> None:
        for patch in self.patches:
            patch.stop()
        self.temp.cleanup()

    def _write_analysis(self, payload: dict) -> None:
        self.analysis_path.write_text(
            "window.DOCXOLOGY_ART_ANALYSIS = " + json.dumps(payload) + ";\n",
            encoding="utf-8",
        )

    def _write_artworks(self, payload: dict) -> None:
        self.artworks_path.write_text(
            "window.DOCXOLOGY_ART = " + json.dumps(payload) + ";\n",
            encoding="utf-8",
        )

    def test_valid_inputs_load(self) -> None:
        analysis, artworks, stats = figures._load_inputs()
        self.assertEqual(analysis["count"], 1)
        self.assertEqual(artworks["count"], 1)
        self.assertEqual(stats["years"]["min"], 2021)

    def test_analysis_count_mismatch_is_rejected(self) -> None:
        payload = _analysis_payload()
        payload["count"] = 2
        self._write_analysis(payload)
        with self.assertRaises(figures.FigureDataError) as caught:
            figures._load_inputs()
        self.assertIn("analysis count", str(caught.exception))

    def test_unknown_cluster_is_rejected(self) -> None:
        payload = _analysis_payload()
        payload["points"]["1"]["cluster"] = 9
        self._write_analysis(payload)
        with self.assertRaises(figures.FigureDataError) as caught:
            figures._load_inputs()
        self.assertIn("unknown clusters", str(caught.exception))

    def test_unexpected_resolution_tier_is_rejected(self) -> None:
        payload = _artworks_payload()
        payload["artworks"][0]["highres"]["tier"] = "Imaginary 9000"
        self._write_artworks(payload)
        with self.assertRaises(figures.FigureDataError) as caught:
            figures._load_inputs()
        self.assertIn("unexpected resolution tier", str(caught.exception))

    def test_missing_year_is_rejected(self) -> None:
        payload = _artworks_payload()
        payload["artworks"][0]["year"] = None
        self._write_artworks(payload)
        with self.assertRaises(figures.FigureDataError) as caught:
            figures._load_inputs()
        self.assertIn("has no year", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
