"""Tests for scripts/build_release_bundle.py release invariants."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import build_release_bundle as bundle  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


class ReleaseBundleTests(unittest.TestCase):
    def _init_repo(self, root: Path) -> None:
        _git(root, "init", "-q")
        _git(root, "config", "user.email", "test@example.com")
        _git(root, "config", "user.name", "Test User")
        (root / "README.md").write_text("hello\n", encoding="utf-8")
        _git(root, "add", "README.md")
        _git(root, "commit", "-q", "-m", "init")

    def test_git_info_reports_clean_dirty_and_missing_commit(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            self._init_repo(root)
            with mock.patch.object(bundle, "REPO_ROOT", root):
                info = bundle._git_info()
                self.assertIsNotNone(info["commit"])
                self.assertFalse(info["dirty"])
                (root / "untracked.txt").write_text("dirty\n", encoding="utf-8")
                self.assertTrue(bundle._git_info()["dirty"])

        with tempfile.TemporaryDirectory() as name:
            with mock.patch.object(bundle, "REPO_ROOT", Path(name)):
                info = bundle._git_info()
                self.assertIsNone(info["commit"])
                self.assertIsNone(info["dirty"])

    def test_main_refuses_dirty_tree_and_writes_no_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            self._init_repo(root)
            (root / "dirty.txt").write_text("dirty\n", encoding="utf-8")
            output = root / "out" / "bundle.zip"
            manifest = root / "out" / "manifest.json"
            with mock.patch.object(bundle, "REPO_ROOT", root), mock.patch.object(
                bundle, "_validate_publication"
            ):
                with mock.patch("sys.stderr"):
                    code = bundle.main(
                        ["--output", str(output), "--manifest", str(manifest)]
                    )
            self.assertEqual(code, 1)
            self.assertFalse(manifest.exists())
            self.assertFalse(output.exists())

    def test_manifest_records_reproducible_false_when_forced(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            output = root / "bundle.zip"
            output.write_bytes(b"zip")
            data_dir = root / "data"
            data_dir.mkdir()
            with mock.patch.object(bundle, "DATA_DIR", data_dir):
                manifest = bundle._build_manifest(
                    output=output,
                    manifest_path=root / "manifest.json",
                    generated_at=datetime(2026, 12, 9, tzinfo=timezone.utc),
                    git={"commit": "abc123", "branch": "main", "dirty": True},
                    entries=[],
                    total_bytes=0,
                    manuscript_pdf="pdf",
                    manuscript_html="html",
                    reproducible=False,
                )
            self.assertFalse(manifest["archive"]["reproducible"])
            self.assertTrue(manifest["git_dirty"])

    def test_write_zip_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            first = root / "one.txt"
            second = root / "two.txt"
            first.write_text("alpha\n", encoding="utf-8")
            second.write_text("beta\n", encoding="utf-8")
            entries = {"one.txt": first, "two.txt": second}
            date = (2026, 12, 9, 0, 0, 0)
            out_a = root / "a.zip"
            out_b = root / "b.zip"
            bundle._write_zip(entries, out_a, date)
            bundle._write_zip(entries, out_b, date)
            self.assertEqual(
                bundle._sha256_file(out_a), bundle._sha256_file(out_b)
            )


if __name__ == "__main__":
    unittest.main()
