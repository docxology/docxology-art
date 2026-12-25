#!/usr/bin/env python3
"""Render deterministic print figures for the docxology-art manuscript.

Reads the generated payloads (``data/analysis.js``, ``data/stats.json``, and
``data/artworks.js``) and writes three 300 dpi PNGs under
``docs/manuscript/figures/``:

* ``embedding-map.png`` -- t-SNE embedding coloured by k-means cluster
* ``timeline.png`` -- works per year with a cumulative curve
* ``resolution.png`` -- high-resolution tier counts and percentages

The script fetches nothing, reads no source images, and uses only the bundled
DejaVu fonts.  Each output is rendered to a temporary file and atomically
replaced, so an interrupted run never leaves a half-written figure.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import MaxNLocator, StrMethodFormatter  # noqa: E402

try:
    from .common import DATA_DIR, REPO_ROOT  # noqa: E402
except ImportError:  # python3 scripts/build_manuscript_figures.py
    from common import DATA_DIR, REPO_ROOT  # noqa: E402

ANALYSIS_PATH = DATA_DIR / "analysis.js"
ARTWORKS_PATH = DATA_DIR / "artworks.js"
STATS_PATH = DATA_DIR / "stats.json"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "docs" / "manuscript" / "figures"

DPI = 300
FIGURE_METADATA = {"Software": "docxology-art manuscript figures"}

# Highest-resolution tier first.  The archive currently uses exactly these six.
TIER_ORDER = (
    "X-Large 4K",
    "X-Large 3K",
    "Large 2048",
    "Large 1600",
    "Large",
    "Medium 640",
)
TIER_COLORS = {
    "X-Large 4K": "#2f4f5f",
    "X-Large 3K": "#3f6a7c",
    "Large 2048": "#5b889a",
    "Large 1600": "#83a8b6",
    "Large": "#aec5cd",
    "Medium 640": "#d3e0e5",
}

BAR_FACE = "#a8bcc7"
BAR_EDGE = "#40525e"
CUMULATIVE_COLOR = "#8c2f39"
INK = "#1f1f1f"
GRID = "#e3e3e3"


class FigureDataError(ValueError):
    """Raised when generated data does not satisfy the figure contract."""


def _load_js_global(path: Path, global_name: str) -> dict:
    """Parse ``window.<global_name> = {...};`` as JSON."""
    text = path.read_text(encoding="utf-8")
    marker = f"window.{global_name}"
    marker_index = text.find(marker)
    if marker_index < 0:
        raise FigureDataError(f"{path}: missing {marker} assignment")
    start = text.find("{", marker_index)
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise FigureDataError(f"{path}: could not locate the {global_name} object")
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise FigureDataError(f"{path}: invalid JSON payload: {exc}") from exc
    if not isinstance(payload, dict):
        raise FigureDataError(f"{path}: expected an object payload")
    return payload


def _read_json(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FigureDataError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise FigureDataError(f"{path}: expected an object payload")
    return payload


def _load_inputs() -> tuple[dict, dict, dict]:
    """Load and cross-check the three generated data sources."""
    analysis = _load_js_global(ANALYSIS_PATH, "DOCXOLOGY_ART_ANALYSIS")
    artworks = _load_js_global(ARTWORKS_PATH, "DOCXOLOGY_ART")
    stats = _read_json(STATS_PATH)

    records = artworks.get("artworks")
    points = analysis.get("points")
    clusters = analysis.get("clusters")
    if not isinstance(records, list) or not records:
        raise FigureDataError(f"{ARTWORKS_PATH}: no artworks")
    if not isinstance(points, dict) or not points:
        raise FigureDataError(f"{ANALYSIS_PATH}: no embedding points")
    if not isinstance(clusters, list) or not clusters:
        raise FigureDataError(f"{ANALYSIS_PATH}: no clusters")

    total = len(records)
    if analysis.get("count") != total:
        raise FigureDataError(
            f"analysis count {analysis.get('count')!r} != {total} artworks"
        )
    if stats.get("count") != total:
        raise FigureDataError(f"stats count {stats.get('count')!r} != {total} artworks")
    if len(points) != total:
        raise FigureDataError(f"{len(points)} embedding points != {total} artworks")

    years_block = stats.get("years")
    if not isinstance(years_block, dict):
        raise FigureDataError(f"{STATS_PATH}: missing year range")
    min_year = years_block.get("min")
    max_year = years_block.get("max")
    if (
        not isinstance(min_year, int)
        or not isinstance(max_year, int)
        or min_year > max_year
    ):
        raise FigureDataError(f"{STATS_PATH}: invalid year range {years_block!r}")

    artwork_ids = {str(record.get("id")) for record in records}
    if set(points) != artwork_ids:
        missing = len(artwork_ids - set(points))
        extra = len(set(points) - artwork_ids)
        raise FigureDataError(
            f"embedding ids do not match artworks (missing {missing}, extra {extra})"
        )

    cluster_ids = {int(cluster["id"]) for cluster in clusters}
    point_clusters = {int(point["cluster"]) for point in points.values()}
    if not point_clusters <= cluster_ids:
        unknown = sorted(point_clusters - cluster_ids)
        raise FigureDataError(f"embedding points reference unknown clusters: {unknown}")

    projection = analysis.get("projection")
    if not isinstance(projection, dict) or not isinstance(projection.get("tsne"), dict):
        raise FigureDataError(f"{ANALYSIS_PATH}: malformed tsne projection block")
    for record in records:
        if record.get("year") is None:
            raise FigureDataError(f"artwork {record.get('id')} has no year")
        highres = record.get("highres")
        if not isinstance(highres, dict) or not highres.get("tier"):
            raise FigureDataError(f"artwork {record.get('id')} has no resolution tier")
        if str(highres["tier"]) not in TIER_ORDER:
            raise FigureDataError(
                f"artwork {record.get('id')} has unexpected resolution tier "
                f"{highres['tier']!r}"
            )

    return analysis, artworks, stats


def _configure_style() -> None:
    """Apply one deterministic, print-oriented Matplotlib style."""
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8.5,
            "axes.titlesize": 10.5,
            "axes.titleweight": "semibold",
            "axes.labelsize": 8.5,
            "axes.labelcolor": INK,
            "axes.edgecolor": "#3a3a3a",
            "axes.linewidth": 0.8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "xtick.color": "#3a3a3a",
            "ytick.color": "#3a3a3a",
            "legend.fontsize": 7,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "axes.grid": False,
            "grid.color": GRID,
            "grid.linewidth": 0.6,
            "axes.axisbelow": True,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )


def _save_figure(fig: Figure, path: Path) -> None:
    """Atomically write a deterministic 300 dpi PNG."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".png", dir=path.parent
    )
    os.close(handle)
    temp_path = Path(temp_name)
    try:
        fig.savefig(
            temp_path,
            format="png",
            dpi=DPI,
            facecolor="white",
            metadata=FIGURE_METADATA,
        )
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)
        plt.close(fig)


