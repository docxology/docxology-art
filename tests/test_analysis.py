"""Unit tests for the optional visual-analysis pipeline.

These tests need the analysis-only dependencies (numpy, scikit-learn, Pillow).
They are skipped by the plain standard-library suite; run them with:

    uv run --with numpy --with scikit-learn --with pillow \
        python3 -m unittest tests.test_analysis -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    import numpy as np
    from PIL import Image

    from scripts import analyze_images as analysis
except ImportError:  # pragma: no cover - plain stdlib test runs
    analysis = None  # type: ignore[assignment]


@unittest.skipUnless(analysis is not None, "analysis dependencies not installed")
class AnalysisTests(unittest.TestCase):
    def test_robust_scale_keeps_outliers_bounded(self) -> None:
        values = np.array([[-100.0], [0.0], [1.0], [2.0], [100.0]])
        scaled = analysis._robust_scale(values)
        self.assertGreaterEqual(float(scaled.min()), -1.15)
        self.assertLessEqual(float(scaled.max()), 1.15)
        self.assertLess(abs(float(scaled[1, 0])), 0.2)

    def test_palette_and_average_hash_are_well_formed(self) -> None:
        image = Image.new("RGB", (64, 64), "white")
        for x in range(32):
            for y in range(32):
                image.putpixel((x, y), (20, 40, 80))
        palette, average_hash = analysis._palette_and_hash(image)
        self.assertEqual(len(palette), 6)
        for colour in palette:
            self.assertRegex(colour, r"^#[0-9a-f]{6}$")
        self.assertRegex(average_hash, r"^[0-9a-f]{16}$")

    def test_cluster_labels_use_distinctive_tags(self) -> None:
        assignments = np.array([0, 0, 0, 0, 1, 1, 1, 1])
        tags = [
            ["drawing", "ants"],
            ["drawing", "ants"],
            ["drawing", "ants"],
            ["drawing", "ants"],
            ["drawing", "brain"],
            ["drawing", "brain"],
            ["drawing", "brain"],
            ["drawing", "brain"],
        ]
        global_counts = analysis.Counter(tag for row in tags for tag in row)
        labels = analysis._cluster_labels(
            assignments, tags, 2, global_counts, len(tags)
        )
        self.assertEqual(labels[0], ["ants"])
        self.assertEqual(labels[1], ["brain"])

    def test_aggregates_prefer_manifest_tiers_and_fill_zero_years(self) -> None:
        records = [
            {
                "id": "1",
                "year": 2019,
                "month": "2019-01",
                "views": "10",
                "tags": ["a", "b"],
                "collections": [{"slug": "x", "title": "X"}],
                "highres": {"bytes": 1000, "tier": "Large"},
            },
            {
                "id": "2",
                "year": 2021,
                "month": "2021-01",
                "views": "20",
                "tags": ["a"],
                "collections": [],
                "highres": {"bytes": 3000, "tier": "Large"},
            },
        ]
        manifest = {
            "1": {"bytes": 2 * 1024 * 1024, "tier": "Medium 640", "width": 640, "height": 480},
            "2": {"bytes": 4 * 1024 * 1024, "tier": "X-Large 4K", "width": 4096, "height": 4096},
        }
        metrics = {
            "1": {"brightness": 0.8, "ink": 0.1, "contrast": 0.2},
            "2": {"brightness": 0.6, "ink": 0.2, "contrast": 0.3},
        }
        clusters = [{"id": 0, "label": "Cluster", "size": 2}]
        points = {"1": {"x": 0, "y": 0}, "2": {"x": 1, "y": 1}}
        aggregates = analysis._aggregates(
            records, manifest, metrics, clusters, points
        )
        self.assertEqual([item["year"] for item in aggregates["timeline"]], [2019, 2020, 2021])
        self.assertEqual(aggregates["timeline"][1]["count"], 0)
        self.assertEqual(aggregates["tiers"], {"Medium 640": 1, "X-Large 4K": 1})
        self.assertEqual(aggregates["orientation"], {"landscape": 1, "square": 1})
        self.assertEqual(aggregates["metrics_summary"]["median_mb"], 3.0)
        self.assertEqual(aggregates["metrics_summary"]["total_mb"], 6.0)

    def test_hash_pairs_requires_embedding_agreement(self) -> None:
        embeddings = np.array(
            [[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]], dtype=np.float64
        )
        hashes = ["0000000000000000", "0000000000000000", "ffffffffffffffff"]
        duplicates, outliers = analysis._hash_pairs(hashes, embeddings, ["a", "b", "c"])
        self.assertEqual(len(duplicates["groups"]), 1)
        self.assertEqual(duplicates["groups"][0]["ids"], ["a", "b"])
        self.assertEqual(duplicates["groups"][0]["score"], 1.0)
        self.assertIn("c", outliers)


if __name__ == "__main__":
    unittest.main()
