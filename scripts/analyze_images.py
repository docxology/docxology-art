#!/usr/bin/env python3
"""Build the local visual-analysis layer for the art archive.

The embedding model is Apple's on-device Vision FeaturePrint (768 dimensions,
revision 2). No model is downloaded and no image leaves the machine. The
analysis adds:

* a t-SNE map and a PCA map for interactive navigation,
* k-means clusters with distinctive-tag labels,
* cosine nearest neighbours for every work,
* image metrics (brightness, contrast, ink coverage, edge density, palette),
* average-hash near-duplicate candidates,
* aggregate distributions used by the dashboard.

Requirements are analysis-only; the viewer remains dependency-free. Run:

    make analyze

which uses ``uv run --with numpy --with scikit-learn --with pillow``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from itertools import combinations
from pathlib import Path

try:
    import numpy as np
    from PIL import Image
    from sklearn.cluster import KMeans
    from sklearn.manifold import TSNE
except ImportError as exc:  # pragma: no cover - documented setup path
    raise SystemExit(
        "analysis dependencies are missing; run `make analyze` "
        "(uv --with numpy --with scikit-learn --with pillow) "
        f"instead of plain python3 ({exc})"
    ) from exc

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = "docxology-art.analysis.v1"
SITE_PREFIX = "window.DOCXOLOGY_ART_ANALYSIS = "
DEFAULT_CLUSTERS = 12
DEFAULT_NEIGHBORS = 12
GENERIC_TAGS = {
    "art",
    "drawing",
    "draw",
    "ink",
    "paper",
    "sketch",
    "pen",
    "creative",
    "doodle",
    "illustration",
    "danielarifriedman",
    "daniel",
    "ari",
    "friedman",
    "freehand",
    "freedraw",
    "science",
    "philosophy",
}
CLUSTER_COLORS = [
    "#c65f3a",
    "#3d7a8c",
    "#8a6a2f",
    "#6a4c93",
    "#4d7c4a",
    "#a33b5c",
    "#2f6f9f",
    "#b06b2c",
    "#5b6b23",
    "#8c4a2f",
    "#3f7f74",
    "#7a4f8c",
]


class AnalysisError(Exception):
    """A user-facing analysis failure."""


def _read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AnalysisError(f"cannot read {path}: {exc}") from exc


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp"
    ) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    temporary.replace(path)
    path.chmod(0o644)


def _round(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def _robust_scale(values: np.ndarray, per_axis: bool = False) -> np.ndarray:
    """Map coordinates into roughly [-1, 1] without letting outliers dominate."""
    values = np.asarray(values, dtype=np.float64)
    if values.ndim == 1:
        values = values[:, None]
    axis = 0 if per_axis else None
    low = np.percentile(values, 0.5, axis=axis, keepdims=True)
    high = np.percentile(values, 99.5, axis=axis, keepdims=True)
    center = (low + high) / 2.0
    span = np.maximum((high - low) / 2.0, 1e-9)
    scaled = (values - center) / span
    return np.clip(scaled, -1.15, 1.15)


def _orientation(record: dict, manifest: dict) -> str:
    high = record.get("highres") if isinstance(record.get("highres"), dict) else {}
    entry = manifest.get(str(record.get("id") or "")) or {}
    width = int(entry.get("width") or high.get("width") or 0)
    height = int(entry.get("height") or high.get("height") or 0)
    if width <= 0 or height <= 0:
        return "unknown"
    if width > height:
        return "landscape"
    if height > width:
        return "portrait"
    return "square"


def _palette_and_hash(image: Image.Image) -> tuple[list[str], str]:
    small = image.resize((96, 96), Image.Resampling.LANCZOS)
    quantized = small.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    raw_palette = quantized.getpalette() or []
    counts = quantized.histogram()
    ranked = []
    for index, count in enumerate(counts):
        offset = index * 3
        if count <= 0 or offset + 2 >= len(raw_palette):
            continue
        rgb = tuple(int(channel) for channel in raw_palette[offset : offset + 3])
        ranked.append((int(count), rgb))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    palette: list[str] = []
    seen: set[tuple[int, int, int]] = set()
    for _, rgb in ranked:
        if rgb in seen:
            continue
        seen.add(rgb)
        palette.append("#%02x%02x%02x" % rgb)
        if len(palette) == 6:
            break
    while len(palette) < 6:
        palette.append(palette[-1] if palette else "#ffffff")

    gray = image.convert("L").resize((8, 8), Image.Resampling.LANCZOS)
    pixels = np.asarray(gray, dtype=np.float64).reshape(-1)
    threshold = pixels.mean()
    bits = pixels > threshold
    value = 0
    for bit in bits:
        value = (value << 1) | int(bool(bit))
    return palette, f"{value:016x}"


def _image_metrics(path: Path) -> tuple[dict, str]:
    with Image.open(path) as source:
        image = source.convert("RGB")
        work = image.resize((128, 128), Image.Resampling.LANCZOS)
        rgb = np.asarray(work, dtype=np.float64) / 255.0
        gray = (
            rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722
        )
        palette, average_hash = _palette_and_hash(image)

    saturation = (rgb.max(axis=2) - rgb.min(axis=2)).mean()
    edge = (
        np.abs(np.diff(gray, axis=0)).mean() + np.abs(np.diff(gray, axis=1)).mean()
    ) / 2.0
    metrics = {
        "brightness": _round(float(gray.mean()), 4),
        "contrast": _round(float(gray.std()), 4),
        "saturation": _round(float(saturation), 4),
        "ink": _round(float((gray < 0.32).mean()), 4),
        "edge": _round(float(edge), 4),
        "palette": palette,
        "hash": average_hash,
    }
    return metrics, average_hash


def _extract_embeddings(
    items: list[dict], *, output: Path, force: bool, root: Path
) -> tuple[np.ndarray, dict]:
    expected = len(items) * 768 * 4
    meta_path = output.with_suffix(".meta.json")
    signature = {
        "count": len(items),
        "files": [
            {
                "id": item["id"],
                "size": Path(item["file"]).stat().st_size,
                "mtime_ns": Path(item["file"]).stat().st_mtime_ns,
            }
            for item in items
        ],
    }
    if output.exists() and meta_path.exists() and not force and output.stat().st_size == expected:
        try:
            cached_signature = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cached_signature = None
        if cached_signature == signature:
            matrix = np.fromfile(output, dtype="<f4")
            if matrix.size == len(items) * 768:
                return matrix.reshape(len(items), 768).astype(np.float64), {
                    "model": "Apple Vision FeaturePrint",
                    "revision": 2,
                    "dimensions": 768,
                    "cached": True,
                }

    swift = shutil.which("swift")
    if not swift:
        raise AnalysisError("Swift is required for Apple Vision embeddings")
    input_path = output.with_suffix(".input.json")
    input_path.parent.mkdir(parents=True, exist_ok=True)
    input_path.write_text(json.dumps(items), encoding="utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        swift,
        str(root / "scripts" / "vision_embed.swift"),
        str(input_path),
        str(output),
    ]
    completed = subprocess.run(
        command,
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AnalysisError(
            f"Vision embedding failed: {completed.stderr.strip()[-2000:]}"
        )
    for line in completed.stderr.splitlines():
        print(line, file=sys.stderr)
    try:
        metadata = json.loads(completed.stdout.strip() or "{}")
    except json.JSONDecodeError as exc:
        raise AnalysisError(f"unreadable Vision metadata: {exc}") from exc
    if metadata.get("dimensions") != 768 or metadata.get("count") != len(items):
        raise AnalysisError(f"unexpected Vision metadata: {metadata}")
    matrix = np.fromfile(output, dtype="<f4")
    if matrix.size != len(items) * 768:
        raise AnalysisError(
            f"embedding size changed: {matrix.size} != {len(items) * 768}"
        )
    metadata["cached"] = False
    meta_path.write_text(json.dumps(signature, separators=(",", ":")), encoding="utf-8")
    return matrix.reshape(len(items), 768).astype(np.float64), metadata


def _cluster_labels(
    assignments: np.ndarray,
    tags_by_work: list[list[str]],
    cluster_count: int,
    global_counts: Counter[str],
    total: int,
) -> list[list[str]]:
    labels: list[list[str]] = []
    for cluster in range(cluster_count):
        members = [index for index, value in enumerate(assignments) if value == cluster]
        local: Counter[str] = Counter()
        for index in members:
            local.update(tags_by_work[index])
        size = max(len(members), 1)
        scored = []
        for tag, count in local.items():
            if tag.lower() in GENERIC_TAGS:
                continue
            if count < max(3, int(size * 0.08)):
                continue
            lift = (count / size) / max(global_counts[tag] / total, 1e-9)
            if lift <= 1.40:
                continue
            scored.append((lift, count, tag))
        scored.sort(key=lambda item: (-item[0], -item[1], item[2]))
        labels.append([tag for _, _, tag in scored[:4]])
    return labels


def _hash_pairs(
    hashes: list[str], embeddings: np.ndarray, ids: list[str]
) -> tuple[dict, list[str], list[dict]]:
    values = np.array([int(value, 16) for value in hashes], dtype=np.uint64)
    xor = values[:, None] ^ values[None, :]
    distances = np.bitwise_count(xor).astype(np.int16)
    similarity = embeddings @ embeddings.T

    pairs: list[dict] = []
    for left in range(len(ids)):
        for right in range(left + 1, len(ids)):
            distance = int(distances[left, right])
            if distance <= 5:
                pairs.append(
                    {
                        "a": ids[left],
                        "b": ids[right],
                        "distance": distance,
                        "score": _round(similarity[left, right], 4),
                    }
                )
    pairs.sort(
        key=lambda item: (item["distance"], -item["score"], item["a"], item["b"])
    )
    pairs = pairs[:60]

    parent = list(range(len(ids)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for left in range(len(ids)):
        for right in range(left + 1, len(ids)):
            if distances[left, right] <= 3:
                union(left, right)
    groups: dict[int, list[int]] = {}
    for index in range(len(ids)):
        groups.setdefault(find(index), []).append(index)
    duplicate_groups = []
    for members in groups.values():
        if len(members) < 2:
            continue
        member_ids = [ids[index] for index in members]
        pair_indexes = list(combinations(members, 2))
        minimum = min(int(distances[left, right]) for left, right in pair_indexes)
        group_score = float(
            np.mean([similarity[left, right] for left, right in pair_indexes])
        )
        if group_score < 0.93:
            continue
        duplicate_groups.append(
            {
                "ids": sorted(member_ids),
                "distance": minimum,
                "size": len(member_ids),
                "score": _round(group_score, 4),
            }
        )
    duplicate_groups.sort(key=lambda item: (item["distance"], -item["size"], item["ids"]))

    # Visual outliers: farthest from every other work in cosine space.
    max_similarity = similarity.copy()
    np.fill_diagonal(max_similarity, -np.inf)
    isolation = 1.0 - max_similarity.max(axis=1)
    outlier_indexes = np.argsort(-isolation)[:12]
    outliers = [ids[int(index)] for index in outlier_indexes]
    return (
        {
            "threshold": 5,
            "pairs": pairs,
            "groups": duplicate_groups[:30],
        },
        outliers,
    )


def _aggregates(
    records: list[dict],
    manifest: dict,
    metrics: dict[str, dict],
    clusters: list[dict],
    points: dict[str, dict],
) -> dict:
    yearly: Counter[int] = Counter()
    yearly_views: Counter[int] = Counter()
    monthly: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()
    tag_pairs: Counter[tuple[str, str]] = Counter()
    for record in records:
        year = record.get("year")
        if isinstance(year, int):
            yearly[year] += 1
            try:
                yearly_views[year] += int(str(record.get("views") or "0").replace(",", ""))
            except ValueError:
                pass
        month = str(record.get("month") or "")
        if len(month) == 7:
            monthly[month] += 1
        tags = [tag for tag in record.get("tags", []) if tag]
        tag_counts.update(tags)
        for left, right in combinations(sorted(set(tags)), 2):
            tag_pairs[(left, right)] += 1

    timeline = []
    cumulative = 0
    if yearly:
        for year in range(min(yearly), max(yearly) + 1):
            cumulative += yearly[year]
            timeline.append(
                {
                    "year": year,
                    "count": yearly[year],
                    "views": yearly_views[year],
                    "cumulative": cumulative,
                }
            )

    orientation = Counter(_orientation(record, manifest) for record in records)
    tiers = Counter(
        str(
            (manifest.get(record["id"]) or {}).get("tier")
            or (record.get("highres") or {}).get("tier")
            or "Unknown"
        )
        for record in records
    )
    collections = Counter()
    for record in records:
        for collection in record.get("collections", []):
            collections[str(collection.get("slug") or "")] += 1

    brightness = np.array(
        [metrics[record["id"]]["brightness"] for record in records if record["id"] in metrics],
        dtype=np.float64,
    )
    ink = np.array(
        [metrics[record["id"]]["ink"] for record in records if record["id"] in metrics],
        dtype=np.float64,
    )
    sizes = np.array(
        [
            float(
                (manifest.get(record["id"]) or {}).get("bytes")
                or (record.get("highres") or {}).get("bytes")
                or 0
            )
            for record in records
            if record.get("id") in points
        ],
        dtype=np.float64,
    )
    sizes = sizes[sizes > 0] / (1024 * 1024)

    def histogram(values: np.ndarray, bins: int, low: float, high: float) -> list[dict]:
        counts, edges = np.histogram(values, bins=bins, range=(low, high))
        return [
            {
                "from": _round(float(edges[index]), 4),
                "to": _round(float(edges[index + 1]), 4),
                "count": int(counts[index]),
            }
            for index in range(len(counts))
        ]

    return {
        "timeline": timeline,
        "monthly": [
            {"month": month, "count": monthly[month]} for month in sorted(monthly)
        ],
        "tag_counts": [
            {"tag": tag, "count": count}
            for tag, count in sorted(tag_counts.items(), key=lambda item: (-item[1], item[0]))[:40]
        ],
        "tag_pairs": [
            {"a": left, "b": right, "count": count}
            for (left, right), count in sorted(
                tag_pairs.items(), key=lambda item: (-item[1], item[0][0], item[0][1])
            )[:30]
        ],
        "orientation": dict(sorted(orientation.items())),
        "tiers": dict(sorted(tiers.items(), key=lambda item: (-item[1], item[0]))),
        "collections": {
            slug: count for slug, count in collections.items() if slug
        },
        "clusters": [
            {"id": cluster["id"], "label": cluster["label"], "size": cluster["size"]}
            for cluster in clusters
        ],
        "brightness_hist": histogram(brightness, 10, 0.0, 1.0),
        "ink_hist": histogram(ink, 10, 0.0, 1.0),
        "size_hist": histogram(sizes, 8, 0.0, max(8.0, float(sizes.max()) if sizes.size else 8.0)),
        "metrics_summary": {
            "brightness": _round(float(brightness.mean()), 4),
            "contrast": _round(
                float(
                    np.mean(
                        [
                            metrics[record["id"]]["contrast"]
                            for record in records
                            if record["id"] in metrics
                        ]
                    )
                ),
                4,
            ),
            "ink": _round(float(ink.mean()), 4),
            "median_mb": _round(float(np.median(sizes)), 3) if sizes.size else 0.0,
            "total_mb": _round(float(sizes.sum()), 1),
        },
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artworks", type=Path, default=REPO_ROOT / "data" / "artworks.json")
    parser.add_argument(
        "--manifest", type=Path, default=REPO_ROOT / "data" / "image-manifest.json"
    )
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "data" / "analysis.js")
    parser.add_argument(
        "--embeddings", type=Path, default=REPO_ROOT / ".cache" / "embeddings.f32"
    )
    parser.add_argument("--clusters", type=int, default=DEFAULT_CLUSTERS)
    parser.add_argument("--neighbors", type=int, default=DEFAULT_NEIGHBORS)
    parser.add_argument("--perplexity", type=float, default=30.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--force-embeddings", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = REPO_ROOT
    artworks_document = _read_json(args.artworks)
    if not isinstance(artworks_document, dict) or not isinstance(
        artworks_document.get("artworks"), list
    ):
        raise AnalysisError(f"unexpected artworks payload: {args.artworks}")
    records: list[dict] = [
        record for record in artworks_document["artworks"] if isinstance(record, dict)
    ]
    if args.limit:
        records = records[: args.limit]

    manifest_document = _read_json(args.manifest)
    manifest = (
        manifest_document.get("images", {})
        if isinstance(manifest_document, dict)
        else {}
    )
    if not isinstance(manifest, dict):
        manifest = {}

    items = []
    for record in records:
        artwork_id = str(record.get("id") or "")
        entry = manifest.get(artwork_id) or {}
        if isinstance(entry, dict) and entry.get("file"):
            path = Path(str(entry["file"]))
        else:
            path = Path("images") / "highres" / f"{artwork_id}.jpg"
        if not path.is_absolute():
            path = root / path
        if not path.is_file():
            raise AnalysisError(f"missing high-resolution image for {artwork_id}: {path}")
        items.append({"id": artwork_id, "file": str(path.resolve())})

    print(f"embeddings: {len(items)} images via Apple Vision FeaturePrint", file=sys.stderr)
    embeddings, model = _extract_embeddings(
        items, output=args.embeddings, force=args.force_embeddings, root=root
    )
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    if np.any(norms <= 1e-9) or not np.all(np.isfinite(embeddings)):
        raise AnalysisError("embedding matrix contains non-finite or zero vectors")
    embeddings = embeddings / norms

    centered = embeddings - embeddings.mean(axis=0, keepdims=True)
    left, singular, _ = np.linalg.svd(centered, full_matrices=False)
    scores = left * singular
    pca_components = min(128, scores.shape[1])
    pca_features = scores[:, :pca_components]
    pca2 = _robust_scale(pca_features[:, :2])
    pca3 = _robust_scale(pca_features[:, :3], per_axis=True)

    cluster_count = max(2, min(args.clusters, len(records) - 1))
    kmeans = KMeans(
        n_clusters=cluster_count,
        n_init=20,
        random_state=args.seed,
    ).fit(pca_features[:, : min(64, pca_features.shape[1])])
    raw_assignments = kmeans.labels_
    sizes = Counter(int(value) for value in raw_assignments)
    order = sorted(range(cluster_count), key=lambda value: (-sizes[value], value))
    remap = {old: new for new, old in enumerate(order)}
    assignments = np.array([remap[int(value)] for value in raw_assignments], dtype=np.int64)

    print(
        f"projection: t-SNE {len(records)} points (perplexity {args.perplexity:g})",
        file=sys.stderr,
    )
    tsne = TSNE(
        n_components=2,
        perplexity=min(args.perplexity, max(5.0, (len(records) - 1) / 3.0)),
        init="pca",
        learning_rate="auto",
        max_iter=1000,
        random_state=args.seed,
    ).fit_transform(pca_features[:, : min(50, pca_features.shape[1])])
    tsne2 = _robust_scale(tsne)

    ids = [item["id"] for item in items]
    tags_by_work = [list(record.get("tags") or []) for record in records]
    global_tags: Counter[str] = Counter()
    for tags in tags_by_work:
        global_tags.update(tags)
    cluster_tags = _cluster_labels(
        assignments, tags_by_work, cluster_count, global_tags, len(records)
    )

    # Nearest neighbours in the original normalized FeaturePrint space.
    similarity = embeddings @ embeddings.T
    np.fill_diagonal(similarity, -np.inf)
    neighbour_count = max(1, min(args.neighbors, len(records) - 1))
    candidate_indexes = np.argpartition(-similarity, neighbour_count, axis=1)[
        :, :neighbour_count
    ]
    neighbours: dict[str, list[dict]] = {}
    for row, artwork_id in enumerate(ids):
        candidates = sorted(
            candidate_indexes[row],
            key=lambda column: (-similarity[row, column], ids[int(column)]),
        )
        neighbours[artwork_id] = [
            {"id": ids[int(column)], "score": _round(float(similarity[row, column]), 4)}
            for column in candidates
        ]

    pair_indexes = np.triu_indices(len(ids), 1)
    pair_scores = similarity[pair_indexes]
    pair_order = np.argsort(-pair_scores)[:24]
    closest_pairs = [
        {
            "a": ids[int(pair_indexes[0][index])],
            "b": ids[int(pair_indexes[1][index])],
            "score": _round(float(pair_scores[index]), 4),
        }
        for index in pair_order
    ]

    metrics: dict[str, dict] = {}
    hashes: list[str] = []
    print("metrics: thumbnails, palettes, average hashes", file=sys.stderr)
    for index, record in enumerate(records):
        artwork_id = ids[index]
        thumb = (record.get("thumb") or {}).get("file")
        thumb_path = Path(str(thumb)) if thumb else Path("images/thumbs") / f"{artwork_id}.jpg"
        if not thumb_path.is_absolute():
            thumb_path = root / thumb_path
        try:
            metric, average_hash = _image_metrics(thumb_path)
        except Exception as exc:  # keep the analysis usable with a broken thumb
            metric = {
                "brightness": 0.0,
                "contrast": 0.0,
                "saturation": 0.0,
                "ink": 0.0,
                "edge": 0.0,
                "palette": ["#ffffff"],
                "hash": "0000000000000000",
                "error": str(exc)[:160],
            }
            average_hash = metric["hash"]
        metrics[artwork_id] = metric
        hashes.append(average_hash)
        if (index + 1) % 100 == 0:
            print(f"  metrics {index + 1}/{len(records)}", file=sys.stderr)

    duplicates, outliers = _hash_pairs(hashes, embeddings, ids)

    collection_titles: dict[str, str] = {}
    for record in records:
        for collection in record.get("collections") or []:
            slug = str(collection.get("slug") or "")
            title = str(collection.get("title") or "")
            if slug and title:
                collection_titles.setdefault(slug, title)

    clusters = []
    for cluster in range(cluster_count):
        members = [index for index, value in enumerate(assignments) if value == cluster]
        member_vectors = embeddings[members]
        centroid = member_vectors.mean(axis=0)
        centroid /= max(float(np.linalg.norm(centroid)), 1e-9)
        representative_index = max(
            members,
            key=lambda index: float(embeddings[index] @ centroid),
        )
        collection_counts: Counter[str] = Counter()
        for index in members:
            for collection in records[index].get("collections") or []:
                collection_counts[str(collection.get("slug") or "")] += 1
        top_collections = [
            {"slug": slug, "count": count}
            for slug, count in collection_counts.most_common(4)
            if slug
        ]
        tags = cluster_tags[cluster]
        top_collection = None
        for slug, count in collection_counts.most_common(4):
            if not slug:
                continue
            if count >= max(3, int(len(members) * 0.12)):
                top_collection = {
                    "slug": slug,
                    "title": collection_titles.get(slug, slug),
                    "count": count,
                }
                break
        if top_collection:
            short_tags = tags[:2]
            label = top_collection["title"]
            if short_tags:
                label += " · " + " · ".join(short_tags)
        elif tags:
            label = " · ".join(tags[:3])
        else:
            label = f"Cluster {cluster + 1}"
        clusters.append(
            {
                "id": cluster,
                "label": label,
                "tags": tags,
                "collection": top_collection,
                "size": len(members),
                "representative": ids[representative_index],
                "center": [
                    _round(tsne2[members, 0].mean()),
                    _round(tsne2[members, 1].mean()),
                    _round(pca3[members, 2].mean()),
                ],
                "pca_center": [
                    _round(pca2[members, 0].mean()),
                    _round(pca2[members, 1].mean()),
                ],
                "collections": top_collections,
                "color": CLUSTER_COLORS[cluster % len(CLUSTER_COLORS)],
            }
        )

    points = {}
    for index, artwork_id in enumerate(ids):
        points[artwork_id] = {
            "x": _round(tsne2[index, 0]),
            "y": _round(tsne2[index, 1]),
            "z": _round(pca3[index, 2]),
            "px": _round(pca2[index, 0]),
            "py": _round(pca2[index, 1]),
            "cluster": int(assignments[index]),
        }

    label_counts: Counter[str] = Counter(cluster["label"] for cluster in clusters)
    seen_labels: Counter[str] = Counter()
    for cluster in clusters:
        base = cluster["label"]
        if label_counts[base] > 1:
            seen_labels[base] += 1
            cluster["label"] = f"{base} #{seen_labels[base]}"

    aggregates = _aggregates(records, manifest, metrics, clusters, points)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(records),
        "model": {
            "name": model.get("model", "Apple Vision FeaturePrint"),
            "revision": model.get("revision", 2),
            "dimensions": model.get("dimensions", 768),
            "normalized": True,
            "metric": "cosine",
        },
        "projection": {
            "tsne": {
                "perplexity": args.perplexity,
                "seed": args.seed,
                "source": "PCA-50 feature scores",
            },
            "pca": {"components": 3, "neighbors": pca_components},
        },
        "points": points,
        "clusters": clusters,
        "neighbors": neighbours,
        "closest_pairs": closest_pairs,
        "outliers": outliers,
        "duplicates": duplicates,
        "metrics": metrics,
        "aggregates": aggregates,
    }
    text = SITE_PREFIX + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
    _write_text_atomic(args.output, text)
    print(
        f"wrote {args.output} ({len(text) / 1024:.0f} KiB, {len(records)} works, "
        f"{cluster_count} clusters, {neighbour_count} neighbors)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