def _short_label(label: str, limit: int = 30) -> str:
    clean = " ".join(str(label).split())
    if len(clean) <= limit:
        return clean
    return f"{clean[: limit - 1].rstrip()}…"


def _render_embedding(analysis: dict, path: Path) -> dict[str, int]:
    """t-SNE scatter with cluster colours, numbered centroids, and a legend."""
    points = analysis["points"]
    clusters = sorted(analysis["clusters"], key=lambda cluster: int(cluster["id"]))

    colors: dict[int, str] = {}
    members: dict[int, list[tuple[float, float]]] = {}
    for cluster in clusters:
        cluster_id = int(cluster["id"])
        colors[cluster_id] = str(cluster["color"])
        members[cluster_id] = []
    for artwork_id in sorted(points):
        point = points[artwork_id]
        cluster_id = int(point["cluster"])
        members[cluster_id].append((float(point["x"]), float(point["y"])))

    all_x = [x for pairs in members.values() for x, _ in pairs]
    all_y = [y for pairs in members.values() for _, y in pairs]
    x_pad = 0.05 * (max(all_x) - min(all_x))
    y_pad = 0.05 * (max(all_y) - min(all_y))

    fig, ax = plt.subplots(figsize=(8.0, 5.4))
    fig.subplots_adjust(left=0.075, right=0.68, top=0.86, bottom=0.12)

    for cluster in clusters:
        cluster_id = int(cluster["id"])
        xs, ys = zip(*members[cluster_id])
        ax.scatter(
            xs,
            ys,
            s=16,
            color=colors[cluster_id],
            edgecolors="white",
            linewidths=0.25,
            alpha=0.92,
            zorder=2,
        )

    handles = []
    for cluster in clusters:
        cluster_id = int(cluster["id"])
        center = cluster.get("center") or []
        if len(center) >= 2:
            ax.annotate(
                str(cluster_id + 1),
                xy=(float(center[0]), float(center[1])),
                ha="center",
                va="center",
                fontsize=7,
                fontweight="bold",
                color=INK,
                zorder=5,
                bbox={
                    "boxstyle": "round,pad=0.22",
                    "facecolor": "white",
                    "edgecolor": colors[cluster_id],
                    "linewidth": 0.7,
                    "alpha": 0.9,
                },
            )
        tags = [
            str(tag).strip()
            for tag in (cluster.get("tags") or [])
            if str(tag).strip()
        ]
        label_source = " · ".join(tags[:3]) if tags else cluster.get("label")
        label = _short_label(label_source or f"Cluster {cluster_id + 1}")
        size = int(cluster.get("size", len(members[cluster_id])))
        handles.append(
            Line2D(
                [],
                [],
                marker="o",
                linestyle="none",
                markersize=4.5,
                markerfacecolor=colors[cluster_id],
                markeredgecolor="white",
                markeredgewidth=0.5,
                label=f"{cluster_id + 1}  {label}  ({size})",
            )
        )

    ax.set_xlim(min(all_x) - x_pad, max(all_x) + x_pad)
    ax.set_ylim(min(all_y) - y_pad, max(all_y) + y_pad)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color("#c9c9c9")
        spine.set_linewidth(0.8)
    ax.set_xlabel("t-SNE dimension 1")
    ax.set_ylabel("t-SNE dimension 2")
    ax.set_title(
        f"Visual embedding map (t-SNE) · {len(points)} works",
        loc="left",
        pad=10,
    )

    ax.legend(
        handles=handles,
        loc="center left",
        bbox_to_anchor=(1.02, 0.5),
        frameon=False,
        title=f"k-means cluster (n = {len(clusters)})",
        title_fontsize=7.5,
        fontsize=6.8,
        handletextpad=0.35,
        labelspacing=0.55,
        borderaxespad=0.0,
        alignment="left",
    )

    _save_figure(fig, path)
    return {"points": len(points), "clusters": len(clusters)}


