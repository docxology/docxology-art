"""Tests for scripts/serve.py path filtering and bind guards."""

from __future__ import annotations

import contextlib
import functools
import http.server
import io
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import serve  # noqa: E402


class QuietHandler(serve.ArchiveRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


class ServeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "index.html").write_text("hello", encoding="utf-8")
        for relative in (".git/config", ".cache/embeddings.input.json", ".venv/pyvenv.cfg"):
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("hidden", encoding="utf-8")
        handler = functools.partial(QuietHandler, directory=str(self.root))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    def test_dot_directories_are_not_served(self) -> None:
        for path in ("/.git/config", "/.cache/embeddings.input.json", "/.venv/pyvenv.cfg"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(self.base + path, timeout=5)
            self.assertEqual(caught.exception.code, 404)

    def test_public_files_still_served(self) -> None:
        with urllib.request.urlopen(self.base + "/index.html", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), b"hello")

    def test_non_loopback_bind_requires_opt_in(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = serve.main(["--host", "0.0.0.0", "--port", "0"])
        self.assertEqual(code, 1)
        self.assertIn("--allow-non-loopback", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()