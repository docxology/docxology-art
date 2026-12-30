"""Check that the correction measures fields independently of the chart labels."""

import unittest
from pathlib import Path

from scripts.manuscript_evidence import image_counts, measurements, year_counts

ROOT = Path(__file__).resolve().parents[1]


class ArchiveEvidence(unittest.TestCase):
    def test_tier_label_does_not_set_actual_long_edge(self):
        base = {
            "tier": "Large 2048", "width": 1200, "bytes": 512,
            "thumb": {"tier": "Local 640", "width": 410, "height": 639, "bytes": 42},
        }
        values = image_counts([dict(base, height=h) for h in (1841, 2048)])
        self.assertEqual(values["nominal_tiers"]["Large 2048"]["works"], 2)
        self.assertEqual(values["measured_long_edge_min_px"]["2048"], {"works": 1, "percent": 50})
        self.assertEqual(values["thumbnail_long_edges"][639], 2)

    def test_calendar_series_are_separate(self):
        row = {"date": "2016-10-03", "date_upload": "2017-12-01", "year": 2016}
        values = year_counts([row])
        self.assertEqual(values["date_taken"]["annual"], {2016: 1})
        self.assertEqual(values["date_upload"]["annual"], {2017: 1})
        self.assertEqual(values["different_years"], 1)
        with self.assertRaisesRegex(ValueError, "date-taken"):
            year_counts([dict(row, year=2017)])

    @unittest.skipUnless((ROOT / "data/artworks.json").is_file(), "needs the retained export")
    def test_descriptor_against_archived_inputs(self):
        evidence = measurements(ROOT)
        archive = evidence["archive"]
        self.assertEqual(archive["works"], 943)
        self.assertEqual(archive["nominal_tiers"]["X-Large 4K"]["works"], 867)
        self.assertEqual(archive["measured_long_edge_min_px"], {
            "1024": {"works": 933, "percent": 98.9},
            "2048": {"works": 909, "percent": 96.4},
        })
        dates = evidence["chronology"]
        self.assertEqual(dates["different_years"], 11)
        self.assertEqual(dates["date_taken"]["annual"][2017], 186)
        self.assertEqual(dates["date_upload"]["annual"][2017], 187)
        for field in ("date_taken", "date_upload"):
            totals = dates[field]["cumulative"]
            self.assertEqual([totals[y] for y in (2018, 2019, 2026)], [617, 775, 943])
