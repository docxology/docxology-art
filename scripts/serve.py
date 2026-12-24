#!/usr/bin/env python3
"""Serve the public art archive over local HTTP.

The viewer also works from ``file://``; this server exists for browsers that
restrict local files and for anyone who prefers a normal origin.  It is a
stdlib ``ThreadingHTTPServer`` rooted at the repository, with no caching for
the generated site assets so rebuilds show up on refresh.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import ipaddress
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import unquote, urlsplit

try:
    from .common import REPO_ROOT
except ImportError:  # python3 scripts/serve.py
    from common import REPO_ROOT  # type: ignore[no-redef]

NO_CACHE_SUFFIXES = (".html", ".htm", ".js", ".css")


class ArchiveRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Static handler with no-cache headers for the viewer itself."""

    def _is_public_path(self) -> bool:
        path = unquote(urlsplit(self.path).path)
        return not any(segment.startswith(".") for segment in path.split("/"))

    def send_head(self):
        if not self._is_public_path():
            self.send_error(http.HTTPStatus.NOT_FOUND)
            return None
        return super().send_head()

    def end_headers(self) -> None:
        path = urlsplit(self.path).path.lower()
        if path.endswith(NO_CACHE_SUFFIXES) or path.endswith("/") or path == "":
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        super().end_headers()


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _port(value: str) -> int:
    port = int(value)
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 0 and 65535")
    return port


def _display_url(host: str, port: int) -> str:
    display = host
    if display in ("", "0.0.0.0", "::"):
        display = "127.0.0.1"
    if ":" in display and not display.startswith("["):
        display = f"[{display}]"
    return f"http://{display}:{port}/"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the docxology art archive locally.")
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="repository root to serve (default: the checkout containing this script)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=_port, default=8000, help="port (default: 8000)")
    parser.add_argument(
        "--allow-non-loopback",
        action="store_true",
        help="permit binding to a non-loopback address (exposes the archive to the network)",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="open the local viewer in the default browser",
    )
    args = parser.parse_args(argv)

    root = (args.root or REPO_ROOT).expanduser().resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 1
    if not _is_loopback(args.host) and not args.allow_non_loopback:
        print(
            f"error: refusing to bind non-loopback address {args.host!r}; "
            "pass --allow-non-loopback to expose the archive on the network",
            file=sys.stderr,
        )
        return 1

    handler = functools.partial(ArchiveRequestHandler, directory=str(root))
    try:
        server = http.server.ThreadingHTTPServer((args.host, args.port), handler)
    except (OSError, OverflowError) as exc:
        print(f"error: cannot listen on {args.host}:{args.port}: {exc}", file=sys.stderr)
        return 1

    server.daemon_threads = True
    url = _display_url(args.host, server.server_port)
    print(f"Serving {root}")
    print(f"Local viewer: {url}")
    print("Press Ctrl+C to stop.")

    if args.open:
        timer = threading.Timer(0.35, webbrowser.open, args=(url,))
        timer.daemon = True
        timer.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
