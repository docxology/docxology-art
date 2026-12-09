"""Unit tests for the dependency-free metadata sync stage."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import art_collections, sync_artworks  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SOURCE = FIXTURES / "source-artworks.json"
COLLECTIONS_SOURCE = FIXTURES / "art-collections.md"


def load_payload() -> dict:
    return json.loads(SOURCE.read_text(encoding="utf-8"))


def load_collections() -> list[art_collections.ArtCollection]:
    return art_collections.load_collections(COLLECTIONS_SOURCE)


class EnrichmentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = load_payload()
        self.collections = load_collections()
        self.records = sync_artworks.enrich_artworks(self.payload, self.collections)
        self.by_id = {record["id"]: record for record in self.records}

    def test_preserves_source_order_and_ids(self) -> None:
        self.assertEqual([record["id"] for record in self.records], ["1001", "1002", "1003"])

    def test_selects_expected_highres_tiers(self) -> None:
        self.assertEqual(self.by_id["1001"]["highres"]["tier"], "X-Large 4K")
        self.assertEqual(
            self.by_id["1001"]["highres"]["url"], "https://example.test/1001_4k.jpg"
        )
        self.assertEqual(
            self.by_id["1001"]["highres"]["file"], "images/highres/1001.jpg"
        )

        # No 4K copy: fall back to the next tier in the 4k policy.
        self.assertEqual(self.by_id["1002"]["highres"]["tier"], "X-Large 3K")
        self.assertEqual(
            self.by_id["1002"]["highres"]["url"], "https://example.test/1002_3k.jpg"
        )

        # No 4K or 3K copy: fall back to 2048.
        self.assertEqual(self.by_id["1003"]["highres"]["tier"], "Large 2048")
        self.assertEqual(
            self.by_id["1003"]["highres"]["url"], "https://example.test/1003_k.jpg"
        )

    def test_thumb_is_always_the_640_preview(self) -> None:
        for record in self.records:
            self.assertEqual(record["thumb"]["tier"], "Medium 640")
            self.assertEqual(
                record["thumb"]["file"], f"images/thumbs/{record['id']}.jpg"
            )

    def test_2048_policy_skips_larger_tiers(self) -> None:
        records = sync_artworks.enrich_artworks(self.payload, self.collections, "2048")
        by_id = {record["id"]: record for record in records}
        self.assertEqual(by_id["1001"]["highres"]["tier"], "Large 2048")
        self.assertEqual(
            by_id["1001"]["highres"]["url"], "https://example.test/1001_k.jpg"
        )

    def test_derived_fields(self) -> None:
        record = self.by_id["1001"]
        self.assertEqual(record["slug"], "markov-blanket-study")
        self.assertEqual(record["year"], 2024)
        self.assertEqual(record["decade"], "2020s")
        self.assertEqual(record["month"], "2024-05")
        self.assertEqual(record["tag_count"], 3)

    def test_source_fields_are_preserved(self) -> None:
        source = self.payload["artworks"][0]
        record = self.by_id["1001"]
        for field in (
            "desc",
            "tags",
            "date",
            "date_upload",
            "views",
            "media",
            "flickr_url",
            "license",
            "license_name",
            "license_url",
            "sizes",
        ):
            self.assertEqual(record[field], source[field], field)

    def test_tag_and_keyword_collections(self) -> None:
        # 1001 matches active-inference by tag.
        self.assertEqual(
            [entry["slug"] for entry in self.by_id["1001"]["collections"]],
            ["active-inference"],
        )
        # 1002 has no matching tag but its title contains "Free Energy".
        self.assertEqual(
            [entry["slug"] for entry in self.by_id["1002"]["collections"]],
            ["active-inference"],
        )
        # 1003 matches lettering-verse by tag and by keyword; it is recorded once.
        self.assertEqual(
            [entry["slug"] for entry in self.by_id["1003"]["collections"]],
            ["lettering-verse"],
        )

    def test_duplicate_id_is_rejected(self) -> None:
        payload = copy.deepcopy(self.payload)
        payload["artworks"].append(copy.deepcopy(payload["artworks"][0]))
        payload["count"] = len(payload["artworks"])
        with self.assertRaises(sync_artworks.SyncError) as context:
            sync_artworks.enrich_artworks(payload, self.collections)
        self.assertIn("1001", str(context.exception))
        self.assertIn("duplicate", str(context.exception))

    def test_missing_highres_is_rejected(self) -> None:
        payload = copy.deepcopy(self.payload)
        payload["artworks"] = [payload["artworks"][1]]
        payload["artworks"][0]["sizes"] = {
            "Medium 640": "https://example.test/1002_z.jpg"
        }
        payload["count"] = 1
        with self.assertRaises(sync_artworks.SyncError) as context:
            sync_artworks.enrich_artworks(payload, self.collections)
        self.assertIn("1002", str(context.exception))
        self.assertIn("high-resolution", str(context.exception))


class CollectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.collections = load_collections()

    def test_parses_curated_table(self) -> None:
        self.assertEqual(
            [collection.slug for collection in self.collections],
            ["active-inference", "lettering-verse"],
        )
        active = self.collections[0]
        self.assertEqual(active.title, "Active Inference")
        self.assertEqual(active.tags, ("activeinference", "freeenergy"))
        self.assertEqual(active.keywords, ("Active Inference", "Free Energy", "FEP"))
        self.assertEqual(self.collections[1].title, "Lettering & Verse")

    def test_tag_match_normalizes_whitespace_and_case(self) -> None:
        record = {"title": "Untitled", "tags": [" Active  Inference "]}
        self.assertEqual(
            [collection.slug for collection in art_collections.record_collections(
                record, self.collections
            )],
            ["active-inference"],
        )

    def test_keyword_match_is_case_insensitive(self) -> None:
        record = {"title": "On FREE energy and FEP", "tags": ["sketch"]}
        self.assertEqual(
            [collection.slug for collection in art_collections.record_collections(
                record, self.collections
            )],
            ["active-inference"],
        )

    def test_unmatched_record_gets_no_collections(self) -> None:
        record = {"title": "A Landscape", "tags": ["landscape"]}
        self.assertEqual(
            art_collections.record_collections(record, self.collections), []
        )

    def test_duplicate_slug_is_rejected(self) -> None:
        text = (
            "| Slug | Title | Intro | Tags | Title keywords |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| same | One | Intro | tag | keyword |\n"
            "| same | Two | Intro | tag | keyword |\n"
        )
        with self.assertRaises(ValueError) as context:
            art_collections.parse_collections(text)
        self.assertIn("duplicate", str(context.exception))


class SynchronizeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        base = Path(self.tempdir.name)
        self.out = base / "data" / "artworks.json"
        self.index_out = base / "data" / "artworks-index.json"
        self.collections_out = base / "data" / "collections.json"

    def args(self) -> list[str]:
        return [
            "--source",
            str(SOURCE),
            "--collections-source",
            str(COLLECTIONS_SOURCE),
            "--out",
            str(self.out),
            "--index-out",
            str(self.index_out),
            "--collections-out",
            str(self.collections_out),
        ]

    def write(self) -> int:
        with redirect_stdout(io.StringIO()):
            return sync_artworks.main(self.args())

    def test_writes_all_three_documents(self) -> None:
        self.assertEqual(self.write(), 0)
        self.assertTrue(self.out.exists())
        self.assertTrue(self.index_out.exists())
        self.assertTrue(self.collections_out.exists())

        master = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(master["schema_version"], "docxology-art.artworks.v1")
        self.assertEqual(master["count"], 3)
        self.assertEqual(master["source"]["count"], 3)
        self.assertEqual(master["source"]["repository"], "docxology/docxology")
        self.assertEqual(master["source"]["source_generated_at"], "2026-06-01")
        self.assertEqual(
            [record["id"] for record in master["artworks"]],
            ["1001", "1002", "1003"],
        )

        index = json.loads(self.index_out.read_text(encoding="utf-8"))
        self.assertEqual(index["schema_version"], "docxology-art.index.v1")
        self.assertEqual(index["fields"], list(sync_artworks.INDEX_FIELDS))
        self.assertEqual(index["count"], 3)
        self.assertEqual(index["artworks"][0]["thumb"], "images/thumbs/1001.jpg")
        self.assertEqual(
            index["artworks"][0]["highres"], "images/highres/1001.jpg"
        )
        self.assertEqual(
            index["artworks"][0]["collections"], ["active-inference"]
        )

        curated = json.loads(self.collections_out.read_text(encoding="utf-8"))
        self.assertEqual(curated["schema_version"], "docxology-art.collections.v1")
        self.assertEqual(curated["count"], 2)
        self.assertEqual(
            curated["source_sha256"],
            hashlib.sha256(COLLECTIONS_SOURCE.read_bytes()).hexdigest(),
        )
        entries = {entry["slug"]: entry for entry in curated["collections"]}
        self.assertEqual(entries["active-inference"]["count"], 2)
        self.assertEqual(
            entries["active-inference"]["member_ids"], ["1001", "1002"]
        )
        self.assertEqual(entries["active-inference"]["tags"], ["activeinference", "freeenergy"])
        self.assertEqual(
            entries["active-inference"]["keywords"],
            ["Active Inference", "Free Energy", "FEP"],
        )
        self.assertEqual(entries["lettering-verse"]["count"], 1)
        self.assertEqual(entries["lettering-verse"]["member_ids"], ["1003"])

    def test_rewrite_reuses_generated_at(self) -> None:
        self.assertEqual(self.write(), 0)
        first = self.out.read_text(encoding="utf-8")
        self.assertEqual(self.write(), 0)
        self.assertEqual(self.out.read_text(encoding="utf-8"), first)

    def test_check_passes_after_write(self) -> None:
        self.assertEqual(self.write(), 0)
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = sync_artworks.main(self.args() + ["--check"])
        self.assertEqual(code, 0)
        self.assertIn("up to date", stdout.getvalue())

    def test_check_detects_a_stale_file(self) -> None:
        self.assertEqual(self.write(), 0)
        with self.out.open("a", encoding="utf-8") as handle:
            handle.write(" ")
        stderr = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            code = sync_artworks.main(self.args() + ["--check"])
        self.assertEqual(code, 1)
        self.assertIn(str(self.out), stderr.getvalue())
        self.assertIn("stale", stderr.getvalue())
        # --check must not repair the file.
        self.assertTrue(self.out.read_text(encoding="utf-8").endswith("\n "))

    def test_check_detects_a_missing_file(self) -> None:
        self.assertEqual(self.write(), 0)
        self.index_out.unlink()
        stderr = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            code = sync_artworks.main(self.args() + ["--check"])
        self.assertEqual(code, 1)
        self.assertIn(str(self.index_out), stderr.getvalue())

    def test_dry_run_writes_nothing(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = sync_artworks.main(self.args() + ["--dry-run"])
        self.assertEqual(code, 0)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.index_out.exists())
        self.assertFalse(self.collections_out.exists())
        self.assertIn("artworks: 3", stdout.getvalue())
        self.assertIn("collections: 2", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
