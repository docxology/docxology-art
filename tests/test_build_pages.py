"""Tests for scripts/build_pages.py invariants using a throwaway archive root."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import build_pages  # noqa: E402


def _payload() -> dict:
    return {
        "schema_version": build_pages.SITE_SCHEMA,
        "count": 1,
        "stats": {},
        "collections": [],
        "artworks": [
            {
                "id": "1001",
                "title": "Harbor Light",
                "highres": {
                    "file": "images/highres/1001.jpg",
                    "width": 4000,
                    "height": 3000,
                    "bytes": 123456,
                    "tier": "X-Large 4K",
                },
                "thumb": {"file": "images/thumbs/1001.jpg"},
            }
        ],
    }


class BuildPagesTests(unittest.TestCase):
    def test_archived_html_receives_only_matching_bibliography(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site = root / "site"
            source = root / "docs/manuscript"
            web = source / "output/web"
            web.mkdir(parents=True)
            (web / "index.html").write_bytes(b"published")
            (source / "references.bib").write_bytes(b"original")
            with mock.patch.object(
                build_pages, "ARCHIVED_INDEX_SHA256", hashlib.sha256(b"published").hexdigest()
            ), mock.patch.object(
                build_pages, "ARCHIVED_BIB_SHA256", hashlib.sha256(b"original").hexdigest()
            ):
                self.assertEqual(build_pages._copy_docs(root, site), 1)
                build_pages._copy_manuscript(root, site)
                staged = site / "docs/manuscript/output/web/references.bib"
                self.assertEqual(staged.read_bytes(), b"original")
                self.assertFalse((web / "references.bib").exists())
                (source / "references.bib").write_bytes(b"changed")
                with self.assertRaises(build_pages.BuildError):
                    build_pages._copy_manuscript(root, site)
                (web / "references.bib").write_bytes(b"native")
                build_pages._copy_manuscript(root, site)
                self.assertEqual(staged.read_bytes(), b"native")

    def test_public_preview_payload_rewrites_highres_and_sets_fullres(self) -> None:
        payload = _payload()
        ids = build_pages._public_preview_payload(payload)
        self.assertEqual(ids, ["1001"])
        record = payload["artworks"][0]
        self.assertEqual(record["highres"]["file"], "images/display/1001.jpg")
        self.assertEqual(
            record["fullres_url"],
            "https://raw.githubusercontent.com/docxology/docxology-art/main/"
            "images/highres/1001.jpg",
        )
        self.assertTrue(record["public_preview"])
        self.assertEqual(record["highres"]["width"], 4000)
        self.assertEqual(record["highres"]["bytes"], 123456)
        self.assertTrue(payload["public_preview"])

    def test_resolve_output_rejects_protected_directories(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            for protected in ("images/highres", "images/thumbs", "data", "docs"):
                (root / protected).mkdir(parents=True, exist_ok=True)
                with self.assertRaises(build_pages.BuildError):
                    build_pages._resolve_output(root, root / protected / "out")
            with self.assertRaises(build_pages.BuildError):
                build_pages._resolve_output(root, root)
            with self.assertRaises(build_pages.BuildError):
                build_pages._resolve_output(root, root.parent)

    def test_enforce_size_fails_above_limit(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            (output / "blob.bin").write_bytes(b"x" * 64)
            with mock.patch.object(build_pages, "SIZE_LIMIT_BYTES", 10):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
                    io.StringIO()
                ):
                    self.assertEqual(build_pages._enforce_size(output), 1)
            self.assertEqual(build_pages._enforce_size(output), 0)

    def test_run_excludes_highres_and_rewrites_payload(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / "data").mkdir()
            (root / "images" / "thumbs").mkdir(parents=True)
            (root / "images" / "highres").mkdir(parents=True)
            (root / "images" / "highres" / "1001.jpg").write_bytes(b"highres")
            (root / "images" / "thumbs" / "1001.jpg").write_bytes(b"thumb")
            for viewer in build_pages.VIEWER_FILES:
                (root / viewer).write_text("x", encoding="utf-8")
            (root / "data" / "analysis.js").write_text(
                "window.DOCXOLOGY_ART_ANALYSIS = {};\n", encoding="utf-8"
            )
            (root / "data" / "stats.json").write_text("{}", encoding="utf-8")
            for provenance in build_pages.PROVENANCE_FILES:
                (root / provenance).write_text("x", encoding="utf-8")
            site_text = (
                build_pages.SITE_DATA_PREFIX
                + json.dumps(_payload())
                + ";\n"
            )
            (root / "data" / "artworks.js").write_text(site_text, encoding="utf-8")

            with mock.patch.object(
                build_pages, "_build_displays", return_value=(1, 0)
            ):
                args = build_pages._parser().parse_args(["--root", str(root)])
                with contextlib.redirect_stdout(io.StringIO()):
                    code = build_pages._run(args)

            self.assertEqual(code, 0)
            output = root / "_site"
            self.assertFalse((output / "images" / "highres").exists())
            self.assertFalse(
                any(
                    path.relative_to(output).as_posix().startswith("images/highres/")
                    for path in output.rglob("*")
                )
            )
            public_payload = build_pages._read_site_payload(
                output / "data" / "artworks.js"
            )
            record = public_payload["artworks"][0]
            self.assertEqual(
                record["highres"]["file"], "images/display/1001.jpg"
            )
            self.assertTrue(record["public_preview"])
            self.assertIn("fullres_url", record)


if __name__ == "__main__":
    unittest.main()
