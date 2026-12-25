#!/usr/bin/env python3
"""Build the reproducible docxology-art v1.0.0 release bundle.

The bundle contains the public metadata, documentation, data layer, viewer,
pipeline scripts, tests, and the rendered manuscript PDF and HTML.  It never
includes the high-resolution image tree, local thumbnails, the Git checkout,
the embedding cache, or duplicate renderer outputs.  A JSON manifest records
the Git commit, SHA-256 hashes, counts, DOI pair, and license.

Reproducibility rules:

* entries are added in lexicographic order;
* every ZIP timestamp is derived from ``--date``, ``SOURCE_DATE_EPOCH``, or the
  current Git commit date, not from file modification times;
* file permissions are normalized to ``0644``;
* the manifest and archive are written atomically.

Run after the manuscript has been rendered::

    python3 scripts/build_release_bundle.py
    # release/docxology-art-v1.0.0.zip
    # release/RELEASE_MANIFEST.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
DOCS_DIR = REPO_ROOT / "docs"
SCRIPTS_DIR = REPO_ROOT / "scripts"
TESTS_DIR = REPO_ROOT / "tests"

VERSION = "1.0.0"
TITLE = (
    "A Local-First Visual Archive of Pen-and-Ink Science Art: Metadata, "
    "High-Resolution Renditions, and On-Device Embedding Analysis"
)
CONCEPT_DOI = "10.5281/zenodo.25024929"
VERSION_DOI = "10.5281/zenodo.25024930"
RECORD_URL = "https://zenodo.org/records/25024930"
LICENSE = "CC-BY-NC-4.0"

OUTPUT_REL = f"release/docxology-art-v{VERSION}.zip"
MANIFEST_REL = "release/RELEASE_MANIFEST.json"
MANUSCRIPT_PDF_REL = "docs/manuscript/output/pdf/docxology-art_combined.pdf"
MANUSCRIPT_HTML_CANDIDATES = (
    "docs/manuscript/output/web/index.html",
    "docs/manuscript/output/web/docxology-art_combined.html",
    "docs/manuscript/output/html/index.html",
    "docs/manuscript/output/html/docxology-art_combined.html",
    "docs/manuscript/output/docxology-art_combined.html",
)
HTML_ASSET_SUFFIXES = {
    ".html",
    ".css",
    ".js",
    ".json",
    ".ico",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".svg",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".map",
}

ROOT_FILES = (
    "README.md",
    "CITATION.cff",
    ".zenodo.json",
    "LICENSE",
    "LICENSE-IMAGES.md",
    "pyproject.toml",
    "requirements-analysis.txt",
    "Makefile",
)
VIEWER_FILES = (
    "index.html",
    "style.css",
    "app.js",
    "map.js",
    "dashboard.js",
)
EXCLUDED_DIRS = {
    ".git",
    ".cache",
    ".venv",
    "__pycache__",
    "node_modules",
    "release",
    "_site",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".part", ".tmp"}
ZIP_DATE_FALLBACK = datetime(2026, 12, 9, tzinfo=timezone.utc)
CHUNK_SIZE = 1 << 20


class BuildError(Exception):
    """A user-facing bundle-build failure."""


def _format_bytes(value: int) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{value} B"


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise BuildError(f"missing required file: {_display_path(path)}") from None
    except OSError as exc:
        raise BuildError(f"cannot read {_display_path(path)}: {exc}") from None


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(_read_text(path))
    except json.JSONDecodeError as exc:
        raise BuildError(f"{_display_path(path)} is not valid JSON: {exc}") from None
    if not isinstance(payload, dict):
        raise BuildError(f"{_display_path(path)} must contain a JSON object")
    return payload


def _read_json_if_exists(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return _read_json(path)


def _git(*args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(REPO_ROOT), *args],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def _git_info() -> dict[str, Any]:
    commit = _git("rev-parse", "HEAD") or None
    branch = _git("rev-parse", "--abbrev-ref", "HEAD") or None
    describe = _git("describe", "--tags", "--always", "--dirty") or None
    status_lines = [
        line
        for line in _git("status", "--porcelain").splitlines()
        if not line[3:].startswith(("release/", "_site/"))
    ]
    dirty = bool(status_lines) if commit else None
    return {
        "commit": commit,
        "branch": branch,
        "describe": describe,
        "dirty": dirty,
    }


def _parse_datetime(value: str) -> datetime:
    text = value.strip()
    if not text:
        raise BuildError("empty date")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise BuildError(
            f"invalid date {value!r}: use ISO 8601, for example 2026-12-09T00:00:00Z"
        ) from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _source_datetime(value: str | None) -> datetime:
    if value:
        return _parse_datetime(value)
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if epoch:
        try:
            return datetime.fromtimestamp(int(epoch), tz=timezone.utc)
        except (ValueError, OverflowError, OSError):
            raise BuildError(
                f"invalid SOURCE_DATE_EPOCH {epoch!r}: expected Unix seconds"
            ) from None
    commit_date = _git("show", "-s", "--format=%cI", "HEAD")
    if commit_date:
        return _parse_datetime(commit_date)
    return ZIP_DATE_FALLBACK


def _iso_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )


def _zip_date_time(value: datetime) -> tuple[int, int, int, int, int, int]:
    value = value.astimezone(timezone.utc)
    if value.year < 1980:
        return (1980, 1, 1, 0, 0, 0)
    if value.year > 2107:
        return (2107, 12, 31, 23, 59, 58)
    return (
        value.year,
        value.month,
        value.day,
        value.hour,
        value.minute,
        value.second - (value.second % 2),
    )


def _validate_publication() -> None:
    zenodo = _read_json(REPO_ROOT / ".zenodo.json")
    citation = _read_text(REPO_ROOT / "CITATION.cff")

    if str(zenodo.get("version", "")).strip() != VERSION:
        raise BuildError(
            f".zenodo.json version must be {VERSION!r}, "
            f"found {zenodo.get('version')!r}"
        )
    if str(zenodo.get("license", "")).strip().lower() != LICENSE.lower():
        raise BuildError(
            f".zenodo.json license must be {LICENSE.lower()!r}, "
            f"found {zenodo.get('license')!r}"
        )
    if str(zenodo.get("title", "")).strip() != TITLE:
        raise BuildError(".zenodo.json title does not match the release title")
    description = str(zenodo.get("description", ""))
    if VERSION_DOI not in description:
        raise BuildError(".zenodo.json description must name the version DOI")

    related = zenodo.get("related_identifiers") or []
    if not any(
        isinstance(item, dict)
        and item.get("identifier") == CONCEPT_DOI
        and item.get("relation") == "isVersionOf"
        and item.get("scheme") == "doi"
        for item in related
    ):
        raise BuildError(
            ".zenodo.json must relate the deposit to the concept DOI "
            f"{CONCEPT_DOI} with relation isVersionOf"
        )

    for token in (TITLE, VERSION, LICENSE, CONCEPT_DOI, VERSION_DOI):
        if token not in citation:
            raise BuildError(f"CITATION.cff is missing expected value {token!r}")


def _iter_tree(root: Path):
    if not root.is_dir():
        raise BuildError(f"missing required directory: {_display_path(root)}")
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file():
            continue
        if path.is_symlink():
            raise BuildError(f"refusing to bundle symbolic link: {_display_path(path)}")
        relative = path.relative_to(REPO_ROOT)
        if any(part in EXCLUDED_DIRS for part in relative.parts):
            continue
        if any(part.startswith(".") for part in relative.parts):
            continue
        if path.suffix.lower() in EXCLUDED_SUFFIXES:
            continue
        yield path


def _include_manuscript_output(path: Path) -> bool:
    relative = path.relative_to(REPO_ROOT)
    parts = relative.parts
    if len(parts) < 4:
        return False
    kind = parts[3]
    suffix = path.suffix.lower()
    if kind == "pdf":
        return suffix == ".pdf"
    if kind in {"web", "html"}:
        if path.name.startswith("_"):
            return False
        return suffix in HTML_ASSET_SUFFIXES
    return False


def _collect_entries() -> dict[str, Path]:
    entries: dict[str, Path] = {}

    def add(path: Path) -> None:
        if not path.is_file():
            raise BuildError(f"missing required release file: {_display_path(path)}")
        if path.is_symlink():
            raise BuildError(f"refusing to bundle symbolic link: {_display_path(path)}")
        relative = path.relative_to(REPO_ROOT).as_posix()
        entries[relative] = path

    for relative in ROOT_FILES:
        add(REPO_ROOT / relative)
    for relative in VIEWER_FILES:
        add(REPO_ROOT / relative)
    for path in _iter_tree(DATA_DIR):
        add(path)
    for path in _iter_tree(SCRIPTS_DIR):
        if path.suffix.lower() in {".py", ".swift"}:
            add(path)
    for path in _iter_tree(TESTS_DIR):
        add(path)
    for path in _iter_tree(DOCS_DIR):
        relative = path.relative_to(REPO_ROOT)
        if "output" in relative.parts and not _include_manuscript_output(path):
            continue
        add(path)

    if not entries:
        raise BuildError("no files selected for the release bundle")
    return entries


def _write_zip_entry(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo, path: Path
) -> tuple[str, int]:
    digest = hashlib.sha256()
    written = 0
    info.file_size = path.stat().st_size
    with path.open("rb") as source:
        with archive.open(info, "w") as destination:
            while True:
                chunk = source.read(CHUNK_SIZE)
                if not chunk:
                    break
                digest.update(chunk)
                written += len(chunk)
                destination.write(chunk)
    return digest.hexdigest(), written


def _write_zip(
    entries: dict[str, Path],
    output: Path,
    zip_date_time: tuple[int, int, int, int, int, int],
) -> list[dict[str, Any]]:
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    results: list[dict[str, Any]] = []
    try:
        with zipfile.ZipFile(
            temporary,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
            allowZip64=True,
        ) as archive:
            archive.comment = f"docxology-art v{VERSION}".encode("ascii")
            for relative in sorted(entries):
                path = entries[relative]
                info = zipfile.ZipInfo(relative, date_time=zip_date_time)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                sha256, size = _write_zip_entry(archive, info, path)
                results.append(
                    {"path": relative, "bytes": size, "sha256": sha256}
                )
        os.chmod(temporary, 0o644)
        os.replace(temporary, output)
    except BaseException:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        raise
    return results


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _analysis_counts() -> dict[str, int]:
    path = DATA_DIR / "analysis.js"
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    clusters = payload.get("clusters")
    neighbors = payload.get("neighbors")
    metrics = payload.get("metrics")
    duplicates = payload.get("duplicates")
    pairs = duplicates.get("pairs") if isinstance(duplicates, dict) else None
    groups = duplicates.get("groups") if isinstance(duplicates, dict) else None
    return {
        "visual_clusters": len(clusters) if isinstance(clusters, list) else 0,
        "neighbour_lists": len(neighbors) if isinstance(neighbors, dict) else 0,
        "image_metric_records": len(metrics) if isinstance(metrics, dict) else 0,
        "duplicate_review_pairs": len(pairs) if isinstance(pairs, list) else 0,
        "duplicate_groups": len(groups) if isinstance(groups, list) else 0,
    }


def _category(relative: str) -> str:
    if relative in ROOT_FILES:
        return "repository"
    if relative in VIEWER_FILES:
        return "viewer"
    first = relative.split("/", 1)[0]
    if first == "data":
        return "data"
    if first == "scripts":
        return "scripts"
    if first == "tests":
        return "tests"
    if first == "docs":
        if relative.startswith("docs/manuscript/output/"):
            return "manuscript_artifacts"
        if relative.startswith("docs/manuscript/"):
            return "manuscript_source"
        return "documentation"
    return "other"


def _build_manifest(
    *,
    output: Path,
    manifest_path: Path,
    generated_at: datetime,
    git: dict[str, Any],
    entries: list[dict[str, Any]],
    total_bytes: int,
    manuscript_pdf: str,
    manuscript_html: str,
    reproducible: bool = True,
) -> dict[str, Any]:
    stats = _read_json_if_exists(DATA_DIR / "stats.json")
    images = _read_json_if_exists(DATA_DIR / "image-manifest.json")
    analysis = _analysis_counts()

    image_records = images.get("images") if isinstance(images.get("images"), dict) else {}
    tier_counts = Counter(
        str(item.get("tier"))
        for item in image_records.values()
        if isinstance(item, dict) and item.get("tier")
    )
    thumbnail_count = sum(
        1
        for item in image_records.values()
        if isinstance(item, dict) and item.get("thumb")
    )
    license_counts = {
        str(item.get("name")): int(item.get("count", 0))
        for item in stats.get("license_counts", [])
        if isinstance(item, dict) and item.get("name")
    }
    categories = Counter(_category(item["path"]) for item in entries)
    totals = stats.get("totals") if isinstance(stats.get("totals"), dict) else {}

    counts: dict[str, Any] = {
        "artworks": int(stats.get("count", 0)),
        "highres_images": int(images.get("count", 0)),
        "thumbnails": thumbnail_count,
        "collections": len(stats.get("collections") or []),
        "tags": int(stats.get("tag_count", 0)),
        "bundled_files": len(entries),
        "bundled_bytes": total_bytes,
        "files_by_category": dict(sorted(categories.items())),
        "manuscript_pdf_files": sum(
            1
            for item in entries
            if item["path"].startswith("docs/manuscript/output/pdf/")
            and item["path"].lower().endswith(".pdf")
        ),
        "manuscript_html_files": sum(
            1
            for item in entries
            if item["path"].startswith(("docs/manuscript/output/web/", "docs/manuscript/output/html/"))
            and item["path"].lower().endswith(".html")
        ),
    }
    counts.update(analysis)

    return {
        "schema_version": "docxology-art.release.v1",
        "title": TITLE,
        "version": VERSION,
        "generated_at": _iso_z(generated_at),
        "doi": CONCEPT_DOI,
        "doi_url": f"https://doi.org/{CONCEPT_DOI}",
        "version_doi": VERSION_DOI,
        "record_url": RECORD_URL,
        "license": LICENSE,
        "license_url": "https://creativecommons.org/licenses/by-nc/4.0/",
        "image_licenses": license_counts,
        "git_commit": git.get("commit"),
        "git_branch": git.get("branch"),
        "git_dirty": git.get("dirty"),
        "repository": {
            "url": "https://github.com/docxology/docxology-art",
            "pages": "https://docxology.github.io/docxology-art/",
            **git,
        },
        "manuscript": {
            "pdf": manuscript_pdf,
            "html": manuscript_html,
            "source": "docs/manuscript/",
        },
        "counts": counts,
        "image_payload": {
            "bundled": False,
            "highres_bytes": int(totals.get("highres_bytes", 0)),
            "thumb_bytes": int(totals.get("thumb_bytes", 0)),
            "resolution_tiers": dict(sorted(tier_counts.items())),
            "note": "High-resolution images and local thumbnails stay in the Git checkout and are not copied into the release bundle.",
        },
        "archive": {
            "path": _display_path(output),
            "manifest_path": _display_path(manifest_path),
            "format": "zip",
            "compression": "deflate",
            "file_count": len(entries),
            "uncompressed_bytes": total_bytes,
            "compressed_bytes": output.stat().st_size,
            "sha256": _sha256_file(output),
            "reproducible": reproducible,
        },
        "excluded": [
            ".git/",
            ".cache/",
            ".venv/",
            "images/highres/",
            "images/thumbs/",
            "images/display/",
            "release/",
            "_site/",
            "docs/manuscript/output/ except canonical PDF and HTML assets",
        ],
        "files": entries,
    }


def _write_manifest(path: Path, payload: dict[str, Any]) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        raise


def _resolve_path(value: str) -> Path:
    candidate = Path(value).expanduser()
    return candidate if candidate.is_absolute() else REPO_ROOT / candidate


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build the reproducible docxology-art release ZIP and manifest."
    )
    parser.add_argument(
        "--output",
        default=OUTPUT_REL,
        help=f"ZIP destination (default: {OUTPUT_REL})",
    )
    parser.add_argument(
        "--manifest",
        default=MANIFEST_REL,
        help=f"manifest destination (default: {MANIFEST_REL})",
    )
    parser.add_argument(
        "--date",
        default=None,
        help=(
            "ISO 8601 build timestamp for deterministic ZIP entries; "
            "defaults to SOURCE_DATE_EPOCH or the Git commit date"
        ),
    )
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help=(
            "build local inspection bundles from a dirty tree or without a known "
            "commit; the manifest marks the archive reproducible: false"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _validate_publication()
        git = _git_info()
        if git.get("commit") is None and not args.allow_dirty:
            raise BuildError(
                "cannot determine the Git commit for the bundle; build from a Git "
                "checkout or pass --allow-dirty for a non-reproducible local bundle"
            )
        if git.get("dirty") and not args.allow_dirty:
            raise BuildError(
                "the Git working tree is dirty; commit or revert changes so the "
                "manifest describes the bundled commit, or pass --allow-dirty for "
                "a non-reproducible local bundle"
            )
        reproducible = (
            git.get("commit") is not None
            and git.get("dirty") is False
        )
        generated_at = _source_datetime(args.date)

        manuscript_pdf = REPO_ROOT / MANUSCRIPT_PDF_REL
        if not manuscript_pdf.is_file():
            raise BuildError(
                f"manuscript PDF not found: {MANUSCRIPT_PDF_REL}; "
                "render docs/manuscript before building the release bundle"
            )
        manuscript_html = next(
            (
                REPO_ROOT / relative
                for relative in MANUSCRIPT_HTML_CANDIDATES
                if (REPO_ROOT / relative).is_file()
            ),
            None,
        )
        if manuscript_html is None:
            output_root = DOCS_DIR / "manuscript" / "output"
            fallback = (
                sorted(output_root.rglob("index.html")) +
                sorted(output_root.rglob("*combined*.html"))
            ) if output_root.is_dir() else []
            manuscript_html = next((path for path in fallback if path.is_file()), None)
        if manuscript_html is None:
            raise BuildError(
                "manuscript HTML not found under docs/manuscript/output/; "
                "render the manuscript before building the release bundle"
            )

        entries = _collect_entries()
        output = _resolve_path(args.output)
        manifest_path = _resolve_path(args.manifest)
        results = _write_zip(entries, output, _zip_date_time(generated_at))
        total_bytes = sum(item["bytes"] for item in results)
        manifest = _build_manifest(
            output=output,
            manifest_path=manifest_path,
            generated_at=generated_at,
            git=git,
            entries=results,
            total_bytes=total_bytes,
            manuscript_pdf=_display_path(manuscript_pdf),
            manuscript_html=_display_path(manuscript_html),
            reproducible=reproducible,
        )
        _write_manifest(manifest_path, manifest)
        print(
            f"wrote {_display_path(output)} "
            f"({len(results)} files, {_format_bytes(total_bytes)})"
        )
        print(f"wrote {_display_path(manifest_path)}")
        if not reproducible:
            print(
                "warning: built with --allow-dirty; the manifest marks the archive "
                "reproducible: false.",
                file=sys.stderr,
            )
        return 0
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
