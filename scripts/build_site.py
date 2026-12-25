#!/usr/bin/env python3
"""Build the local viewer payload and archive statistics.

Metadata stage of the archive pipeline.  Reads ``data/artworks.json``,
``data/collections.json``, and ``data/image-manifest.json``, cross-checks every
referenced local image, then writes ``data/artworks.js`` (the global consumed by
``index.html``) and ``data/stats.json``.

Both outputs are deterministic apart from their ``generated_at`` field, which is
reused whenever the payload body is unchanged.  ``--check`` compares freshly
built bytes with the files on disk and exits 1 when either is stale.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

try:
    from .common import (
        REPO_ROOT,
        decade_label,
        generated_at,
        image_rel_path,
        normalize_tag,
        plain_text,
        read_json,
        record_year,
        slugify,
        write_json,
        write_text,
    )
except ImportError:  # python3 scripts/build_site.py
    from common import (  # type: ignore[no-redef]
        REPO_ROOT,
        decade_label,
        generated_at,
        image_rel_path,
        normalize_tag,
        plain_text,
        read_json,
        record_year,
        slugify,
        write_json,
        write_text,
    )

SITE_SCHEMA = "docxology-art.site.v1"
STATS_SCHEMA = "docxology-art.stats.v1"
SITE_DATA_PREFIX = "window.DOCXOLOGY_ART = "
TOP_TAG_LIMIT = 60
MONTH_RE = re.compile(r"^(\d{4})-(\d{2})")
DECADE_RE = re.compile(r"^(\d{4})s$")


class BuildError(Exception):
    """A user-facing build failure."""


# ---------------------------------------------------------------------------
# Small coercion helpers


def _text(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _int(value: object) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def _year(value: object) -> int | None:
    try:
        result = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return result if 1800 <= result <= 2200 else None


def _string_list(value: object) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


# ---------------------------------------------------------------------------
# Paths


def _arg_path(root: Path, value: object, default_rel: str) -> Path:
    if value is None:
        return root / default_rel
    candidate = Path(value).expanduser()  # type: ignore[arg-type]
    return candidate if candidate.is_absolute() else root / candidate


def _site_relative(root: Path, value: object, fallback_rel: str) -> str:
    """Repository-relative path recorded in the viewer payload."""
    raw = _text(value)
    candidate = Path(raw) if raw else Path(fallback_rel)
    if candidate.is_absolute():
        try:
            return candidate.resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            return Path(fallback_rel).as_posix()
    return candidate.as_posix()


def _local_image_path(directory: Path, value: object, fallback_rel: str) -> Path:
    """Where a manifest-referenced file lives on this checkout."""
    raw = _text(value)
    candidate = Path(raw) if raw else Path(fallback_rel)
    if candidate.is_absolute():
        return candidate
    return directory / candidate.name


def _display_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root).as_posix()
    except (OSError, ValueError):
        return str(path)


# ---------------------------------------------------------------------------
# Input loading


def _load_json(path: Path, label: str) -> object:
    if not path.exists():
        raise BuildError(f"{label} not found: {path}")
    try:
        return read_json(path)
    except json.JSONDecodeError as exc:
        raise BuildError(f"{label} is not valid JSON: {path}: {exc}") from exc
    except (OSError, UnicodeError) as exc:
        raise BuildError(f"cannot read {label}: {path}: {exc}") from exc


def _load_artworks(path: Path) -> list[dict]:
    document = _load_json(path, "artworks file")
    if isinstance(document, dict):
        records = document.get("artworks")
    else:
        records = document
    if not isinstance(records, list):
        raise BuildError(f'artworks file {path} must contain an "artworks" array')
    return records


def _build_collections(document: object, path: Path) -> list[dict]:
    if isinstance(document, dict):
        raw_collections = document.get("collections")
    else:
        raw_collections = document
    if not isinstance(raw_collections, list):
        raise BuildError(f'collections file {path} must contain a "collections" array')

    collections: list[dict] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_collections):
        if not isinstance(item, dict):
            raise BuildError(f"collections file {path}: entry #{index + 1} is not an object")
        slug = _text(item.get("slug"))
        if not slug:
            raise BuildError(f'collections file {path}: entry #{index + 1} is missing "slug"')
        if slug in seen:
            raise BuildError(f"collections file {path}: duplicate collection slug {slug!r}")
        seen.add(slug)

        tags = {normalize_tag(tag) for tag in _string_list(item.get("tags"))}
        tags.discard("")
        keywords = []
        for keyword in _string_list(item.get("keywords")):
            normalized = re.sub(r"\s+", " ", keyword.lower()).strip()
            if normalized:
                keywords.append(normalized)
        member_ids = {value for value in _string_list(item.get("member_ids")) if value}

        collections.append(
            {
                "slug": slug,
                "title": _text(item.get("title")) or slug,
                "intro": plain_text(item.get("intro")),
                "tags": tags,
                "keywords": keywords,
                "member_ids": member_ids,
            }
        )
    return collections


def _load_manifest_images(path: Path) -> dict:
    document = _load_json(path, "image manifest")
    if not isinstance(document, dict):
        raise BuildError(f"image manifest {path} must be a JSON object")
    images = document.get("images")
    if not isinstance(images, dict):
        raise BuildError(f'image manifest {path} must contain an "images" object')
    return images


# ---------------------------------------------------------------------------
# Record assembly


def _collect_record_collections(
    raw: dict, artwork_id: str, collections: list[dict]
) -> list[dict]:
    declared: set[str] = set()
    raw_collections = raw.get("collections")
    if isinstance(raw_collections, list):
        for entry in raw_collections:
            slug = _text(entry.get("slug")) if isinstance(entry, dict) else _text(entry)
            if slug:
                declared.add(slug)
    elif isinstance(raw_collections, str) and raw_collections.strip():
        declared.add(raw_collections.strip())

    tags = {normalize_tag(tag) for tag in _string_list(raw.get("tags"))}
    tags.discard("")
    title = re.sub(r"\s+", " ", _text(raw.get("title")).lower())

    matches: list[dict] = []
    for collection in collections:
        slug = collection["slug"]
        if (
            slug in declared
            or artwork_id in collection["member_ids"]
            or bool(tags & collection["tags"])
            or any(keyword in title for keyword in collection["keywords"])
        ):
            matches.append({"slug": slug, "title": collection["title"]})
    return matches


def _build_record(
    raw: dict,
    artwork_id: str,
    manifest_entry: object,
    collections: list[dict],
    highres_dir: Path,
    thumbs_dir: Path,
    root: Path,
    *,
    check_images: bool = True,
) -> tuple[dict, dict[str, bool], list[str]]:
    entry = manifest_entry if isinstance(manifest_entry, dict) else None
    art_highres = raw.get("highres") if isinstance(raw.get("highres"), dict) else {}
    raw_thumb = raw.get("thumb")
    art_thumb = raw_thumb if isinstance(raw_thumb, dict) else {}
    thumb_entry = entry.get("thumb") if entry and isinstance(entry.get("thumb"), dict) else {}

    fallback_high = image_rel_path(artwork_id, "highres")
    fallback_thumb = image_rel_path(artwork_id, "thumb")

    high_file_value = (entry or {}).get("file") or art_highres.get("file") or fallback_high
    thumb_file_value = thumb_entry.get("file") or art_thumb.get("file") or fallback_thumb

    high_file = _site_relative(root, high_file_value, fallback_high)
    thumb_file = _site_relative(root, thumb_file_value, fallback_thumb)

    problems: list[str] = []
    if entry is None:
        problems.append(f"artwork {artwork_id}: no entry in the image manifest")

    high_path = _local_image_path(highres_dir, high_file_value, fallback_high)
    high_ok = high_path.is_file()
    if not high_ok and check_images:
        problems.append(
            f"artwork {artwork_id}: missing high-res file {_display_path(high_path, root)}"
        )
    high_ok = high_ok or (entry is not None and not check_images)

    thumb_path = _local_image_path(thumbs_dir, thumb_file_value, fallback_thumb)
    thumb_ok = thumb_path.is_file()
    if not thumb_ok and check_images:
        problems.append(
            f"artwork {artwork_id}: missing thumbnail file {_display_path(thumb_path, root)}"
        )
    thumb_ok = thumb_ok or (entry is not None and not check_images)

    year = _year(raw.get("year")) or record_year(raw)
    decade = _text(raw.get("decade")) or decade_label(year)

    month = _text(raw.get("month"))
    if not MONTH_RE.match(month):
        date_source = _text(raw.get("date")) or _text(raw.get("date_upload"))
        month_match = MONTH_RE.match(date_source)
        month = month_match.group(0) if month_match else ""

    title = _text(raw.get("title")) or "Untitled"
    tags = _string_list(raw.get("tags"))

    highres = {
        "file": high_file,
        "width": _int((entry or {}).get("width")) or _int(art_highres.get("width")),
        "height": _int((entry or {}).get("height")) or _int(art_highres.get("height")),
        "bytes": _int((entry or {}).get("bytes")) or _int(art_highres.get("bytes")),
        "tier": _text((entry or {}).get("tier")) or _text(art_highres.get("tier")),
    }
    thumb = {
        "file": thumb_file,
        "width": _int(thumb_entry.get("width")) or _int(art_thumb.get("width")),
        "height": _int(thumb_entry.get("height")) or _int(art_thumb.get("height")),
        "bytes": _int(thumb_entry.get("bytes")) or _int(art_thumb.get("bytes")),
    }

    record = {
        "id": artwork_id,
        "title": title,
        "desc": plain_text(raw.get("desc")),
        "tags": tags,
        "date": _text(raw.get("date")) or _text(raw.get("date_upload")),
        "year": year,
        "decade": decade,
        "month": month,
        "views": _text(raw.get("views")),
        "flickr_url": _text(raw.get("flickr_url")),
        "license_name": _text(raw.get("license_name")),
        "license_url": _text(raw.get("license_url")),
        "slug": _text(raw.get("slug")) or slugify(title),
        "collections": _collect_record_collections(raw, artwork_id, collections),
        "highres": highres,
        "thumb": thumb,
    }
    return (
        record,
        {"highres": high_ok, "thumb": thumb_ok, "manifest": entry is not None},
        problems,
    )


# ---------------------------------------------------------------------------
# Statistics


def _decade_sort_key(label: str) -> tuple[int, int, str]:
    match = DECADE_RE.match(label)
    if match:
        return (0, int(match.group(1)), "")
    return (1, 0, label.lower())


def _build_stats(
    records: list[dict],
    present: list[dict[str, bool]],
    collections: list[dict],
) -> dict:
    years = [record["year"] for record in records if isinstance(record["year"], int)]

    decade_counts = Counter(record["decade"] or "unknown" for record in records)
    decades = [
        {"label": label, "count": count}
        for label, count in sorted(
            decade_counts.items(), key=lambda item: _decade_sort_key(item[0])
        )
    ]

    collection_counts: Counter[str] = Counter()
    for record in records:
        for collection in record["collections"]:
            collection_counts[collection["slug"]] += 1
    stats_collections = [
        {
            "slug": collection["slug"],
            "title": collection["title"],
            "count": collection_counts.get(collection["slug"], 0),
        }
        for collection in collections
    ]

    tag_counts: Counter[str] = Counter()
    for record in records:
        tag_counts.update(record["tags"])
    top_tags = [
        {"tag": tag, "count": count}
        for tag, count in sorted(tag_counts.items(), key=lambda item: (-item[1], item[0]))[
            :TOP_TAG_LIMIT
        ]
    ]

    orientations = {"landscape": 0, "portrait": 0, "square": 0}
    for record in records:
        width = _int(record["highres"]["width"])
        height = _int(record["highres"]["height"])
        if width <= 0 or height <= 0:
            continue
        if width > height:
            orientations["landscape"] += 1
        elif height > width:
            orientations["portrait"] += 1
        else:
            orientations["square"] += 1

    license_counts = Counter(record["license_name"] or "Unknown" for record in records)
    licenses = [
        {"name": name, "count": count}
        for name, count in sorted(
            license_counts.items(), key=lambda item: (-item[1], item[0].lower(), item[0])
        )
    ]

    highres_bytes = sum(
        _int(record["highres"]["bytes"])
        for record, availability in zip(records, present)
        if availability["highres"]
    )
    thumb_bytes = sum(
        _int(record["thumb"]["bytes"])
        for record, availability in zip(records, present)
        if availability["thumb"]
    )

    return {
        "schema_version": STATS_SCHEMA,
        "count": len(records),
        "image_count": sum(1 for availability in present if availability["manifest"]),
        "years": {
            "min": min(years) if years else None,
            "max": max(years) if years else None,
        },
        "decades": decades,
        "collections": stats_collections,
        "top_tags": top_tags,
        "orientations": orientations,
        "tag_count": len(tag_counts),
        "license_counts": licenses,
        "totals": {
            "highres_bytes": highres_bytes,
            "thumb_bytes": thumb_bytes,
            "all_bytes": highres_bytes + thumb_bytes,
        },
    }


def _site_collections(records: list[dict], collections: list[dict]) -> list[dict]:
    counts: Counter[str] = Counter()
    for record in records:
        for collection in record["collections"]:
            counts[collection["slug"]] += 1
    return [
        {
            "slug": collection["slug"],
            "title": collection["title"],
            "intro": collection["intro"],
            "count": counts.get(collection["slug"], 0),
        }
        for collection in collections
    ]


# ---------------------------------------------------------------------------
# Serialization and checks


def _stats_text(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def _site_text(payload: dict) -> str:
    return SITE_DATA_PREFIX + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n"


def _existing_json(path: Path) -> dict | None:
    try:
        value = read_json(path)
    except (OSError, ValueError, UnicodeError):
        return None
    return value if isinstance(value, dict) else None


def _existing_site(path: Path) -> dict | None:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(raw[start : end + 1])
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _read_output(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def _check_outputs(
    root: Path,
    stats_path: Path,
    stats_text: str,
    site_path: Path,
    site_text: str,
) -> int:
    stale: list[Path] = []
    if _read_output(stats_path) != stats_text.encode("utf-8"):
        stale.append(stats_path)
    if _read_output(site_path) != site_text.encode("utf-8"):
        stale.append(site_path)
    if stale:
        for path in stale:
            print(f"stale: {_display_path(path, root)}", file=sys.stderr)
        print(
            "error: generated outputs are stale; run scripts/build_site.py without --check",
            file=sys.stderr,
        )
        return 1
    print("ok: data/artworks.js and data/stats.json are up to date")
    return 0


# ---------------------------------------------------------------------------
# CLI


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build data/artworks.js and data/stats.json for the local art viewer.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="repository root (default: the checkout containing this script)",
    )
    parser.add_argument(
        "--artworks",
        type=Path,
        default=None,
        help="artworks JSON (default: <root>/data/artworks.json)",
    )
    parser.add_argument(
        "--collections",
        type=Path,
        default=None,
        help="collections JSON (default: <root>/data/collections.json)",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="image manifest JSON (default: <root>/data/image-manifest.json)",
    )
    parser.add_argument(
        "--highres-dir",
        type=Path,
        default=None,
        help="high-resolution image directory (default: <root>/images/highres)",
    )
    parser.add_argument(
        "--thumbs-dir",
        type=Path,
        default=None,
        help="thumbnail directory (default: <root>/images/thumbs)",
    )
    parser.add_argument(
        "--out-js",
        type=Path,
        default=None,
        help="viewer payload output (default: <root>/data/artworks.js)",
    )
    parser.add_argument(
        "--out-stats",
        type=Path,
        default=None,
        help="statistics output (default: <root>/data/stats.json)",
    )
    parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="warn instead of failing when a manifest entry or image file is missing",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare generated bytes with the files on disk; exit 1 when stale",
    )
    parser.add_argument(
        "--skip-image-checks",
        action="store_true",
        help=(
            "trust image-manifest.json image presence without probing images/; "
            "use on sparse checkouts and with --check"
        ),
    )
    return parser


def _run(args: argparse.Namespace) -> int:
    root = (args.root or REPO_ROOT).expanduser().resolve()
    artworks_path = _arg_path(root, args.artworks, "data/artworks.json")
    collections_path = _arg_path(root, args.collections, "data/collections.json")
    manifest_path = _arg_path(root, args.manifest, "data/image-manifest.json")
    highres_dir = _arg_path(root, args.highres_dir, "images/highres")
    thumbs_dir = _arg_path(root, args.thumbs_dir, "images/thumbs")
    site_path = _arg_path(root, args.out_js, "data/artworks.js")
    stats_path = _arg_path(root, args.out_stats, "data/stats.json")

    raw_artworks = _load_artworks(artworks_path)
    collections = _build_collections(
        _load_json(collections_path, "collections file"), collections_path
    )
    manifest_images = _load_manifest_images(manifest_path)

    records: list[dict] = []
    availability: list[dict[str, bool]] = []
    problems: list[str] = []
    fatal: list[str] = []

    for index, raw in enumerate(raw_artworks):
        if not isinstance(raw, dict):
            fatal.append(f"artwork #{index + 1}: expected a JSON object")
            continue
        artwork_id = _text(raw.get("id"))
        if not artwork_id:
            fatal.append(f"artwork #{index + 1}: missing id")
            continue
        record, present, record_problems = _build_record(
            raw,
            artwork_id,
            manifest_images.get(artwork_id),
            collections,
            highres_dir,
            thumbs_dir,
            root,
            check_images=not args.skip_image_checks,
        )
        records.append(record)
        availability.append(present)
        problems.extend(record_problems)

    if fatal:
        raise BuildError("invalid artwork records:\n" + "\n".join(f"  - {item}" for item in fatal))
    if problems and not args.allow_missing:
        raise BuildError(
            "missing image data:\n"
            + "\n".join(f"  - {item}" for item in problems)
            + "\n(re-run with --allow-missing only for a partial preview)"
        )
    if problems:
        for problem in problems:
            print(f"warning: {problem}", file=sys.stderr)
        print(
            f"warning: {len(problems)} missing image reference(s); "
            "continuing because --allow-missing was set",
            file=sys.stderr,
        )

    stats_core = _build_stats(records, availability, collections)
    existing_stats = _existing_json(stats_path)
    stats_payload = {
        "schema_version": STATS_SCHEMA,
        "generated_at": generated_at(existing_stats, stats_core),
        **{key: value for key, value in stats_core.items() if key != "schema_version"},
    }

    site_collections = _site_collections(records, collections)
    site_core = {
        "schema_version": SITE_SCHEMA,
        "count": len(records),
        "stats": stats_payload,
        "collections": site_collections,
        "artworks": records,
    }
    existing_site = _existing_site(site_path)
    site_payload = {
        "schema_version": SITE_SCHEMA,
        "generated_at": generated_at(existing_site, site_core),
        **{key: value for key, value in site_core.items() if key != "schema_version"},
    }

    stats_text = _stats_text(stats_payload)
    site_text = _site_text(site_payload)

    if args.check:
        return _check_outputs(root, stats_path, stats_text, site_path, site_text)

    write_json(stats_path, stats_payload)
    write_text(site_path, site_text)
    print(f"built {len(records)} artworks")
    print(f"wrote {_display_path(site_path, root)}")
    print(f"wrote {_display_path(stats_path, root)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
