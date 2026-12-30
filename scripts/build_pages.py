#!/usr/bin/env python3
"""Build the bounded GitHub Pages artifact for the docxology art archive.

The public site needs the viewer, its thumbnails, and web-sized display
previews -- never the multi-gigabyte ``images/highres`` tree.  This stage:

* copies the viewer, thumbnails, licences, and any rendered manuscript output
  into ``_site``;
* renders ``images/display/<id>.jpg`` at a 1440 px long edge (JPEG quality 82)
  with macOS ``sips``, or Pillow when ``sips`` is unavailable;
* rewrites ``window.DOCXOLOGY_ART`` so each ``highres.file`` points at the
  display preview while preserving every original dimension and byte count,
  adding ``fullres_url`` and ``public_preview`` along the way; and
* fails when the assembled directory exceeds 1 GB.

Existing display previews newer than their high-resolution source are reused,
so incremental builds stay cheap.  ``--check-size`` reports the size of an
existing output directory without rebuilding it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from .common import REPO_ROOT, format_bytes, write_text
except ImportError:  # python3 scripts/build_pages.py
    from common import (  # type: ignore[no-redef]
        REPO_ROOT,
        format_bytes,
        write_text,
    )

SITE_SCHEMA = "docxology-art.site.v1"
SITE_DATA_PREFIX = "window.DOCXOLOGY_ART = "
DISPLAY_DIR = "images/display"
HIGHRES_DIR = "images/highres"
THUMBS_DIR = "images/thumbs"
DISPLAY_LONG_EDGE = 1440
DISPLAY_QUALITY = 82
SIZE_LIMIT_BYTES = 1_000_000_000
SIZE_LIMIT_LABEL = "1 GB"
RAW_CONTENT_BASE = "https://raw.githubusercontent.com/docxology/docxology-art/main"
IMAGE_EXT = ".jpg"
MANUSCRIPT_ROOT = "docs/manuscript/output"
MANUSCRIPT_ASSETS = (
    "manuscript/references.bib",
    "manuscript/figures/figure_registry.json",
    "manuscript/figures/embedding-map.png",
    "manuscript/figures/resolution.png",
    "manuscript/figures/timeline.png",
)
# Only the deposited v1.0.0 HTML needs this missing companion file.
ARCHIVED_INDEX_SHA256 = "0fde2e8d4c4f62ffd0feb95f2c481f1ca923277c68bed320526b04e53685c986"
ARCHIVED_BIB_SHA256 = "c4c9c9349c1abadc3c12e22c71013266c806b2855098510e1c0f7af8a7fd88de"
ARTWORK_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

VIEWER_FILES = (
    "index.html",
    "style.css",
    "app.js",
    "map.js",
    "dashboard.js",
)
DATA_FILES = (
    "data/analysis.js",
    "data/stats.json",
)
PROVENANCE_FILES = (
    "LICENSE",
    "LICENSE-IMAGES.md",
)
OPTIONAL_FILES = (
    "CITATION.cff",
    "docs/README.md",
)
PROTECTED_OUTPUT_DIRS = (
    HIGHRES_DIR,
    THUMBS_DIR,
    "data",
    "docs",
    "scripts",
    ".github",
)


class BuildError(Exception):
    """A user-facing build failure."""


# ---------------------------------------------------------------------------
# Small helpers


def _text(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _display_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root).as_posix()
    except (OSError, ValueError):
        return str(path)


def _summarize(paths: list[str], limit: int = 8) -> str:
    shown = paths[:limit]
    lines = "\n".join(f"  - {path}" for path in shown)
    if len(paths) > limit:
        lines += f"\n  ... and {len(paths) - limit} more"
    return lines


def _copy_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    os.chmod(target, 0o644)


def _missing_required(root: Path, relatives: tuple[str, ...]) -> list[str]:
    return [rel for rel in relatives if not (root / rel).is_file()]


def _copy_required(root: Path, output: Path, relatives: tuple[str, ...]) -> int:
    missing = _missing_required(root, relatives)
    if missing:
        raise BuildError("missing required file(s):\n" + _summarize(missing))
    for rel in relatives:
        _copy_file(root / rel, output / rel)
    return len(relatives)


def _copy_optional(root: Path, output: Path, relatives: tuple[str, ...]) -> int:
    copied = 0
    for rel in relatives:
        source = root / rel
        target = output / rel
        if source.is_file():
            _copy_file(source, target)
            copied += 1
        elif target.is_file():
            target.unlink()
    return copied


def _prune(directory: Path, keep: set[str]) -> int:
    if not directory.is_dir():
        return 0
    removed = 0
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(directory).as_posix()
        if relative not in keep:
            path.unlink()
            removed += 1
    return removed


def _copy_tree(source: Path, target: Path) -> int:
    if not source.is_dir():
        raise BuildError(f"missing directory: {source}")
    keep: set[str] = set()
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        keep.add(relative.as_posix())
        _copy_file(path, target / relative)
    _prune(target, keep)
    return len(keep)


def _copy_manuscript(root: Path, output: Path) -> list[str]:
    source_root = root / MANUSCRIPT_ROOT
    target_root = output / MANUSCRIPT_ROOT
    if not source_root.is_dir():
        if target_root.exists():
            shutil.rmtree(target_root)
        return []
    copied: list[str] = []
    keep: set[str] = set()
    for path in sorted(source_root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(source_root)
        keep.add(relative.as_posix())
        _copy_file(path, target_root / relative)
        copied.append((Path(MANUSCRIPT_ROOT) / relative).as_posix())
    index = source_root / "web/index.html"
    if (
        "web/references.bib" not in keep
        and index.is_file()
        and hashlib.sha256(index.read_bytes()).hexdigest() == ARCHIVED_INDEX_SHA256
    ):
        bib = source_root.parent / "references.bib"
        if not bib.is_file() or hashlib.sha256(bib.read_bytes()).hexdigest() != ARCHIVED_BIB_SHA256:
            raise BuildError("The v1.0.0 HTML requires the matching archived bibliography")
        _copy_file(bib, target_root / "web/references.bib")
        keep.add("web/references.bib")
        copied.append(f"{MANUSCRIPT_ROOT}/web/references.bib")
    _prune(target_root, keep)
    return copied


def _copy_docs(root: Path, output: Path) -> int:
    """Copy Markdown documentation and its manuscript assets beside the viewer."""
    source_root = root / "docs"
    target_root = output / "docs"
    if not source_root.is_dir():
        return 0
    copied = 0
    keep: set[str] = set()
    for relative_name in MANUSCRIPT_ASSETS:
        path = source_root / relative_name
        if path.is_file():
            _copy_file(path, target_root / relative_name)
            keep.add(relative_name)
            copied += 1
    for path in sorted(source_root.rglob("*.md")):
        relative = path.relative_to(source_root)
        keep.add(relative.as_posix())
        _copy_file(path, target_root / relative)
        copied += 1
    _prune(target_root, keep)
    return copied


# ---------------------------------------------------------------------------
# Viewer payload


def _read_site_payload(path: Path) -> dict:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise BuildError(f"cannot read viewer payload {path}: {exc}") from exc
    stripped = raw.lstrip("\ufeff \t\r\n")
    if not stripped.startswith(SITE_DATA_PREFIX):
        raise BuildError(f"{path} does not start with {SITE_DATA_PREFIX!r}")
    body = stripped[len(SITE_DATA_PREFIX) :].strip()
    if body.endswith(";"):
        body = body[:-1].rstrip()
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise BuildError(f"{path} payload is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise BuildError(f"{path} payload must be a JSON object")
    if payload.get("schema_version") != SITE_SCHEMA:
        raise BuildError(f"{path} schema_version must be {SITE_SCHEMA!r}")
    if not isinstance(payload.get("artworks"), list) or not payload["artworks"]:
        raise BuildError(f"{path} payload contains no artworks")
    return payload


def _public_preview_payload(payload: dict) -> list[str]:
    """Rewrite the payload for hosted previews and return the artwork ids."""
    records = payload["artworks"]
    artwork_ids: list[str] = []
    seen: set[str] = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise BuildError(f"viewer payload artwork #{index + 1} is not an object")
        artwork_id = _text(record.get("id"))
        if not artwork_id:
            raise BuildError(f"viewer payload artwork #{index + 1} is missing an id")
        if not ARTWORK_ID_RE.fullmatch(artwork_id):
            raise BuildError(f"viewer payload artwork id is not path-safe: {artwork_id!r}")
        if artwork_id in seen:
            raise BuildError(f"viewer payload contains duplicate artwork id {artwork_id!r}")
        seen.add(artwork_id)

        highres = record.get("highres")
        if not isinstance(highres, dict):
            highres = {}
        highres["file"] = f"{DISPLAY_DIR}/{artwork_id}{IMAGE_EXT}"
        record["highres"] = highres
        record["fullres_url"] = f"{RAW_CONTENT_BASE}/{HIGHRES_DIR}/{artwork_id}{IMAGE_EXT}"
        record["public_preview"] = True
        artwork_ids.append(artwork_id)

    payload["public_preview"] = True
    return artwork_ids


def _write_site_payload(path: Path, payload: dict) -> None:
    text = SITE_DATA_PREFIX + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n"
    write_text(path, text)
    os.chmod(path, 0o644)


# ---------------------------------------------------------------------------
# Display previews


def _display_tool() -> str:
    if shutil.which("sips"):
        return "sips"
    try:
        import PIL  # noqa: F401
    except ImportError as exc:
        raise BuildError(
            "no display renderer available: run on macOS with sips, or install Pillow"
        ) from exc
    return "pillow"


def _render_with_pillow(source: Path, target: Path) -> None:
    from PIL import Image, ImageOps

    with Image.open(source) as image:
        prepared = ImageOps.exif_transpose(image).convert("RGB")
        prepared.thumbnail(
            (DISPLAY_LONG_EDGE, DISPLAY_LONG_EDGE), Image.Resampling.LANCZOS
        )
        prepared.save(target, format="JPEG", quality=DISPLAY_QUALITY, optimize=True)


def _render_display(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{target.stem}-", suffix=".jpg", dir=target.parent
    )
    os.close(descriptor)
    temp = Path(temp_name)
    temp.unlink(missing_ok=True)
    try:
        tool = _display_tool()
        if tool == "sips":
            # sips -Z 1440 -s format jpeg -s formatOptions 82 <source> --out <target>
            command = [
                "sips",
                "-Z",
                str(DISPLAY_LONG_EDGE),
                "-s",
                "format",
                "jpeg",
                "-s",
                "formatOptions",
                str(DISPLAY_QUALITY),
                str(source),
                "--out",
                str(temp),
            ]
            try:
                result = subprocess.run(
                    command, capture_output=True, text=True, check=False
                )
            except OSError as exc:
                raise BuildError(f"cannot run sips: {exc}") from exc
            if result.returncode != 0:
                detail = (result.stderr or result.stdout).strip()
                if not detail:
                    detail = f"exit {result.returncode}"
                raise BuildError(f"sips failed for {source.name}: {detail}")
        else:
            _render_with_pillow(source, temp)

        if not temp.is_file() or temp.stat().st_size == 0:
            raise BuildError(f"renderer produced no image for {source.name}")
        if target.is_symlink():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        os.replace(temp, target)
        os.chmod(target, 0o644)
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass


def _is_fresh(source: Path, target: Path) -> bool:
    try:
        source_stat = source.stat()
        target_stat = target.stat()
    except OSError:
        return False
    return (
        target.is_file()
        and target_stat.st_size > 0
        and target_stat.st_mtime >= source_stat.st_mtime
    )


def _build_displays(
    root: Path, output: Path, artwork_ids: list[str], *, force: bool
) -> tuple[int, int]:
    source_dir = root / HIGHRES_DIR
    target_dir = output / DISPLAY_DIR
    missing = [
        f"{HIGHRES_DIR}/{artwork_id}{IMAGE_EXT}"
        for artwork_id in artwork_ids
        if not (source_dir / f"{artwork_id}{IMAGE_EXT}").is_file()
    ]
    if missing:
        raise BuildError(
            "missing high-resolution source image(s):\n" + _summarize(missing)
        )

    target_dir.mkdir(parents=True, exist_ok=True)
    generated = 0
    reused = 0
    for artwork_id in artwork_ids:
        source = source_dir / f"{artwork_id}{IMAGE_EXT}"
        target = target_dir / f"{artwork_id}{IMAGE_EXT}"
        if not force and _is_fresh(source, target):
            os.chmod(target, 0o644)
            reused += 1
            continue
        _render_display(source, target)
        generated += 1

    keep = {f"{artwork_id}{IMAGE_EXT}" for artwork_id in artwork_ids}
    _prune(target_dir, keep)
    return generated, reused


# ---------------------------------------------------------------------------
# Output sizing


def _measure(directory: Path) -> tuple[int, int]:
    if not directory.is_dir():
        raise BuildError(f"output directory not found: {directory}")
    files = 0
    total = 0
    for path in directory.rglob("*"):
        if path.is_file():
            files += 1
            total += path.stat().st_size
    return files, total


def _enforce_size(directory: Path) -> int:
    files, total = _measure(directory)
    print(f"artifact: {files} files, {format_bytes(total)}")
    if total > SIZE_LIMIT_BYTES:
        print(
            f"error: {directory} is {format_bytes(total)}, above the "
            f"{SIZE_LIMIT_LABEL} Pages limit",
            file=sys.stderr,
        )
        return 1
    print(f"ok: within the {SIZE_LIMIT_LABEL} Pages limit")
    return 0


# ---------------------------------------------------------------------------
# CLI


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Assemble a bounded _site/ directory for GitHub Pages without "
            "copying images/highres."
        ),
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="repository root (default: the checkout containing this script)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="output directory, relative to the repository root (default: <root>/_site)",
    )
    parser.add_argument(
        "--force-display",
        action="store_true",
        help="re-render every display preview even when it is newer than its source",
    )
    parser.add_argument(
        "--check-size",
        action="store_true",
        help="report the size of an existing output directory without rebuilding",
    )
    return parser


def _resolve_output(root: Path, value: object) -> Path:
    if value is None:
        output = root / "_site"
    else:
        candidate = Path(value).expanduser()  # type: ignore[arg-type]
        output = candidate if candidate.is_absolute() else root / candidate
    output = output.resolve()
    if output == root:
        raise BuildError("--output must not be the repository root")
    try:
        root.relative_to(output)
    except ValueError:
        pass
    else:
        raise BuildError("--output must not be an ancestor of the repository root")
    if output.exists() and not output.is_dir():
        raise BuildError(f"--output exists and is not a directory: {output}")
    for relative in PROTECTED_OUTPUT_DIRS:
        protected = (root / relative).resolve()
        try:
            output.relative_to(protected)
        except ValueError:
            continue
        raise BuildError(f"--output must not be inside {relative}/")
    return output


def _run(args: argparse.Namespace) -> int:
    root = (args.root or REPO_ROOT).expanduser().resolve()
    output = _resolve_output(root, args.output)

    if args.check_size:
        if not output.is_dir():
            raise BuildError(f"output directory not found: {output}")
        return _enforce_size(output)

    payload = _read_site_payload(root / "data" / "artworks.js")
    artwork_ids = _public_preview_payload(payload)

    required = VIEWER_FILES + DATA_FILES + PROVENANCE_FILES
    missing = _missing_required(root, required)
    if missing:
        raise BuildError("missing required file(s):\n" + _summarize(missing))
    if not (root / THUMBS_DIR).is_dir():
        raise BuildError(f"missing directory: {root / THUMBS_DIR}")

    output.mkdir(parents=True, exist_ok=True)

    # A previous, incorrect build may have copied the originals; never ship them.
    stale_highres = output / HIGHRES_DIR
    if stale_highres.is_symlink() or (
        stale_highres.exists() and not stale_highres.is_dir()
    ):
        stale_highres.unlink()
        print(f"removed stale {HIGHRES_DIR} from {_display_path(output, root)}")
    elif stale_highres.is_dir():
        shutil.rmtree(stale_highres)
        print(f"removed stale {HIGHRES_DIR}/ from {_display_path(output, root)}")

    display_generated, display_reused = _build_displays(
        root, output, artwork_ids, force=args.force_display
    )

    viewer_count = _copy_required(root, output, VIEWER_FILES)
    data_count = _copy_required(root, output, DATA_FILES)
    _write_site_payload(output / "data" / "artworks.js", payload)
    _copy_required(root, output, PROVENANCE_FILES)
    optional_count = _copy_optional(root, output, OPTIONAL_FILES)

    thumb_count = _copy_tree(root / THUMBS_DIR, output / THUMBS_DIR)
    docs_count = _copy_docs(root, output)
    manuscript = _copy_manuscript(root, output)

    if (output / HIGHRES_DIR).exists():
        raise BuildError(f"{HIGHRES_DIR}/ must never be copied into the Pages artifact")

    print(f"built {_display_path(output, root)}")
    print(f"  artworks: {len(artwork_ids)}")
    print(
        f"  display previews: {len(artwork_ids)} "
        f"({display_generated} generated, {display_reused} reused; "
        f"{DISPLAY_LONG_EDGE}px long edge, JPEG q{DISPLAY_QUALITY})"
    )
    print(f"  thumbnails: {thumb_count}")
    print(
        f"  viewer/data files: {viewer_count + data_count + 1} "
        f"(including transformed data/artworks.js)"
    )
    print(f"  provenance files: {len(PROVENANCE_FILES)} (+{optional_count} optional)")
    print(f"  documentation files: {docs_count}")
    print(f"  manuscript files: {len(manuscript)}")
    print(f"  high-resolution tree: excluded ({HIGHRES_DIR})")
    return _enforce_size(output)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
