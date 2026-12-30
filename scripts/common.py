"""Shared constants and helpers for the docxology-art pipeline.

The repository is deliberately dependency-free: every script runs on the Python
standard library, and the site is plain HTML/CSS/JS.  Paths are always
repository-relative in generated JSON so the checkout can move between
machines, and on-disk writes go through temp-file + ``os.replace`` so an
interrupted run never leaves a half-written manifest.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
IMAGES_DIR = REPO_ROOT / "images"
HIGHRES_DIR = IMAGES_DIR / "highres"
THUMBS_DIR = IMAGES_DIR / "thumbs"

ARTWORKS_PATH = DATA_DIR / "artworks.json"
ARTWORKS_INDEX_PATH = DATA_DIR / "artworks-index.json"
COLLECTIONS_PATH = DATA_DIR / "collections.json"
IMAGE_MANIFEST_PATH = DATA_DIR / "image-manifest.json"
STATS_PATH = DATA_DIR / "stats.json"
SITE_DATA_PATH = DATA_DIR / "artworks.js"

# Public-repository provenance.  The sync step reads these by default and falls
# back to the raw GitHub URLs when the sibling checkout is unavailable.
SOURCE_REPO = "docxology/docxology"
SOURCE_ARTWORKS = "data/artworks.json"
SOURCE_COLLECTIONS = "pages/ART_COLLECTIONS.md"
SOURCE_ARTWORKS_URL = (
    "https://raw.githubusercontent.com/docxology/docxology/main/data/artworks.json"
)
SOURCE_COLLECTIONS_URL = (
    "https://raw.githubusercontent.com/docxology/docxology/main/pages/ART_COLLECTIONS.md"
)

# ``4k`` is the archive default: the largest Flickr-generated tier up to 4096px.
# The 5K/6K tiers are available on demand but would roughly double the archive.
TIER_PREFERENCE: dict[str, tuple[str, ...]] = {
    "4k": ("X-Large 4K", "X-Large 3K", "Large 2048", "Large 1600", "Large", "Original"),
    "2048": ("Large 2048", "Large 1600", "Large", "Original"),
    "6k": (
        "X-Large 6K",
        "X-Large 5K",
        "X-Large 4K",
        "X-Large 3K",
        "Large 2048",
        "Large 1600",
        "Large",
        "Original",
    ),
}
TIER_PREFERENCE["best"] = TIER_PREFERENCE["6k"]

THUMB_PREFERENCE = (
    "Medium 640",
    "Medium 800",
    "Medium",
    "Small 400",
    "Small 320",
    "Small",
    "Square",
)

IMAGE_EXT = ".jpg"
_SLUG_STRIP = re.compile(r"[^a-z0-9]+")
_MISSING = object()


# ---------------------------------------------------------------------------
# Time, paths, and JSON


def utc_now() -> str:
    """Second-resolution UTC timestamp used by generated files."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def generated_at(existing: dict | None, body: dict) -> str:
    """Reuse the existing timestamp when the payload body is unchanged.

    This keeps ``git status`` quiet across idempotent rebuilds while still
    stamping a real generation time whenever records, URLs, or curation change.
    """
    if existing:
        current = {key: value for key, value in existing.items() if key != "generated_at"}
        if current == body:
            value = existing.get("generated_at")
            if isinstance(value, str) and value:
                return value
    return utc_now()


def read_json(path: str | Path, default: object = _MISSING) -> object:
    """Read UTF-8 JSON, optionally returning ``default`` when the file is absent."""
    target = Path(path)
    if not target.exists():
        if default is not _MISSING:
            return default
        raise FileNotFoundError(target)
    return json.loads(target.read_text(encoding="utf-8"))


def write_text(path: str | Path, text: str) -> None:
    """Atomically write UTF-8 text, creating parent directories as needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def write_json(path: str | Path, payload: object, *, pretty: bool = True) -> None:
    """Atomically write JSON with stable separators and a trailing newline."""
    if pretty:
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    else:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    write_text(path, text)


def sha256_file(path: str | Path, chunk_size: int = 1_048_576) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def format_bytes(value: int) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{int(value)} B"


# ---------------------------------------------------------------------------
# Flickr size selection and record helpers


def choose_size(sizes: dict, tier: str = "4k") -> tuple[str, str] | None:
    """Return ``(label, url)`` for the best available image at ``tier``."""
    if tier not in TIER_PREFERENCE:
        raise ValueError(f"unknown tier {tier!r}; choose from {', '.join(TIER_PREFERENCE)}")
    for label in TIER_PREFERENCE[tier]:
        url = (sizes or {}).get(label)
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            return label, url
    return None


def choose_thumb(sizes: dict) -> tuple[str, str] | None:
    for label in THUMB_PREFERENCE:
        url = (sizes or {}).get(label)
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            return label, url
    return None


def image_rel_path(photo_id: str, kind: str) -> str:
    """Repository-relative path for a downloaded high-res image or thumbnail."""
    if kind not in {"highres", "thumb"}:
        raise ValueError(f"unknown image kind {kind!r}")
    folder = "highres" if kind == "highres" else "thumbs"
    return f"images/{folder}/{photo_id}{IMAGE_EXT}"


def plain_text(markup: object) -> str:
    """Flickr HTML description -> single-line plain text (tags stripped)."""
    text = re.sub(r"<[^>]+>", " ", str(markup or ""))
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    return re.sub(r"\s+", " ", text).strip()


def slugify(title: object, *, max_len: int = 60) -> str:
    """ASCII, lowercase, hyphen-delimited slug ('' for untitled)."""
    text = unicodedata.normalize("NFKD", str(title or ""))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    slug = _SLUG_STRIP.sub("-", text).strip("-")
    return slug[:max_len].rstrip("-") if len(slug) > max_len else slug


def record_year(record: dict) -> int | None:
    """Date-taken year, falling back to upload year."""
    for field in ("date", "date_upload"):
        value = str(record.get(field, "")).strip()
        if len(value) >= 4 and value[:4].isdigit():
            year = int(value[:4])
            if 1800 <= year <= 2200:
                return year
    return None


def record_date(record: dict) -> str:
    """ISO date (YYYY-MM-DD) from date-taken, falling back to upload date."""
    for field in ("date", "date_upload"):
        value = str(record.get(field, "")).strip()
        if len(value) >= 10 and value[:4].isdigit():
            return value[:10]
    return ""


def decade_label(year: int | None) -> str:
    return f"{year // 10 * 10}s" if year else "unknown"


def normalize_tag(tag: object) -> str:
    return re.sub(r"\s+", "", str(tag or "").lower())