def _render_timeline(artworks: dict, stats: dict, path: Path) -> dict[str, int]:
    """Works-per-year bars with a cumulative curve on a secondary axis."""
    records = artworks["artworks"]
    year_counts = Counter(int(record["year"]) for record in records)

    years_block = stats["years"]
    min_year = int(years_block["min"])
    max_year = int(years_block["max"])
    if sum(year_counts.values()) != len(records):
        raise FigureDataError("year counts do not cover every artwork")
    if min(year_counts) < min_year or max(year_counts) > max_year:
        raise FigureDataError("artwork years fall outside the stats year range")
    years = list(range(min_year, max_year + 1))
    counts = [year_counts.get(year, 0) for year in years]
    total = sum(counts)

    cumulative: list[int] = []
    running = 0
    for count in counts:
        running += count
        cumulative.append(running)

    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    fig.subplots_adjust(left=0.095, right=0.90, top=0.86, bottom=0.21)

    bars = ax.bar(
        years,
        counts,
        width=0.76,
        color=BAR_FACE,
        edgecolor=BAR_EDGE,
        linewidth=0.6,
        zorder=3,
    )
    for bar, count in zip(bars, counts):
        if not count:
            continue
        ax.annotate(
            str(count),
            xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
            xytext=(0, 2),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=6,
            color="#333333",
        )

    ax.set_xlim(min_year - 0.7, max_year + 0.7)
    ax.set_ylim(0, max(counts) * 1.14)
    ax.set_xticks(years)
    ax.set_xticklabels([str(year) for year in years], rotation=45, ha="right")
    ax.set_xlabel("Year")
    ax.set_ylabel("Works per year")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_title(
        f"Archive growth, {min_year}–{max_year} · {total:,} works",
        loc="left",
        pad=10,
    )

    ax2 = ax.twinx()
    ax2.plot(
        years,
        cumulative,
        color=CUMULATIVE_COLOR,
        linewidth=1.5,
        marker="o",
        markersize=2.6,
        markerfacecolor="white",
        markeredgewidth=0.9,
        zorder=4,
        label="Cumulative works",
    )
    ax2.set_ylabel("Cumulative works")
    ax2.set_ylim(0, total * 1.06)
    ax2.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
    ax2.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))

    handles = [
        Patch(
            facecolor=BAR_FACE,
            edgecolor=BAR_EDGE,
            linewidth=0.6,
            label="Works per year",
        ),
        Line2D(
            [],
            [],
            color=CUMULATIVE_COLOR,
            marker="o",
            markersize=3.5,
            markerfacecolor="white",
            linewidth=1.5,
            label="Cumulative works",
        ),
    ]
    ax.legend(
        handles=handles,
        loc="upper left",
        frameon=False,
        fontsize=7,
        handlelength=1.6,
        labelspacing=0.45,
        borderaxespad=0.6,
    )

    _save_figure(fig, path)
    return {"years": len(years), "works": total}


