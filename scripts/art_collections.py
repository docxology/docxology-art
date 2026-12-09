"""Curated art-collection (themed hub) definitions and matching.

Source of truth: ``pages/ART_COLLECTIONS.md`` in the public repository.  The
file holds one pipe-table row per generated collection page under
``art-collections/<slug>.html``.  A work joins a collection when any of its
Flickr tags (normalized: lowercased, whitespace removed) appears in the row's
Tags column, or when any Title keyword phrase occurs in the work title.
Matching is pure text, so the sync stage stays deterministic and the curated
file stays reviewable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_SEPARATOR = re.compile(r"^\s*\|[\s\-:|]+\|\s*$")


def _collapse(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_tag(tag: object) -> str:
    """Flickr tag as stored in artworks.json -> matching key (lowercase, no spaces)."""
    return re.sub(r"\s+", "", str(tag or "").lower())


@dataclass(frozen=True)
class ArtCollection:
    slug: str
    title: str
    intro: str
    tags: tuple[str, ...]
    keywords: tuple[str, ...]

    def matches(self, record: dict) -> bool:
        """True when the record's tags or title select this collection."""
        tags = {normalize_tag(tag) for tag in _record_tags(record)}
        if tags & set(self.tags):
            return True
        title = _collapse(record.get("title")).lower()
        return any(keyword.lower() in title for keyword in self.keywords)


def parse_row_cells(line: str) -> list[str]:
    """Split one pipe-table row, dropping the outer pipes."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _split_list(cell: str) -> list[str]:
    return [part.strip() for part in cell.split(",") if part.strip()]


def parse_collections(text: str, *, source: str | Path = "<collections>") -> list[ArtCollection]:
    """Parse the curated pipe table; raise on structural drift.

    Raises ``ValueError`` naming the offending source and row so curation
    mistakes fail loudly instead of silently producing empty hubs.
    """
    lines = text.splitlines()
    header_idx = None
    for index, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cells = parse_row_cells(line)
        if len(cells) >= 2 and cells[0].lower() == "slug" and cells[1].lower() == "title":
            header_idx = index
            break
    if header_idx is None:
        raise ValueError(f"{source}: no '| Slug | Title | ... |' table header found")

    separator_idx = header_idx + 1
    if separator_idx >= len(lines) or not _SEPARATOR.match(lines[separator_idx]):
        raise ValueError(f"{source}: malformed table separator after the Slug header row")

    collections: list[ArtCollection] = []
    slugs: set[str] = set()
    for line in lines[separator_idx + 1 :]:
        if not line.strip().startswith("|"):
            break
        cells = parse_row_cells(line)
        if len(cells) != 5:
            raise ValueError(
                f"{source}: expected 5 columns "
                f"(Slug, Title, Intro, Tags, Title keywords), got {len(cells)}: "
                f"{line[:80]}"
            )
        slug, title, intro, tags_cell, keywords_cell = cells
        if not slug or not title or not intro:
            raise ValueError(f"{source}: slug, title, and intro are required: {line[:80]}")
        if slug in slugs:
            raise ValueError(f"{source}: duplicate collection slug {slug!r}")
        slugs.add(slug)
        collections.append(
            ArtCollection(
                slug=slug,
                title=title,
                intro=intro,
                tags=tuple(_unique(normalize_tag(tag) for tag in _split_list(tags_cell))),
                keywords=tuple(
                    _unique(_collapse(keyword) for keyword in _split_list(keywords_cell))
                ),
            )
        )
    if not collections:
        raise ValueError(f"{source}: no collection rows parsed")
    return collections


def load_collections(path: str | Path) -> list[ArtCollection]:
    """Parse the curated collection table from a local UTF-8 markdown file."""
    target = Path(path)
    return parse_collections(target.read_text(encoding="utf-8"), source=target)


def _unique(values) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _record_tags(record: dict) -> list:
    tags = record.get("tags") or []
    if isinstance(tags, str):
        return [tags]
    if isinstance(tags, (list, tuple, set)):
        return list(tags)
    return []


def record_collections(record: dict, collections: list[ArtCollection]) -> list[ArtCollection]:
    """Collections selected by the record, preserving curated table order."""
    return [collection for collection in collections if collection.matches(record)]
