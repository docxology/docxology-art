"""Sync the public artwork export into the archive's metadata files.

This stage owns exactly three files (see ``docs/SCHEMA.md``):

* ``data/artworks.json`` — the enriched master record set
* ``data/artworks-index.json`` — a compact navigation index
* ``data/collections.json`` — curated collection definitions and member ids

Images and site files belong to later stages.  The script is dependency-free
and reads either a local path or an ``http(s)`` URL for both sources.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.art_collections import (  # noqa: E402
    ArtCollection,
    parse_collections,
    record_collections,
)
from scripts.common import (  # noqa: E402
    ARTWORKS_INDEX_PATH,
    ARTWORKS_PATH,
    COLLECTIONS_PATH,
    REPO_ROOT,
    SOURCE_ARTWORKS,
    SOURCE_ARTWORKS_URL,
    SOURCE_COLLECTIONS,
    SOURCE_COLLECTIONS_URL,
    SOURCE_REPO,
    TIER_PREFERENCE,
    choose_size,
    choose_thumb,
    decade_label,
    generated_at,
    image_rel_path,
    read_json,
    record_date,
    record_year,
    slugify,
    write_json,
)

ARTWORKS_SCHEMA = "docxology-art.artworks.v1"
INDEX_SCHEMA = "docxology-art.index.v1"
COLLECTIONS_SCHEMA = "docxology-art.collections.v1"

INDEX_FIELDS = (
    "id",
    "title",
    "tags",
    "date",
    "year",
    "decade",
    "slug",
    "thumb",
    "highres",
    "collections",
)

# The sibling public checkout, when present, avoids network access entirely.
PUBLIC_CHECKOUT = REPO_ROOT.parent.parent / "Public" / "docxology"
HTTP_TIMEOUT = 30


class SyncError(ValueError):
    """A source or record violates the metadata contract."""


# ---------------------------------------------------------------------------
# Source loading


def _is_url(ref: str | Path) -> bool:
    return str(ref).startswith(("http://", "https://"))


def read_source_bytes(ref: str | Path) -> bytes:
    """Read a local path or URL into bytes."""
    if _is_url(ref):
        with urllib.request.urlopen(str(ref), timeout=HTTP_TIMEOUT) as response:
            return response.read()
    return Path(ref).expanduser().read_bytes()


def load_artworks_source(ref: str | Path) -> dict | list:
    raw = read_source_bytes(ref)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise SyncError(f"{ref}: source is not valid UTF-8") from exc
    except json.JSONDecodeError as exc:
        raise SyncError(f"{ref}: invalid JSON: {exc}") from exc
    if not isinstance(payload, (dict, list)):
        raise SyncError(f"{ref}: expected a JSON object or array")
    return payload


def load_collections_source(
    ref: str | Path,
) -> tuple[list[ArtCollection], str]:
    """Return parsed collections plus the SHA-256 of the exact source bytes."""
    raw = read_source_bytes(ref)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SyncError(f"{ref}: collection source is not valid UTF-8") from exc
    collections = parse_collections(text, source=str(ref))
    return collections, hashlib.sha256(raw).hexdigest()


def _source_generated_at(source_payload: dict | list) -> str | None:
    if isinstance(source_payload, dict):
        value = source_payload.get("generated_at")
        if isinstance(value, str) and value:
            return value
    return None


def _source_records(source_payload: dict | list) -> list:
    if isinstance(source_payload, list):
        records = source_payload
        declared = None
    elif isinstance(source_payload, dict):
        records = source_payload.get("artworks")
        declared = source_payload.get("count")
    else:  # pragma: no cover - guarded by load_artworks_source
        raise SyncError("source payload must be an object or array")
    if not isinstance(records, list):
        raise SyncError("source payload has no 'artworks' list")
    if declared is not None and declared != len(records):
        raise SyncError(
            f"source declares {declared} artworks but contains {len(records)} records"
        )
    if not records:
        raise SyncError("source payload contains no artworks")
    return records


# ---------------------------------------------------------------------------
# Enrichment


def _tag_count(raw_tags: object) -> int:
    if isinstance(raw_tags, str):
        return 1 if raw_tags.strip() else 0
    if isinstance(raw_tags, (list, tuple, set)):
        return len(raw_tags)
    return 0


def enrich_artworks(
    source_payload: dict | list,
    collections: list[ArtCollection],
    tier: str = "4k",
) -> list[dict]:
    """Copy each source record and add archive fields, newest order untouched."""
    if tier not in TIER_PREFERENCE:
        raise SyncError(
            f"unknown tier {tier!r}; choose from {', '.join(TIER_PREFERENCE)}"
        )

    seen: set[str] = set()
    enriched: list[dict] = []
    for index, raw in enumerate(_source_records(source_payload)):
        if not isinstance(raw, dict):
            raise SyncError(f"artwork #{index}: record is not an object")

        photo_id = str(raw.get("id") or "").strip()
        if not photo_id:
            raise SyncError(f"artwork #{index}: missing id")
        if photo_id in seen:
            raise SyncError(f"duplicate artwork id {photo_id!r}")
        seen.add(photo_id)

        title = raw.get("title")
        if not str(title or "").strip():
            raise SyncError(f"artwork {photo_id}: missing or empty title")

        sizes = raw.get("sizes") or {}
        if not isinstance(sizes, dict):
            raise SyncError(f"artwork {photo_id}: 'sizes' must be an object")

        highres = choose_size(sizes, tier)
        if highres is None:
            raise SyncError(
                f"artwork {photo_id}: no high-resolution image URL for tier {tier!r}"
            )
        thumb = choose_thumb(sizes)
        if thumb is None:
            raise SyncError(f"artwork {photo_id}: no thumbnail image URL")

        year = record_year(raw)
        iso_date = record_date(raw)
        selected = record_collections(raw, collections)

        record = dict(raw)
        record["id"] = photo_id
        record["slug"] = slugify(title)
        record["year"] = year
        record["decade"] = decade_label(year)
        record["month"] = iso_date[:7] if iso_date else ""
        record["tag_count"] = _tag_count(raw.get("tags"))
        record["highres"] = {
            "tier": highres[0],
            "url": highres[1],
            "file": image_rel_path(photo_id, "highres"),
        }
        record["thumb"] = {
            "tier": thumb[0],
            "url": thumb[1],
            "file": image_rel_path(photo_id, "thumb"),
        }
        record["collections"] = [
            {"slug": collection.slug, "title": collection.title}
            for collection in selected
        ]
        enriched.append(record)
    return enriched


# ---------------------------------------------------------------------------
# Payload assembly (generated_at is added later so it can be reused)


def build_master_payload(source_payload: dict | list, artworks: list[dict]) -> dict:
    return {
        "schema_version": ARTWORKS_SCHEMA,
        "source": {
            "repository": SOURCE_REPO,
            "artworks_path": SOURCE_ARTWORKS,
            "collections_path": SOURCE_COLLECTIONS,
            "count": len(artworks),
            "source_generated_at": _source_generated_at(source_payload),
        },
        "count": len(artworks),
        "artworks": artworks,
    }


def build_index_payload(artworks: list[dict]) -> dict:
    entries = [
        {
            "id": artwork["id"],
            "title": artwork["title"],
            "tags": artwork.get("tags") or [],
            "date": artwork.get("date") or "",
            "year": artwork["year"],
            "decade": artwork["decade"],
            "slug": artwork["slug"],
            "thumb": artwork["thumb"]["file"],
            "highres": artwork["highres"]["file"],
            "collections": [
                collection["slug"] for collection in artwork["collections"]
            ],
        }
        for artwork in artworks
    ]
    return {
        "schema_version": INDEX_SCHEMA,
        "count": len(entries),
        "fields": list(INDEX_FIELDS),
        "artworks": entries,
    }


def build_collections_payload(
    collections: list[ArtCollection],
    artworks: list[dict],
    source_sha256: str,
) -> dict:
    member_ids: dict[str, list[str]] = {collection.slug: [] for collection in collections}
    for artwork in artworks:
        for selected in artwork.get("collections", []):
            ids = member_ids.get(selected.get("slug"))
            if ids is not None:
                ids.append(artwork["id"])

    entries = [
        {
            "slug": collection.slug,
            "title": collection.title,
            "intro": collection.intro,
            "tags": list(collection.tags),
            "keywords": list(collection.keywords),
            "count": len(member_ids[collection.slug]),
            "member_ids": member_ids[collection.slug],
        }
        for collection in collections
    ]
    return {
        "schema_version": COLLECTIONS_SCHEMA,
        "source_sha256": source_sha256,
        "count": len(entries),
        "collections": entries,
    }


# ---------------------------------------------------------------------------
# Writing, dry-run, and staleness


def _read_existing(path: Path) -> dict | None:
    try:
        payload = read_json(path, default=None)
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _stamp(body: dict, target: Path) -> dict:
    """Insert a reusable generated_at immediately after schema_version."""
    timestamp = generated_at(_read_existing(target), body)
    stamped = {
        "schema_version": body["schema_version"],
        "generated_at": timestamp,
    }
    for key, value in body.items():
        if key != "schema_version":
            stamped[key] = value
    return stamped


def _json_text(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def _check_documents(documents: list[tuple[Path, dict]]) -> int:
    stale: list[Path] = []
    for path, payload in documents:
        expected = _json_text(payload)
        try:
            actual = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            actual = None
        if actual != expected:
            stale.append(path)
    if stale:
        names = ", ".join(str(path) for path in stale)
        print(f"stale metadata: {names}", file=sys.stderr)
        print("regenerate with: python3 scripts/sync_artworks.py", file=sys.stderr)
        return 1
    print("metadata files are up to date")
    return 0


def _print_dry_run(
    *,
    source: str | Path,
    collections_source: str | Path,
    tier: str,
    artworks: list[dict],
    collections: list[ArtCollection],
    out: Path,
    index_out: Path,
    collections_out: Path,
) -> None:
    print(f"tier: {tier}")
    print(f"artworks: {len(artworks)} (from {source})")
    print(f"collections: {len(collections)} (from {collections_source})")
    print(f"would write: {out}, {index_out}, {collections_out}")


def synchronize(
    *,
    source: str | Path,
    collections_source: str | Path,
    tier: str = "4k",
    out: str | Path = ARTWORKS_PATH,
    index_out: str | Path = ARTWORKS_INDEX_PATH,
    collections_out: str | Path = COLLECTIONS_PATH,
    check: bool = False,
    dry_run: bool = False,
) -> int:
    """Build all three payloads, then write, check, or summarize them."""
    source_payload = load_artworks_source(source)
    collections, collection_sha256 = load_collections_source(collections_source)
    artworks = enrich_artworks(source_payload, collections, tier)

    master = build_master_payload(source_payload, artworks)
    index = build_index_payload(artworks)
    collections_payload = build_collections_payload(
        collections, artworks, collection_sha256
    )

    documents = [
        (Path(out), _stamp(master, Path(out))),
        (Path(index_out), _stamp(index, Path(index_out))),
        (Path(collections_out), _stamp(collections_payload, Path(collections_out))),
    ]

    if check:
        return _check_documents(documents)
    if dry_run:
        _print_dry_run(
            source=source,
            collections_source=collections_source,
            tier=tier,
            artworks=artworks,
            collections=collections,
            out=Path(out),
            index_out=Path(index_out),
            collections_out=Path(collections_out),
        )
        return 0

    for path, payload in documents:
        write_json(path, payload)
    print(
        f"wrote {len(artworks)} artworks and {len(collections)} collections "
        f"at tier {tier}"
    )
    return 0


# ---------------------------------------------------------------------------
# CLI


def _default_source(relative_path: str, url: str) -> str:
    candidate = PUBLIC_CHECKOUT / relative_path
    return str(candidate) if candidate.exists() else url


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sync the public artwork export into the archive metadata files."
    )
    parser.add_argument(
        "--source",
        default=_default_source(SOURCE_ARTWORKS, SOURCE_ARTWORKS_URL),
        help="artworks JSON path or URL (default: sibling public checkout, else raw GitHub)",
    )
    parser.add_argument(
        "--collections-source",
        default=_default_source(SOURCE_COLLECTIONS, SOURCE_COLLECTIONS_URL),
        help="ART_COLLECTIONS.md path or URL (default: sibling public checkout, else raw GitHub)",
    )
    parser.add_argument(
        "--out", type=Path, default=ARTWORKS_PATH, help="master output path"
    )
    parser.add_argument(
        "--index-out", type=Path, default=ARTWORKS_INDEX_PATH, help="index output path"
    )
    parser.add_argument(
        "--collections-out",
        type=Path,
        default=COLLECTIONS_PATH,
        help="collections output path",
    )
    parser.add_argument(
        "--tier",
        choices=tuple(TIER_PREFERENCE),
        default="4k",
        help="high-resolution fetch tier (default: 4k)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="regenerate in memory and exit 1 when any owned file is stale",
    )
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="print a summary without writing files",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return synchronize(
            source=args.source,
            collections_source=args.collections_source,
            tier=args.tier,
            out=args.out,
            index_out=args.index_out,
            collections_out=args.collections_out,
            check=args.check,
            dry_run=args.dry_run,
        )
    except (SyncError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
