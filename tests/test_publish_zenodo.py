"""Tests for scripts/publish_zenodo.py upload and redaction invariants."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import publish_zenodo  # noqa: E402


class PublishZenodoTests(unittest.TestCase):
    def _file(self, root: Path, name: str = "release.zip") -> Path:
        path = root / name
        path.write_bytes(b"payload")
        return path

    def test_upload_file_rejects_non_zenodo_host(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            path = self._file(Path(name))
            with self.assertRaises(publish_zenodo.PublishError) as caught:
                publish_zenodo._upload_file(
                    "https://evil.example/bucket", path, "token", 1.0
                )
            self.assertIn("outside Zenodo", str(caught.exception))

    def test_upload_file_rejects_non_https_url(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            path = self._file(Path(name))
            with self.assertRaises(publish_zenodo.PublishError) as caught:
                publish_zenodo._upload_file(
                    "http://zenodo.org/bucket", path, "token", 1.0
                )
            self.assertIn("not an HTTPS URL", str(caught.exception))

    def test_upload_file_rejects_empty_and_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            empty = root / "empty.zip"
            empty.write_bytes(b"")
            with self.assertRaises(publish_zenodo.PublishError):
                publish_zenodo._upload_file(
                    "https://zenodo.org/bucket", empty, "token", 1.0
                )
            with self.assertRaises(publish_zenodo.PublishError):
                publish_zenodo._upload_file(
                    "https://zenodo.org/bucket", root / "missing.zip", "token", 1.0
                )

    def test_response_detail_redacts_token(self) -> None:
        token = "super-secret-token"
        body = f'{{"message": "bad request for {token}", "errors": []}}'.encode()
        detail = publish_zenodo._response_detail(body, token)
        self.assertNotIn(token, detail)
        self.assertIn("[REDACTED]", detail)

    def test_main_rejects_duplicate_upload_names(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            first = self._file(root, "release.zip")
            other_dir = root / "copy"
            other_dir.mkdir()
            second = self._file(other_dir, "release.zip")
            with mock.patch.object(publish_zenodo, "_token", return_value="token"), \
                mock.patch.object(publish_zenodo, "_resolve_deposit_id", return_value="1"), \
                mock.patch.object(
                    publish_zenodo,
                    "_load_metadata",
                    return_value={"title": "t"},
                ), \
                mock.patch.object(
                    publish_zenodo,
                    "_update_metadata",
                    return_value={"links": {"bucket": "https://zenodo.org/bucket"}},
                ), \
                mock.patch.object(publish_zenodo, "_upload_file") as upload:
                with contextlib.redirect_stderr(io.StringIO()) as stderr:
                    code = publish_zenodo.main(
                        ["--upload", str(first), "--upload", str(second)]
                    )
            self.assertEqual(code, 1)
            self.assertIn("duplicate upload filename", stderr.getvalue())
            upload.assert_not_called()


if __name__ == "__main__":
    unittest.main()
