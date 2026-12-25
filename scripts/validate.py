#!/usr/bin/env python3
"""Validate the archive catalog end to end.

Checks metadata identity, every local image and thumbnail (size, dimensions,
optional SHA-256), manifest completeness, generated statistics, and the site
data bundle.  Exits nonzero with a bounded error list so CI and local runs fail
loudly instead of shipping a broken viewer.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.common import format_bytes, read_json, sha256_file  # noqa: E402
from scripts.image_probe import detect_format, image_dimensions  # noqa: E402

SITE_ASSIGNMENT = re.compile(r"window\.DOCXOLOGY_ART\s*=\s*(\{.*\})\s*;\s*$", re.S)
ANALYSIS_ASSIGNMENT = re.compile(
    r"window\.DOCXOLOGY_ART_ANALYSIS\s*=\s*(\{.*\})\s*;\s*$", re.S
)
ERROR_LIMIT = 25
EXPECTED_CLUSTERS = 12
EXPECTED_NEIGHBORS = 12
EXPECTED_CLOSEST_PAIRS = 24
EXPECTED_OUTLIERS = 12
LICENSE_URL_PREFIX = "https://creativecommons.org/licenses/by-nc/"
KNOWN_LICENSES = {
    "CC BY-NC 2.0": "https://creativecommons.org/licenses/by-nc/2.0/",
    "CC BY-NC 4.0": "https://creativecommons.org/licenses/by-nc/4.0/",
}
LICENSE_SUMMARY_LINE = re.compile(
    r"^-\s+(\d+)\s+works?:\s+\[([^\]]+)\]\(([^)]+)\)", re.M
)


def _check_image(
    root: Path,
    entry: dict,
    label: str,
    errors: list[str],
    *,
    verify_hash: bool,
) -> int:
    rel = str(entry.get("file") or "")
    if not rel.startswith("images/"):
        errors.append(f"{label}: file must be a repository-relative images/ path, got {rel!r}")
        return 0
    path = root / rel
    if not path.is_file():
        errors.append(f"{label}: missing file {rel}")
        return 0
    size = path.stat().st_size
    if entry.get("bytes") != size:
        errors.append(f"{label}: bytes {entry.get('bytes')} != on-disk {size}")
    dimensions = image_dimensions(path)
    if dimensions is None:
        errors.append(f"{label}: unreadable image header {rel}")
        return size
    if (entry.get("width"), entry.get("height")) != dimensions:
        errors.append(
            f"{label}: dimensions {entry.get('width')}x{entry.get('height')} != on-disk "
            f"{dimensions[0]}x{dimensions[1]}"
        )
    expected_format = entry.get("format")
    actual_format = detect_format(path)
    if expected_format and actual_format != expected_format:
        errors.append(f"{label}: format {expected_format!r} != detected {actual_format!r}")
    if verify_hash:
        actual_hash = sha256_file(path)
        if entry.get("sha256") != actual_hash:
            errors.append(f"{label}: sha256 mismatch for {rel}")
    return size


def _recompute_top_tags(records: list[dict], limit: int = 60) -> list[dict]:
    counts = Counter(tag for record in records for tag in record.get("tags", []))
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    return [{"tag": tag, "count": count} for tag, count in ordered]


def validate(
    root: Path,
    *,
    verify_hash: bool = False,
    allow_incomplete: bool = False,
    skip_image_checks: bool = False,
) -> tuple[list[str], dict]:
    errors: list[str] = []
    data_dir = root / "data"

    def load(name: str) -> object:
        path = data_dir / name
        try:
            return read_json(path)
        except FileNotFoundError:
            errors.append(f"missing {path.relative_to(root)}")
        except json.JSONDecodeError as exc:
            errors.append(f"invalid JSON in {path.relative_to(root)}: {exc}")
        return None

    artworks_payload = load("artworks.json")
    collections_payload = load("collections.json")
    manifest_payload = load("image-manifest.json")
    stats_payload = load("stats.json")
    index_payload = load("artworks-index.json")

    records = []
    if isinstance(artworks_payload, dict):
        records = list(artworks_payload.get("artworks") or [])
        if artworks_payload.get("count") != len(records):
            errors.append(
                f"artworks.json: count {artworks_payload.get('count')} != records {len(records)}"
            )
    elif artworks_payload is not None:
        errors.append("artworks.json: top level must be an object")
    ids = [str(record.get("id")) for record in records]
    if len(ids) != len(set(ids)):
        errors.append("artworks.json: duplicate artwork ids")
    license_counts: Counter[tuple[str, str]] = Counter()
    for record in records:
        photo_id = str(record.get("id"))
        for field in ("title", "slug", "highres", "thumb", "collections"):
            if field not in record:
                errors.append(f"artwork {photo_id}: missing {field}")
        highres = record.get("highres") or {}
        thumb = record.get("thumb") or {}
        if not str(highres.get("url", "")).startswith("https://"):
            errors.append(f"artwork {photo_id}: highres.url is not https")
        if not str(thumb.get("url", "")).startswith("https://"):
            errors.append(f"artwork {photo_id}: thumb.url is not https")
        if highres.get("file") and not str(highres["file"]).startswith("images/highres/"):
            errors.append(f"artwork {photo_id}: highres.file has an unexpected path")
        if thumb.get("file") and not str(thumb["file"]).startswith("images/thumbs/"):
            errors.append(f"artwork {photo_id}: thumb.file has an unexpected path")

        license_id = str(record.get("license") or "").strip()
        license_name = str(record.get("license_name") or "").strip()
        license_url = str(record.get("license_url") or "").strip()
        flickr_url = str(record.get("flickr_url") or "").strip()
        if not license_id:
            errors.append(f"artwork {photo_id}: missing license")
        if not license_name:
            errors.append(f"artwork {photo_id}: missing license_name")
        if not license_url:
            errors.append(f"artwork {photo_id}: missing license_url")
        elif not license_url.startswith(LICENSE_URL_PREFIX):
            errors.append(
                f"artwork {photo_id}: license_url must be a CC BY-NC URL, got {license_url!r}"
            )
        if license_name and license_name in KNOWN_LICENSES:
            if license_url and license_url != KNOWN_LICENSES[license_name]:
                errors.append(
                    f"artwork {photo_id}: license_url {license_url!r} does not match "
                    f"{license_name!r}"
                )
        elif license_name:
            errors.append(
                f"artwork {photo_id}: unrecognized license_name {license_name!r}"
            )
        if not flickr_url:
            errors.append(f"artwork {photo_id}: missing flickr_url")
        elif not flickr_url.startswith("https://www.flickr.com/"):
            errors.append(
                f"artwork {photo_id}: flickr_url is not a Flickr URL, got {flickr_url!r}"
            )
        elif photo_id and photo_id not in flickr_url:
            errors.append(
                f"artwork {photo_id}: flickr_url does not include the artwork id"
            )
        license_counts[(license_name, license_url)] += 1

    license_summary = root / "LICENSE-IMAGES.md"
    if license_summary.is_file():
        documented: dict[tuple[str, str], int] = {}
        for count, name, url in LICENSE_SUMMARY_LINE.findall(
            license_summary.read_text(encoding="utf-8")
        ):
            documented[(name.strip(), url.strip())] = int(count)
        if documented and dict(license_counts) != documented:
            errors.append(
                "LICENSE-IMAGES.md: license summary does not match artworks.json"
            )

    images: dict = {}
    manifest_totals = {"highres_bytes": 0, "thumb_bytes": 0}
    if isinstance(manifest_payload, dict):
        images = manifest_payload.get("images") or {}
        if manifest_payload.get("count") != len(records):
            errors.append(
                f"image-manifest.json: count {manifest_payload.get('count')} != artworks {len(records)}"
            )
        failures = manifest_payload.get("failures") or []
        if failures and not allow_incomplete:
            errors.append(f"image-manifest.json: {len(failures)} failed downloads")
        if not manifest_payload.get("complete") and not allow_incomplete:
            errors.append("image-manifest.json: complete is false")
        for photo_id in ids:
            if photo_id not in images:
                errors.append(f"image-manifest.json: missing artwork {photo_id}")
        for photo_id, entry in images.items():
            if photo_id not in set(ids):
                errors.append(f"image-manifest.json: unknown artwork {photo_id}")
            thumb = entry.get("thumb") or {}
            if skip_image_checks:
                manifest_totals["highres_bytes"] += int(entry.get("bytes") or 0)
                manifest_totals["thumb_bytes"] += int(thumb.get("bytes") or 0)
            else:
                manifest_totals["highres_bytes"] += _check_image(
                    root,
                    {**entry, "file": entry.get("file")},
                    f"highres {photo_id}",
                    errors,
                    verify_hash=verify_hash,
                )
                manifest_totals["thumb_bytes"] += _check_image(
                    root,
                    thumb,
                    f"thumb {photo_id}",
                    errors,
                    verify_hash=verify_hash,
                )
        if isinstance(manifest_payload.get("totals"), dict):
            for key, value in manifest_totals.items():
                if manifest_payload["totals"].get(key) != value:
                    errors.append(
                        f"image-manifest.json: totals.{key} {manifest_payload['totals'].get(key)} "
                        f"!= on-disk {value}"
                    )

    collection_defs = []
    if isinstance(collections_payload, dict):
        collection_defs = list(collections_payload.get("collections") or [])
        if collections_payload.get("count") != len(collection_defs):
            errors.append(
                f"collections.json: count {collections_payload.get('count')} != {len(collection_defs)}"
            )
        seen_slugs = set()
        for collection in collection_defs:
            slug = str(collection.get("slug"))
            if slug in seen_slugs:
                errors.append(f"collections.json: duplicate slug {slug}")
            seen_slugs.add(slug)
            members = set(collection.get("member_ids") or [])
            if not members <= set(ids):
                errors.append(f"collections.json: {slug} references unknown artwork ids")
            if collection.get("count") != len(members):
                errors.append(f"collections.json: {slug} count does not match member_ids")
    for collection in collection_defs:
        slug = collection.get("slug")
        for record in records:
            labels = {item.get("slug") for item in record.get("collections", [])}
            if slug in labels:
                if str(record["id"]) not in set(collection.get("member_ids") or []):
                    errors.append(f"collections.json: {slug} missing member {record['id']}")

    if isinstance(stats_payload, dict):
        if stats_payload.get("count") != len(records):
            errors.append("stats.json: count does not match artworks.json")
        if stats_payload.get("image_count") != len(images):
            errors.append("stats.json: image_count does not match image-manifest.json")
        if stats_payload.get("tag_count") != len({tag for record in records for tag in record.get("tags", [])}):
            errors.append("stats.json: tag_count does not match metadata")
        if stats_payload.get("top_tags") != _recompute_top_tags(records):
            errors.append("stats.json: top_tags is stale; rebuild the site")
        if isinstance(stats_payload.get("totals"), dict) and images:
            if stats_payload["totals"].get("highres_bytes") != manifest_totals["highres_bytes"]:
                errors.append("stats.json: highres_bytes total does not match image files")
            if stats_payload["totals"].get("thumb_bytes") != manifest_totals["thumb_bytes"]:
                errors.append("stats.json: thumb_bytes total does not match image files")
        orientations = stats_payload.get("orientations") or {}
        if images and sum(orientations.values()) != len(records):
            errors.append("stats.json: orientation counts do not sum to the artwork count")
        stats_collections = {item.get("slug"): item.get("count") for item in stats_payload.get("collections", [])}
        for collection in collection_defs:
            if stats_collections.get(collection.get("slug")) != collection.get("count"):
                errors.append(f"stats.json: collection {collection.get('slug')} count is stale")

    if isinstance(index_payload, dict):
        if index_payload.get("count") != len(records):
            errors.append("artworks-index.json: count does not match artworks.json")
        index_ids = [str(item.get("id")) for item in index_payload.get("artworks", [])]
        if index_ids != ids:
            errors.append("artworks-index.json: id order or membership is stale")
        for item in index_payload.get("artworks", []):
            if not str(item.get("thumb", "")).startswith("images/thumbs/"):
                errors.append(f"artworks-index.json: {item.get('id')} thumb path is not local")

    site_path = data_dir / "artworks.js"
    if not site_path.is_file():
        errors.append("missing data/artworks.js (run scripts/build_site.py)")
    else:
        match = SITE_ASSIGNMENT.search(site_path.read_text(encoding="utf-8"))
        if not match:
            errors.append("data/artworks.js: window.DOCXOLOGY_ART assignment not found")
        else:
            try:
                site = json.loads(match.group(1))
            except json.JSONDecodeError as exc:
                errors.append(f"data/artworks.js: invalid JSON payload: {exc}")
                site = None
            if isinstance(site, dict):
                if site.get("count") != len(records):
                    errors.append("data/artworks.js: count does not match artworks.json")
                site_ids = [str(item.get("id")) for item in site.get("artworks", [])]
                if site_ids != ids:
                    errors.append("data/artworks.js: artwork ids are stale; run build_site.py")
                for item in site.get("artworks", []):
                    for key in ("highres", "thumb"):
                        rel = str((item.get(key) or {}).get("file", ""))
                        if not rel.startswith("images/"):
                            errors.append(f"data/artworks.js: {item.get('id')} {key} is not local")

    analysis_path = data_dir / "analysis.js"
    analysis_points = 0
    if not analysis_path.is_file():
        if not allow_incomplete:
            errors.append("missing data/analysis.js (run scripts/analyze_images.py)")
    else:
        match = ANALYSIS_ASSIGNMENT.search(analysis_path.read_text(encoding="utf-8"))
        if not match:
            errors.append("data/analysis.js: window.DOCXOLOGY_ART_ANALYSIS assignment not found")
        else:
            try:
                analysis = json.loads(match.group(1))
            except json.JSONDecodeError as exc:
                errors.append(f"data/analysis.js: invalid JSON payload: {exc}")
                analysis = None
            if isinstance(analysis, dict):
                points = analysis.get("points") or {}
                clusters = analysis.get("clusters") or []
                neighbors = analysis.get("neighbors") or {}
                metrics = analysis.get("metrics") or {}
                analysis_points = len(points)
                if analysis.get("count") != len(records):
                    errors.append("data/analysis.js: count does not match artworks.json")
                if set(map(str, points)) != set(ids):
                    errors.append("data/analysis.js: point ids do not match artworks.json")
                if len(clusters) != EXPECTED_CLUSTERS:
                    errors.append(
                        f"data/analysis.js: expected {EXPECTED_CLUSTERS} clusters, found {len(clusters)}"
                    )
                cluster_ids = {item.get("id") for item in clusters if isinstance(item, dict)}
                if len(cluster_ids) != len(clusters):
                    errors.append("data/analysis.js: duplicate or missing cluster ids")
                for cluster in clusters:
                    if not isinstance(cluster, dict):
                        errors.append("data/analysis.js: cluster must be an object")
                        continue
                    if not cluster.get("label"):
                        errors.append(f"data/analysis.js: cluster {cluster.get('id')} has no label")
                    if cluster.get("representative") not in set(ids):
                        errors.append(
                            f"data/analysis.js: cluster {cluster.get('id')} representative is unknown"
                        )
                    if not isinstance(cluster.get("size"), int) or cluster["size"] <= 0:
                        errors.append(f"data/analysis.js: cluster {cluster.get('id')} has bad size")
                if sum(int(item.get("size") or 0) for item in clusters) != len(records):
                    errors.append("data/analysis.js: cluster sizes do not sum to artwork count")
                for photo_id, point in points.items():
                    if not isinstance(point, dict):
                        errors.append(f"data/analysis.js: point {photo_id} must be an object")
                        continue
                    for field in ("x", "y", "z", "px", "py"):
                        value = point.get(field)
                        if not isinstance(value, (int, float)) or not math.isfinite(value):
                            errors.append(f"data/analysis.js: point {photo_id}.{field} is not finite")
                    cluster_id = point.get("cluster")
                    if cluster_id not in cluster_ids:
                        errors.append(f"data/analysis.js: point {photo_id} references unknown cluster")
                for photo_id in ids:
                    entry = neighbors.get(photo_id)
                    if not isinstance(entry, list) or not entry:
                        errors.append(f"data/analysis.js: missing neighbours for {photo_id}")
                        continue
                    if len(entry) != EXPECTED_NEIGHBORS:
                        errors.append(
                            f"data/analysis.js: {photo_id} has {len(entry)} neighbours, "
                            f"expected {EXPECTED_NEIGHBORS}"
                        )
                    neighbor_ids = [
                        str(neighbor.get("id")) for neighbor in entry if isinstance(neighbor, dict)
                    ]
                    if len(neighbor_ids) != len(set(neighbor_ids)):
                        errors.append(f"data/analysis.js: {photo_id} has duplicate neighbours")
                    if photo_id in neighbor_ids:
                        errors.append(f"data/analysis.js: {photo_id} is its own neighbour")
                    for neighbor in entry:
                        if not isinstance(neighbor, dict) or str(neighbor.get("id")) not in set(ids):
                            errors.append(f"data/analysis.js: {photo_id} has an unknown neighbour")
                        score = neighbor.get("score") if isinstance(neighbor, dict) else None
                        if not isinstance(score, (int, float)) or not -1.001 <= float(score) <= 1.001:
                            errors.append(f"data/analysis.js: {photo_id} has an invalid neighbour score")
                closest_pairs = analysis.get("closest_pairs")
                if not isinstance(closest_pairs, list) or len(closest_pairs) != EXPECTED_CLOSEST_PAIRS:
                    errors.append(
                        "data/analysis.js: closest_pairs must contain "
                        f"{EXPECTED_CLOSEST_PAIRS} pairs"
                    )
                outliers = analysis.get("outliers")
                if not isinstance(outliers, list) or len(outliers) != EXPECTED_OUTLIERS:
                    errors.append(
                        f"data/analysis.js: outliers must contain {EXPECTED_OUTLIERS} ids"
                    )
                elif not set(map(str, outliers)) <= set(ids):
                    errors.append("data/analysis.js: outliers reference unknown artwork ids")
                for photo_id in ids:
                    metric = metrics.get(photo_id)
                    if not isinstance(metric, dict):
                        errors.append(f"data/analysis.js: missing image metrics for {photo_id}")
                        continue
                    palette = metric.get("palette")
                    if not isinstance(palette, list) or not palette:
                        errors.append(f"data/analysis.js: {photo_id} has no palette")
                    else:
                        for colour in palette:
                            if not isinstance(colour, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
                                errors.append(f"data/analysis.js: {photo_id} has an invalid palette colour")
                    if not re.fullmatch(r"[0-9a-f]{16}", str(metric.get("hash", ""))):
                        errors.append(f"data/analysis.js: {photo_id} has an invalid average hash")
                duplicates = analysis.get("duplicates") or {}
                for group in duplicates.get("groups") or []:
                    if not isinstance(group, dict):
                        errors.append("data/analysis.js: duplicate group must be an object")
                        continue
                    group_ids = [str(value) for value in group.get("ids") or []]
                    if len(group_ids) < 2 or not set(group_ids) <= set(ids):
                        errors.append("data/analysis.js: duplicate group has invalid ids")
                    if group.get("size") != len(group_ids):
                        errors.append("data/analysis.js: duplicate group size does not match ids")
                aggregates = analysis.get("aggregates") or {}
                if not isinstance(aggregates.get("timeline"), list):
                    errors.append("data/analysis.js: missing timeline aggregates")

    for name in ("index.html", "style.css", "app.js", "map.js", "dashboard.js"):
        if not (root / name).is_file():
            errors.append(f"missing {name}")

    summary = {
        "root": str(root),
        "artworks": len(records),
        "collections": len(collection_defs),
        "images": len(images),
        "analysis_points": analysis_points,
        "highres_bytes": manifest_totals["highres_bytes"],
        "thumb_bytes": manifest_totals["thumb_bytes"],
        "errors": errors,
    }
    return errors, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--hash", action="store_true", help="Recompute every SHA-256 (slower)")
    parser.add_argument(
        "--allow-incomplete", action="store_true", help="Permit missing images for a partial preview"
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument(
        "--skip-image-checks",
        action="store_true",
        help=(
            "Validate metadata, manifest, and generated payloads without probing the "
            "image tree; use on sparse checkouts where images/ is not fetched"
        ),
    )
    args = parser.parse_args(argv)

    errors, summary = validate(
        args.root.resolve(),
        verify_hash=args.hash,
        allow_incomplete=args.allow_incomplete,
        skip_image_checks=args.skip_image_checks,
    )
    if args.json:
        print(json.dumps({**summary, "ok": not errors}, indent=2))
    elif errors:
        print(f"docxology-art validation FAILED ({len(errors)} errors)", file=sys.stderr)
        for message in errors[:ERROR_LIMIT]:
            print(f"  - {message}", file=sys.stderr)
        if len(errors) > ERROR_LIMIT:
            print(f"  ... {len(errors) - ERROR_LIMIT} more", file=sys.stderr)
    else:
        print("docxology-art validation OK")
        print(f"  artworks:    {summary['artworks']}")
        print(f"  collections: {summary['collections']}")
        print(f"  images:      {summary['images']}")
        print(f"  analysis:    {summary['analysis_points']} embeddings")
        print(
            "  high-res:    "
            f"{format_bytes(summary['highres_bytes'])} + thumbs {format_bytes(summary['thumb_bytes'])}"
        )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