def _render_resolution(artworks: dict, path: Path) -> dict[str, int]:
    """Horizontal tier bars labelled with counts and percentages."""
    records = artworks["artworks"]
    tier_counts = Counter(str(record["highres"]["tier"]) for record in records)
    unexpected = sorted(set(tier_counts) - set(TIER_ORDER))
    if unexpected:
        raise FigureDataError(f"unexpected resolution tiers: {unexpected}")

    tiers = [tier for tier in TIER_ORDER if tier_counts.get(tier)]
    if not tiers:
        raise FigureDataError(f"{ARTWORKS_PATH}: no high-resolution tiers")
    counts = [tier_counts[tier] for tier in tiers]
    total = sum(counts)
    positions = list(range(len(tiers)))
    percentages = [100.0 * count / total for count in counts]
    max_count = max(counts)

    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    fig.subplots_adjust(left=0.22, right=0.96, top=0.86, bottom=0.15)

    ax.barh(
        positions,
        counts,
        height=0.62,
        color=[TIER_COLORS[tier] for tier in tiers],
        edgecolor="#33414a",
        linewidth=0.6,
        zorder=3,
    )
    ax.set_yticks(positions)
    ax.set_yticklabels(tiers)
    ax.invert_yaxis()
    ax.set_xlim(0, max_count * 1.20)
    ax.set_xlabel("Number of works")
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.tick_params(axis="y", length=0)
    ax.set_title(
        f"Resolution tiers of high-resolution images (n = {total:,})",
        loc="left",
        pad=10,
    )

    for count, percentage, position in zip(counts, percentages, positions):
        ax.annotate(
            f"{count:,} ({percentage:.1f}%)",
            xy=(count, position),
            xytext=(6, 0),
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=7,
            color=INK,
        )

    _save_figure(fig, path)
    return {"tiers": len(tiers), "works": total}


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _run(output_dir: Path) -> int:
    _configure_style()
    analysis, artworks, stats = _load_inputs()
    output_dir.mkdir(parents=True, exist_ok=True)

    embedding = _render_embedding(analysis, output_dir / "embedding-map.png")
    timeline = _render_timeline(artworks, stats, output_dir / "timeline.png")
    resolution = _render_resolution(artworks, output_dir / "resolution.png")

    print(
        f"embedding-map.png: {embedding['points']} points, "
        f"{embedding['clusters']} clusters"
    )
    print(f"timeline.png: {timeline['years']} years, {timeline['works']} works")
    print(f"resolution.png: {resolution['tiers']} tiers, {resolution['works']} works")
    print(f"wrote 3 figures to {_display_path(output_dir)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render deterministic manuscript figures from generated data."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"figure output directory (default: {_display_path(DEFAULT_OUTPUT_DIR)})",
    )
    args = parser.parse_args(argv)
    try:
        return _run(args.output_dir)
    except FigureDataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
