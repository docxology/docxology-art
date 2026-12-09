#!/usr/bin/env python3
"""Resolve fresh Flickr download URLs for every archived artwork.

Flickr's per-size secrets in an old ``sizes`` export eventually go stale: the
static CDN then answers 410 (gone) or 429 (not generated).  The public photo
page still renders a current ``photo_download.gne`` link for every available
size.  This stage reads that page (one HTML request per work), picks the best
size under the archive policy, and records the download URL in
``data/flickr-downloads.json``.  ``fetch_images.py --resolved`` consumes it.

The resolver is resumable and deliberately slower than the image downloader:
HTML pages are cheap, but Flickr still expects polite traffic.  Use
``--min-interval 1`` (the default) for a full pass.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    from .common import (
        ARTWORKS_PATH,
        DATA_DIR,
        TIER_PREFERENCE,
        generated_at,
        read_json,
        write_json,
    )
except ImportError:  # python3 scripts/resolve_flickr_downloads.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.common import (  # type: ignore[no-redef]
        ARTWORKS_PATH,
        DATA_DIR,
        TIER_PREFERENCE,
        generated_at,
        read_json,
        write_json,
    )

SCHEMA_VERSION = "docxology-art.flickr-downloads.v1"
DEFAULT_OUT = DATA_DIR / "flickr-downloads.json"
DEFAULT_BASE = "https://www.flickr.com/photos/43693624@N07"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)
LABEL_TO_SLUG = {
    "X-Large 6K": "6k",
    "X-Large 5K": "5k",
    "X-Large 4K": "4k",
    "X-Large 3K": "3k",
    "Large 2048": "k",
    "Large 1600": "h",
    "Large": "l",
    "Original": "o",
}
SLUG_TO_LABEL = {slug: label for label, slug in LABEL_TO_SLUG.items()}
# A few old uploads only expose the standard small sizes.  Keep them in the
# archive rather than failing the whole work; the manifest records the actual
# tier so the viewer never claims more resolution than the file has.
SMALL_FALLBACK = (
    ("o", "Original"),
    ("z", "Medium 640"),
    ("c", "Medium 800"),
    ("w", "Small 400"),
    ("n", "Small 320"),
    ("m", "Small"),
)
DOWNLOAD_RE = re.compile(
    r"https://www\.flickr\.com/photo_download\.gne\?"
    r"size=([a-z0-9]+)(?:&amp;|&)id=(\d+)(?:&amp;|&)secret=([a-z0-9]+)"
)
SIZE_LINK_RE = re.compile(
    r'href="(?:https://www\.flickr\.com)?/photos/[^"/]+/\d+/sizes/([a-z0-9]+)/"'
)
DIMENSIONS_RE = re.compile(r"\((\d{2,5})\s*[×x]\s*(\d{2,5})\)")


class ResolveError(RuntimeError):
    """The page did not expose a usable download link."""


def fetch_html(url: str, *, timeout: float, retries: int = 3) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    last: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, "replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                raise ResolveError(f"{url}: HTTP {exc.code}") from None
            last = exc
            time.sleep(2 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            time.sleep(2 * (attempt + 1))
    raise ResolveError(f"cannot read {url}: {last}")


def parse_download(html_text: str, *, size_slug: str | None = None) -> tuple[str, str, str] | None:
    """Return ``(size_slug, photo_id, download_url)`` for the first link."""
    for match in DOWNLOAD_RE.finditer(html_text):
        slug, photo_id, secret = match.groups()
        if size_slug and slug != size_slug:
            continue
        url = (
            "https://www.flickr.com/photo_download.gne?"
            f"size={slug}&id={photo_id}&secret={secret}"
        )
        return slug, photo_id, html.unescape(url)
    return None


def parse_available_slugs(html_text: str) -> list[str]:
    seen: list[str] = []
    for slug in SIZE_LINK_RE.findall(html_text):
        if slug not in seen:
            seen.append(slug)
    return seen


def parse_dimensions(html_text: str) -> tuple[int, int] | None:
    match = DIMENSIONS_RE.search(html_text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def resolve_one(
    photo_id: str,
    *,
    base: str,
    tier: str,
    timeout: float,
) -> dict:
    """Resolve the best download URL for one photo id."""
    preference = TIER_PREFERENCE[tier]
    preferred_slug = LABEL_TO_SLUG.get(preference[0])
    errors: list[str] = []
    # Fast path: the page for the policy's preferred size.  Most works have 4K.
    if preferred_slug:
        page_url = f"{base}/{photo_id}/sizes/{preferred_slug}/"
        try:
            page = fetch_html(page_url, timeout=timeout)
        except ResolveError as exc:
            errors.append(str(exc))
            page = ""
        link = parse_download(page, size_slug=preferred_slug)
        if link:
            slug, pid, download_url = link
            dimensions = parse_dimensions(page)
            return {
                "tier": SLUG_TO_LABEL.get(slug, slug),
                "size": slug,
                "photo_id": pid,
                "page_url": page_url,
                "url": download_url,
                "width": dimensions[0] if dimensions else None,
                "height": dimensions[1] if dimensions else None,
            }

    # Fallback: ask the sizes index what exists, then fetch the best page.
    index_url = f"{base}/{photo_id}/sizes/"
    try:
        index_page = fetch_html(index_url, timeout=timeout)
    except ResolveError as exc:
        raise ResolveError("; ".join(errors + [str(exc)])) from None
    available = set(parse_available_slugs(index_page))
    for label in preference:
        slug = LABEL_TO_SLUG.get(label)
        if not slug or slug not in available:
            continue
        page_url = f"{base}/{photo_id}/sizes/{slug}/"
        try:
            page = fetch_html(page_url, timeout=timeout)
        except ResolveError as exc:
            errors.append(str(exc))
            continue
        link = parse_download(page, size_slug=slug)
        if not link:
            errors.append(f"{label}: no download link on {page_url}")
            continue
        resolved_slug, pid, download_url = link
        dimensions = parse_dimensions(page)
        return {
            "tier": SLUG_TO_LABEL.get(resolved_slug, resolved_slug),
            "size": resolved_slug,
            "photo_id": pid,
            "page_url": page_url,
            "url": download_url,
            "width": dimensions[0] if dimensions else None,
            "height": dimensions[1] if dimensions else None,
        }
    for slug, label in SMALL_FALLBACK:
        if slug not in available:
            continue
        page_url = f"{base}/{photo_id}/sizes/{slug}/"
        try:
            page = fetch_html(page_url, timeout=timeout)
        except ResolveError as exc:
            errors.append(str(exc))
            continue
        link = parse_download(page, size_slug=slug)
        if not link:
            errors.append(f"{label}: no download link on {page_url}")
            continue
        resolved_slug, pid, download_url = link
        dimensions = parse_dimensions(page)
        return {
            "tier": label,
            "size": resolved_slug,
            "photo_id": pid,
            "page_url": page_url,
            "url": download_url,
            "width": dimensions[0] if dimensions else None,
            "height": dimensions[1] if dimensions else None,
        }
    raise ResolveError(
        "; ".join(errors)
        or f"no available size for {photo_id} (saw {sorted(available)})"
    )


class Store:
    """Atomic, resumable map of resolved download records."""

    def __init__(self, path: Path):
        self.path = path
        existing = read_json(path, default=None)
        self._existing = existing if isinstance(existing, dict) else None
        self._downloads: dict[str, dict] = {}
        if self._existing:
            raw = self._existing.get("downloads")
            if isinstance(raw, dict):
                self._downloads = {
                    str(key): value for key, value in raw.items() if isinstance(value, dict)
                }
        self._failures: dict[str, str] = {}
        if self._existing:
            for item in self._existing.get("failures") or []:
                if isinstance(item, dict) and item.get("id"):
                    self._failures[str(item["id"])] = str(item.get("error") or "")

    def get(self, photo_id: str) -> dict | None:
        return self._downloads.get(photo_id)

    def success(self, photo_id: str, record: dict) -> None:
        self._downloads[photo_id] = record
        self._failures.pop(photo_id, None)
        self.write()

    def failure(self, photo_id: str, error: str) -> None:
        self._failures[photo_id] = error or "unknown error"
        self.write()

    def write(self) -> None:
        body = {
            "schema_version": SCHEMA_VERSION,
            "count": len(self._downloads),
            "downloads": {key: self._downloads[key] for key in sorted(self._downloads)},
            "failures": [
                {"id": key, "error": self._failures[key]}
                for key in sorted(self._failures)
            ],
        }
        timestamp = generated_at(self._existing, body)
        payload = {"schema_version": SCHEMA_VERSION, "generated_at": timestamp}
        payload.update({key: value for key, value in body.items() if key != "schema_version"})
        write_json(self.path, payload)
        self._existing = payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artworks", type=Path, default=ARTWORKS_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--tier", choices=sorted(TIER_PREFERENCE), default="4k")
    parser.add_argument("--min-interval", type=float, default=1.0)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--ids", default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    payload = read_json(args.artworks)
    records = payload.get("artworks") if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        raise SystemExit(f"error: {args.artworks} does not contain an artworks list")
    if args.ids:
        wanted = {part.strip() for part in args.ids.split(",") if part.strip()}
        records = [record for record in records if str(record.get("id")) in wanted]
    if args.limit is not None:
        records = records[: args.limit]

    store = Store(args.out)
    resolved = failed = skipped = 0
    for index, record in enumerate(records, 1):
        photo_id = str(record.get("id") or "")
        if not photo_id:
            continue
        if not args.force and store.get(photo_id):
            skipped += 1
            continue
        try:
            resolved_record = resolve_one(
                photo_id,
                base=args.base.rstrip("/"),
                tier=args.tier,
                timeout=args.timeout,
            )
        except ResolveError as exc:
            store.failure(photo_id, str(exc))
            failed += 1
            print(f"[{index}/{len(records)}] {photo_id} FAILED: {exc}", file=sys.stderr)
        else:
            store.success(photo_id, resolved_record)
            resolved += 1
            print(
                f"[{index}/{len(records)}] {photo_id} {resolved_record['tier']} "
                f"{resolved_record['url']}"
            )
        if args.min_interval > 0:
            time.sleep(args.min_interval)

    print(
        f"resolved {resolved}, skipped {skipped}, failed {failed}; "
        f"wrote {args.out} ({len(store._downloads)} total)"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
