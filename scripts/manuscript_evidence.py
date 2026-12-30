#!/usr/bin/env python3
"""Compute the descriptor's measurements from the local export and retained analysis."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path

if __package__:
    from .common import read_json, sha256_file, write_json
else:
    from common import read_json, sha256_file, write_json

ROOT = Path(__file__).resolve().parents[1]


def image_counts(images: list[dict]) -> dict:
    """Count probed long edges independently of the nominal Flickr tiers."""
    if not images:
        raise ValueError("No images to measure")
    lengths = [max(row["width"], row["height"]) for row in images]
    thumbnails = [row["thumb"] for row in images]
    high_bytes = sum(row["bytes"] for row in images)
    thumb_bytes = sum(row["bytes"] for row in thumbnails)

    def share(n: int) -> dict:
        return {"works": n, "percent": round(100 * n / len(images), 1)}

    return {
        "works": len(images),
        "nominal_tiers": {
            label: share(n) for label, n in Counter(row["tier"] for row in images).items()
        },
        "measured_long_edge_min_px": {
            str(px): share(sum(length >= px for length in lengths)) for px in (1024, 2048)
        },
        "highres_bytes": high_bytes,
        "thumb_bytes": thumb_bytes,
        "highres_decimal_gb": round(high_bytes / 1_000_000_000, 2),
        "thumbnail_decimal_mb": round(thumb_bytes / 1_000_000),
        "thumbnail_long_edges": Counter(max(x["width"], x["height"]) for x in thumbnails),
        "thumbnail_sources": Counter(row["tier"] for row in thumbnails),
    }


def year_counts(records: list[dict]) -> dict:
    """Verify the plotted year and count date-taken and upload years separately."""
    taken = [date.fromisoformat(row["date"][:10]).year for row in records]
    uploaded = [date.fromisoformat(row["date_upload"][:10]) for row in records]
    if not taken or taken != [int(row["year"]) for row in records]:
        raise ValueError("The timeline requires a date-taken year for every record")
    years = [value.year for value in uploaded]
    latest = max(uploaded)

    def series(values: list[int]) -> dict:
        counts = Counter(values)
        return {
            "annual": counts,
            "cumulative": {y: sum(counts[k] for k in counts if k <= y) for y in sorted(counts)},
        }

    return {
        "date_taken": series(taken),
        "date_upload": series(years),
        "different_years": sum(a != b for a, b in zip(taken, years, strict=True)),
        "latest_upload": {"year": latest.year, "month": latest.month, "day": latest.day},
    }


def _settings(script: Path) -> dict:
    # Quote only source parameters discussed in the manuscript. A parameter
    # edit must prompt review of the corresponding method description.
    source = script.read_text(encoding="utf-8")
    expected = {
        "clip": ("np.clip(scaled, -1.15, 1.15)", [-1.15, 1.15]),
        "image_square_side": ("image.resize((128, 128)", 128),
        "ink": ("gray < 0.32", 0.32),
        "lift": ("lift <= 1.40", 1.40),
        "retained_pca_cap": ("min(128, scores", 128),
        "initializations": ("n_init=20", 20),
        "cluster_features_cap": ("min(64, pca_features", 64),
        "iterations_cap": ("max_iter=1000", 1000),
        "tsne_scores_cap": ("min(50, pca_features", 50),
    }
    for name, (fragment, _) in expected.items():
        if fragment not in source:
            raise ValueError(f"Review {name} in {script.name}")
    return {key: value for key, (_, value) in expected.items()}


def measurements(root: Path) -> dict:
    """Read local inputs without executing the JavaScript bundle or fitting a model."""
    data = root / "data"
    manifest = read_json(data / "image-manifest.json")
    records = read_json(data / "artworks.json")["artworks"]
    stats = read_json(data / "stats.json")
    collections = read_json(data / "collections.json")["collections"]
    prefix = "window.DOCXOLOGY_ART_ANALYSIS = "
    bundle = (data / "analysis.js").read_text(encoding="utf-8").strip()
    analysis = json.loads(bundle.removeprefix(prefix).removesuffix(";"))
    ids = {row["id"] for row in records}
    if not manifest["complete"] or len(records) != len(ids) or manifest["failures"]:
        raise ValueError("Incomplete image manifest or duplicate artwork IDs")
    if ids != set(manifest["images"]) or ids != set(analysis["points"]) or len(ids) != stats["count"]:
        raise ValueError("Artwork, analysis and manifest inventories disagree")
    script = root / "scripts/analyze_images.py"
    return {
        "archive": image_counts(list(manifest["images"].values())),
        "chronology": year_counts(records),
        "orientations": stats["orientations"],
        "licenses": {item["name"]: item["count"] for item in stats["license_counts"]},
        "distinct_tags": stats["tag_count"],
        "collections": {item["slug"]: len(item["member_ids"]) for item in collections},
        "memberships": sum(len(item["member_ids"]) for item in collections),
        "analysis": {
            "model": analysis["model"],
            "projection": analysis["projection"],
            "cluster_sizes": [item["size"] for item in analysis["clusters"]],
            "neighbor_counts": sorted({len(group) for group in analysis["neighbors"].values()}),
            "duplicate_groups": analysis["duplicates"]["groups"],
            "settings": _settings(script),
            "source_sha256": sha256_file(script),
        },
    }


if __name__ == "__main__":
    write_json(ROOT / "output/data/archive-measurements.json", measurements(ROOT))
