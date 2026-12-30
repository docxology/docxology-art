# Data contract

All generated files are UTF-8 JSON (or JavaScript assigning a global) with
repository-relative image paths.  Writers use temp-file + `os.replace`, so a
reader never sees a partial file.  The pipeline is split into independent
stages, each owning one file set:

| Stage | Script | Owned outputs |
| --- | --- | --- |
| Metadata | `scripts/sync_artworks.py` | `data/artworks.json`, `data/artworks-index.json`, `data/collections.json` |
| Fresh links | `scripts/resolve_flickr_downloads.py` | `data/flickr-downloads.json` |
| Images | `scripts/fetch_images.py` | `data/image-manifest.json`, `images/highres/*.jpg`, `images/thumbs/*.jpg` |
| Visual analysis | `scripts/analyze_images.py`, `scripts/vision_embed.swift` | `data/analysis.js`; `.cache/embeddings.f32`, `.cache/embeddings.meta.json`, `.cache/embeddings.input.json` |
| Site | `scripts/build_site.py` | `data/artworks.js`, `data/stats.json` |
| Validation | `scripts/validate.py` | none (reads every output; nonzero exit on failure) |
| Figures | `scripts/build_manuscript_figures.py` | `docs/manuscript/figures/*.png` |
| Manuscript rendering | `docs/manuscript/` sources with Pandoc + XeLaTeX (see `docs/manuscript/README.md`) | `docs/manuscript/output/pdf/docxology-art_combined.pdf`, `docs/manuscript/output/web/index.html` |
| Public pages | `scripts/build_pages.py` | `_site/` including `_site/images/display/*.jpg`, `_site/data/artworks.js` |
| Release bundle | `scripts/build_release_bundle.py` | Local ZIP and `RELEASE_MANIFEST.json` in the ignored release directory |
| Zenodo deposit | `scripts/publish_zenodo.py` | Zenodo draft/record (external; no repository output) |

`scripts/validate.py` reads every output and fails on any missing, duplicate,
stale, or unreadable entry.  Root `/output/`, `_site/`, `release/`, and
`.cache/` are gitignored and are never committed.  The manuscript source and
its figure registry are authored inputs; rendered files under
`docs/manuscript/output/` are release artifacts and are committed when the
release process requires them.

## `data/artworks.json`

```json
{
  "schema_version": "docxology-art.artworks.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "source": {
    "repository": "docxology/docxology",
    "artworks_path": "data/artworks.json",
    "collections_path": "pages/ART_COLLECTIONS.md",
    "count": 943,
    "source_generated_at": "2026-12-08T00:00:00Z"
  },
  "count": 943,
  "artworks": [
    {
      "id": "55349041831",
      "title": "Solstice (Turning Point)",
      "desc": "Once per year ...",
      "tags": ["solstice", "summersolstice"],
      "date": "2026-06-21 14:25:06",
      "date_upload": "2026-06-21 21:27:06",
      "views": "323",
      "media": "photo",
      "flickr_url": "https://www.flickr.com/photos/43693624@N07/55349041831",
      "license": "14",
      "license_name": "CC BY-NC 4.0",
      "license_url": "https://creativecommons.org/licenses/by-nc/4.0/",
      "slug": "solstice-turning-point",
      "year": 2026,
      "decade": "2020s",
      "month": "2026-06",
      "tag_count": 14,
      "highres": {
        "tier": "X-Large 4K",
        "url": "https://live.staticflickr.com/...",
        "file": "images/highres/55349041831.jpg"
      },
      "thumb": {
        "tier": "Medium 640",
        "url": "https://live.staticflickr.com/...",
        "file": "images/thumbs/55349041831.jpg"
      },
      "collections": [{"slug": "lettering-verse", "title": "Lettering & Verse"}],
      "sizes": {"Original": "https://..."}
    }
  ]
}
```

Records are ordered newest upload first, matching the source export.  `sizes`
is the untouched Flickr remote-size map; the local archive never depends on it
at runtime.  `highres` is the selected tier for the configured fetch policy;
`thumb` is always the 640px grid preview when Flickr offers it.

## `data/artworks-index.json`

Compact navigation index derived from the master file:

```json
{
  "schema_version": "docxology-art.index.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "count": 943,
  "fields": ["id", "title", "tags", "date", "year", "decade", "slug", "thumb", "highres", "collections"],
  "artworks": [
    {
      "id": "55349041831",
      "title": "Solstice (Turning Point)",
      "tags": ["solstice"],
      "date": "2026-06-21 14:25:06",
      "year": 2026,
      "decade": "2020s",
      "slug": "solstice-turning-point",
      "thumb": "images/thumbs/55349041831.jpg",
      "highres": "images/highres/55349041831.jpg",
      "collections": ["lettering-verse"]
    }
  ]
}
```

## `data/collections.json`

```json
{
  "schema_version": "docxology-art.collections.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "source_sha256": "...",
  "count": 6,
  "collections": [
    {
      "slug": "active-inference",
      "title": "Active Inference",
      "intro": "Drawings of the free-energy principle...",
      "tags": ["activeinference", "freeenergy"],
      "keywords": ["Active Inference", "Free Energy"],
      "count": 8,
      "member_ids": ["55349041831", "..."]
    }
  ]
}
```

A work joins a collection when any normalized Flickr tag is listed in the
collection's `tags`, or any `keywords` phrase occurs in the title.  Matching is
case-insensitive; tag whitespace is removed before comparison.  The source of
truth remains `pages/ART_COLLECTIONS.md` in the public repository; the sync
stage records its SHA-256 so curation changes are visible in review.

## `data/flickr-downloads.json`

Fresh per-work download links resolved from the public photo's
`/sizes/<size>/` page.  The static CDN URLs in `sizes` go stale, so the fetcher
prefers this map when `--resolved` is passed:

```json
{
  "schema_version": "docxology-art.flickr-downloads.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "count": 943,
  "downloads": {
    "55349041831": {
      "tier": "X-Large 4K",
      "size": "4k",
      "photo_id": "55349041831",
      "page_url": "https://www.flickr.com/photos/43693624@N07/55349041831/sizes/4k/",
      "url": "https://www.flickr.com/photo_download.gne?size=4k&id=55349041831&secret=...",
      "width": 4096,
      "height": 2575
    }
  },
  "failures": [{"id": "123", "error": "no available high-resolution size"}]
}
```

`width`/`height` are advisory (the size page may not state them); the image
manifest's probed dimensions are authoritative.  The resolver tries the policy's
preferred size page first, then falls back to the `/sizes/` index and the next
available size.  `fetch_images.py --resolved` prepends the resolved URL to the
static candidates, so a stale CDN URL is never preferred.

## `data/image-manifest.json`

```json
{
  "schema_version": "docxology-art.images.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "tier": "4k",
  "count": 943,
  "complete": true,
  "totals": {"highres_bytes": 123, "thumb_bytes": 45},
  "images": {
    "55349041831": {
      "file": "images/highres/55349041831.jpg",
      "width": 4096,
      "height": 2575,
      "bytes": 1772757,
      "sha256": "...",
      "format": "jpeg",
      "tier": "X-Large 4K",
      "source_url": "https://live.staticflickr.com/...",
      "thumb": {
        "file": "images/thumbs/55349041831.jpg",
        "width": 640,
        "height": 402,
        "bytes": 95000,
        "sha256": "...",
        "format": "jpeg",
        "tier": "Medium 640",
        "source_url": "https://live.staticflickr.com/..."
      }
    }
  },
  "failures": [{"id": "123", "error": "HTTP 404"}]
}
```

`complete` is true only when every artwork id in `data/artworks.json` has an
entry and `failures` is empty.  `totals` sums the recorded byte counts.  The
nested `thumb.tier` is `Medium 640` when the preview came from Flickr and
`Local 640` when `fetch_images.py --thumb-mode local` generated it from the
high-resolution file with `sips`.

## `data/analysis.js`

A JavaScript assignment containing the local visual-analysis layer:

```js
window.DOCXOLOGY_ART_ANALYSIS = {
  "schema_version": "docxology-art.analysis.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "count": 943,
  "model": {
    "name": "Apple Vision FeaturePrint",
    "revision": 2,
    "dimensions": 768,
    "normalized": true,
    "metric": "cosine"
  },
  "projection": {
    "tsne": {"perplexity": 30.0, "seed": 42, "source": "PCA-50 feature scores"},
    "pca": {"components": 3, "neighbors": 128}
  },
  "points": {
    "55349041831": {"x": 0.727017, "y": 0.452254, "z": -0.592507, "px": 0.671212, "py": 0.399192, "cluster": 1}
  },
  "clusters": [
    {"id": 1, "label": "Americana & Seals · lettering · letters", "tags": ["lettering", "letters", "politics", "cursive"], "collection": {"slug": "americana-seals", "title": "Americana & Seals", "count": 15}, "size": 110, "representative": "37127992554", "center": [0.335964, 0.338141, -0.238697], "pca_center": [0.563095, 0.333338], "collections": [{"slug": "americana-seals", "count": 15}, {"slug": "lettering-verse", "count": 13}, {"slug": "neuroscience-molecular-biology", "count": 11}, {"slug": "sacred-geometry-kabbalistic-triangles", "count": 5}], "color": "#3d7a8c"}
  ],
  "neighbors": {
    "55349041831": [{"id": "49465092626", "score": 0.9998}]
  },
  "closest_pairs": [{"a": "55349041831", "b": "49465092626", "score": 0.9998}],
  "outliers": ["37806025322"],
  "duplicates": {
    "threshold": 5,
    "pairs": [{"a": "55349041831", "b": "49465092626", "distance": 0, "score": 0.9998}],
    "groups": [{"ids": ["49465092626", "55349041831"], "distance": 0, "size": 2, "score": 0.9998}]
  },
  "metrics": {
    "55349041831": {"brightness": 0.8596, "contrast": 0.1124, "saturation": 0.0366, "ink": 0.0041, "edge": 0.0385, "palette": ["#cbcecc", "#e8e9ea", "#d2dbd8", "#f2f4f0", "#e1e7e6", "#ebeeeb"], "hash": "f7a7c193af0f0103"}
  },
  "aggregates": {
    "timeline": [{"year": 2009, "count": 26, "views": 45806, "cumulative": 26}],
    "monthly": [{"month": "2009-10", "count": 20}],
    "tag_counts": [{"tag": "drawing", "count": 909}],
    "tag_pairs": [{"a": "draw", "b": "drawing", "count": 880}],
    "orientation": {"landscape": 566, "portrait": 329, "square": 48},
    "tiers": {"X-Large 4K": 867},
    "collections": {"active-inference": 8},
    "clusters": [{"id": 0, "label": "Neuroscience & Molecular Biology · blackandwhite · triangle", "size": 141}],
    "brightness_hist": [{"from": 0.0, "to": 0.1, "count": 1}],
    "ink_hist": [{"from": 0.0, "to": 0.1, "count": 626}],
    "size_hist": [{"from": 0.0, "to": 1.1612, "count": 96}],
    "metrics_summary": {"brightness": 0.7592, "contrast": 0.2153, "ink": 0.1098, "median_mb": 3.021, "total_mb": 2902.5}
  }
};
```

`model` is the embedding identity. `dimensions` is asserted to be 768 by the
producer; `normalized` means Python divided each row by its L2 norm before any
similarity or projection. `revision` comes from Vision's `currentRevision` on a
fresh run (revision 2 in the current archive) and is fixed at 2 when the local
embedding cache is reused.

`projection` records the settings used to build the display coordinates.
`tsne.perplexity` is the **requested** perplexity (30), `tsne.seed` is 42, and
`tsne.source` names the first 50 PCA scores used as input. `pca.components` is
the number of PCA components exposed for display (3), while `pca.neighbors` is
the number of retained PCA scores (128 for 943 works). The key is named
`neighbors` in the payload, but its value is a component count, not a
nearest-neighbour count.

`points` is keyed by artwork id and contains the robust-scaled t-SNE coordinates
(`x`, `y`), the third PCA score (`z`), the 2D PCA projection (`px`, `py`), and
the k-means cluster id. Coordinates are navigation aids, not metric distances;
see [`ANALYSIS.md`](ANALYSIS.md#coordinates-are-navigation-aids).

`clusters` is ordered by descending size, with ids remapped from 0. Each entry
has `label`, up to four distinctive `tags`, an optional dominant `collection`
object, `size`, a `representative` artwork id, `center` (mean t-SNE `x`/`y` plus
mean PCA `z`), `pca_center` (mean `px`/`py`), up to four `collections` counts,
and a fixed `color`. Cluster labels are heuristic summaries, not ground truth.

`neighbors` is keyed by every artwork id and holds exactly the top 12 cosine
neighbours in the original normalized 768-d FeaturePrint space, sorted by
descending `score` with artwork id as tie-breaker. `closest_pairs` is the 24
highest-scoring unique pairs across the corpus. `outliers` is 12 artwork ids
with the greatest isolation (`1 - maximum cosine similarity`). All scores are
rounded to four decimals.

`duplicates.threshold` is the average-hash Hamming distance for the `pairs`
list (`5`). `pairs` contains up to 60 pairs at distance `<= 5`; `groups` is the
stricter union-find result: pairs at distance `<= 3`, kept only when mean
pairwise cosine similarity is at least `0.93`, with `distance` the minimum pair
distance and `score` that mean. Groups are capped at 30. Duplicate evidence is
for human review only; nothing is deleted or hidden automatically.

`metrics` is keyed by artwork id and computed from the 640 px thumbnail:
`brightness`, `contrast`, `saturation`, `ink`, and `edge` are rounded to four
decimals; `palette` has six lowercase CSS hex colours; `hash` is a
16-character lowercase average hash. A thumbnail decode failure yields zero
metrics, a white palette, the all-zero hash, and an optional `error` string.

`aggregates` feeds the dashboard and is recomputed from the same records,
manifest, metrics, clusters, and points: `timeline` is zero-filled by year and
includes parsed views and cumulative counts; `monthly` covers `YYYY-MM` values;
`tag_counts` is the top 40 tags; `tag_pairs` is the top 30 co-occurring pairs;
`orientation`, `tiers`, `collections`, and `clusters` are counts; the three
histograms use fixed bins; `metrics_summary` reports means plus median and total
high-resolution megabytes. Counts are descriptive, not uncertainty estimates.

The analysis is optional at runtime: if `data/analysis.js` is absent, the map
and dashboard show a build notice while the gallery and descriptive statistics
continue to work. `scripts/validate.py` requires the file in a complete archive.
The embedding cache in `.cache/` (`.f32`, `.meta.json`, `.input.json`) is local
scratch and is never published. Its fingerprint is the artwork count plus each
image's id, byte size, and `mtime_ns`; it does not hash pixels or model
revision. Use `--force-embeddings` after changing images or upgrading macOS.
Full methods, regeneration commands, and limitations are in
[`ANALYSIS.md`](ANALYSIS.md).

## `data/stats.json`

```json
{
  "schema_version": "docxology-art.stats.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "count": 943,
  "image_count": 943,
  "years": {"min": 2009, "max": 2026},
  "decades": [{"label": "2000s", "count": 26}],
  "collections": [{"slug": "active-inference", "title": "Active Inference", "count": 8}],
  "top_tags": [{"tag": "drawing", "count": 909}],
  "orientations": {"landscape": 566, "portrait": 329, "square": 48},
  "tag_count": 2090,
  "license_counts": [{"name": "CC BY-NC 2.0", "count": 942}, {"name": "CC BY-NC 4.0", "count": 1}],
  "totals": {"highres_bytes": 3043445671, "thumb_bytes": 102670149, "all_bytes": 3146115820}
}
```

`orientations` is derived from downloaded image dimensions (width > height,
height > width, otherwise square).  `top_tags` is the 60 most frequent tags,
ties broken alphabetically.

## `data/artworks.js`

A single JavaScript assignment consumed by `index.html`:

```js
window.DOCXOLOGY_ART = {
  "schema_version": "docxology-art.site.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "count": 943,
  "stats": {},
  "collections": [],
  "artworks": [
    {
      "id": "55349041831",
      "title": "Solstice (Turning Point)",
      "desc": "Once per year ...",
      "tags": ["solstice"],
      "date": "2026-06-21 14:25:06",
      "year": 2026,
      "decade": "2020s",
      "month": "2026-06",
      "views": "323",
      "flickr_url": "https://...",
      "license_name": "CC BY-NC 4.0",
      "license_url": "https://...",
      "slug": "solstice-turning-point",
      "collections": [{"slug": "lettering-verse", "title": "Lettering & Verse"}],
      "highres": {"file": "images/highres/55349041831.jpg", "width": 4096, "height": 2575, "bytes": 1772757, "tier": "X-Large 4K"},
      "thumb": {"file": "images/thumbs/55349041831.jpg", "width": 640, "height": 402, "bytes": 95000}
    }
  ]
};
```

`build_site.py` fails when a record is missing from the image manifest or a
referenced file does not exist (override with `--allow-missing` only for
partial previews; never commit a site built that way).

## Development metadata and manuscript evidence

The top-level `CITATION.cff` describes the development sources. Its version
is the planned calendar version from `pyproject.toml`. The development
record has no release date or DOI. The nested `preferred-citation` holds
the published dataset's title, authors, version, date, concept DOI and
version identifier. The top-level `.zenodo.json` is draft metadata for
the same planned version. Its description identifies the earlier deposit
and its `isVersionOf` relation points to the concept DOI. It carries no
new deposit identifier.

Running `python3 scripts/manuscript_evidence.py` writes
`output/data/archive-measurements.json` atomically. This file contains

- `archive`, with independent counts by Flickr tier and measured long edge,
  decimal storage totals, thumbnail dimensions and thumbnail sources.
- `chronology`, with separate annual and cumulative counts by date taken
  and upload date, a count of differing years and the latest upload date.
- `orientations`, `licenses`, `distinct_tags`, `collections` and
  `memberships`, derived from the exported statistics and collections.
- `analysis`, with retained model and projection metadata, cluster sizes,
  neighbor counts, duplicate groups, method settings and the analysis
  script's SHA-256 digest.

The Pages build packages the manuscript's bibliography, authored figure
registry and three plots alongside the source Markdown. It supplies the
original bibliography for the retained HTML when the tagged index and
bibliography match their recorded SHA-256 digests. This step writes only
to the generated Pages directory.

## Publication and release artifacts for the v1.0.0 tag

The following examples document the published edition. See the
[version guide](guides/versioning-and-releases.md) for the original files.

The publication metadata and release artifacts are not part of the archive
pipeline, but they are versioned contracts: the release bundle builder and
publisher read them, and the release is not reproducible if they disagree.
The runbook is in [`PUBLISHING.md`](PUBLISHING.md).

### `CITATION.cff`

Authored Citation File Format metadata, version `1.2.0`. It is the citation
source for the archive and must agree with `.zenodo.json` and the manuscript:

```yaml
cff-version: 1.2.0
title: "A Local-First Visual Archive of Pen-and-Ink Science Art: ..."
type: dataset
license: "CC-BY-NC-4.0"
version: "1.0.0"
doi: "10.5281/zenodo.25024929"          # concept DOI, citation identifier
identifiers:
  - type: doi
    value: "10.5281/zenodo.25024929"     # concept
  - type: doi
    value: "10.5281/zenodo.25024930"     # version 1.0.0
```

`doi` is always the **concept** DOI, never the version DOI. `version` is the
release version; `date-released` is the actual publication date. Authors,
ORCID, affiliation, keywords, and abstract are maintained here and mirrored in
`.zenodo.json`. Do not invent identifiers: only the reserved pair above is
valid for this release.

### `.zenodo.json`

Authored Zenodo deposit metadata. `scripts/publish_zenodo.py` requires
`title`, `creators`, `description`, `license`, and `upload_type`, then sends
the object as the draft's `metadata`:

```json
{
  "creators": [{"name": "Friedman, Daniel Ari", "affiliation": "Active Inference Institute", "orcid": "0000-0001-6232-9096"}],
  "title": "A Local-First Visual Archive of Pen-and-Ink Science Art: Metadata, High-Resolution Renditions, and On-Device Embedding Analysis",
  "description": "… Concept DOI: 10.5281/zenodo.25024929. Version DOI for this v1.0.0 deposit: 10.5281/zenodo.25024930.",
  "version": "1.0.0",
  "license": "cc-by-nc-4.0",
  "access_right": "open",
  "language": "eng",
  "upload_type": "publication",
  "publication_type": "other",
  "keywords": ["pen-and-ink art", "science art", "visual archive", "data descriptor"],
  "related_identifiers": [
    {"identifier": "10.5281/zenodo.25024929", "relation": "isVersionOf", "scheme": "doi"},
    {"identifier": "https://github.com/docxology/docxology-art", "relation": "isSupplementTo", "scheme": "url"},
    {"identifier": "https://docxology.github.io/docxology-art/", "relation": "isDocumentedBy", "scheme": "url"}
  ]
}
```

The description must name the version DOI; the concept DOI is related with
`isVersionOf`. The license is the repository/metadata license (CC BY-NC 4.0),
not a relicensing of the images. `scripts/build_release_bundle.py` validates
the version, license, title, concept relation, and both DOIs before building.

### `docs/manuscript/output/`

The manuscript renderer writes:

- `docs/manuscript/output/pdf/docxology-art_combined.pdf` — the combined,
  DOI-bearing manuscript. Its title/citation block must contain the concept
  DOI.
- `docs/manuscript/output/web/index.html` — the combined HTML edition
  (alternate candidates under `output/html/` are accepted by the bundle
  builder).

Both are release inputs. The template renderer writes its own
`output/pdf/` and `output/web/` tree at the checkout root; the release process
stages those files into `docs/manuscript/output/` before the Pages and bundle
builders run. The bundle builder refuses to build without the PDF and at least
one HTML entry point; `scripts/build_pages.py` copies any PDF/HTML under
`docs/manuscript/output/` into `_site/`. Manuscript sources, the figure
registry, and figure PNGs live in `docs/manuscript/`; figures are produced by
`scripts/build_manuscript_figures.py` and are authored release inputs, not site
data.

### `docs/manuscript/figures/figure_registry.json`

Authored figure registry consumed by the manuscript and figure tooling:

```json
{
  "schema_version": "docxology-art-figure-registry-v1",
  "figures": [
    {
      "label": "fig:embedding",
      "filename": "embedding-map.png",
      "caption": "Two-dimensional t-SNE projection of the 943 works ...",
      "generated_by": "scripts/build_manuscript_figures.py (data/analysis.js: points and clusters)",
      "metadata": {
        "alt_text": "Scatter plot of 943 works in a two-dimensional t-SNE projection ..."
      }
    }
  ]
}
```

The registry has one entry per generated PNG. `label` is the Pandoc-crossref
label, `filename` is relative to `docs/manuscript/figures/`, and
`metadata.alt_text` is required for accessible HTML/PDF. Captions name the
source data and the projection limits. Regenerate the PNGs with `make figures`;
do not edit the images by hand.

### `release/RELEASE_MANIFEST.json`

Generated by `scripts/build_release_bundle.py` alongside
`release/docxology-art-v1.0.0.zip`. The directory is gitignored; the manifest
is attached to the GitHub release and uploaded to Zenodo with the bundle.
Values that depend on the build (bundle sizes/file counts and every hash) are
shown as placeholders in this shape example.

```json
{
  "schema_version": "docxology-art.release.v1",
  "title": "A Local-First Visual Archive of Pen-and-Ink Science Art: ...",
  "version": "1.0.0",
  "generated_at": "2026-12-09T00:00:00Z",
  "doi": "10.5281/zenodo.25024929",
  "doi_url": "https://doi.org/10.5281/zenodo.25024929",
  "version_doi": "10.5281/zenodo.25024930",
  "record_url": "https://zenodo.org/records/25024930",
  "license": "CC-BY-NC-4.0",
  "license_url": "https://creativecommons.org/licenses/by-nc/4.0/",
  "image_licenses": {"CC BY-NC 2.0": 942, "CC BY-NC 4.0": 1},
  "repository": {
    "url": "https://github.com/docxology/docxology-art",
    "pages": "https://docxology.github.io/docxology-art/",
    "commit": "<40-character SHA>",
    "branch": "main",
    "describe": "v1.0.0",
    "dirty": false
  },
  "manuscript": {
    "pdf": "docs/manuscript/output/pdf/docxology-art_combined.pdf",
    "html": "docs/manuscript/output/web/index.html",
    "source": "docs/manuscript/"
  },
  "counts": {
    "artworks": 943,
    "highres_images": 943,
    "thumbnails": 943,
    "collections": 6,
    "tags": 2090,
    "bundled_files": 0,
    "bundled_bytes": 0,
    "files_by_category": {},
    "manuscript_pdf_files": 1,
    "manuscript_html_files": 1,
    "visual_clusters": 12,
    "neighbour_lists": 943,
    "image_metric_records": 943,
    "duplicate_review_pairs": 60,
    "duplicate_groups": 1
  },
  "image_payload": {
    "bundled": false,
    "highres_bytes": 3043445671,
    "thumb_bytes": 102670149,
    "resolution_tiers": {"Large": 11, "Large 1600": 9, "Large 2048": 33, "Medium 640": 3, "X-Large 3K": 20, "X-Large 4K": 867},
    "note": "High-resolution images and local thumbnails stay in the Git checkout and are not copied into the release bundle."
  },
  "archive": {
    "path": "release/docxology-art-v1.0.0.zip",
    "manifest_path": "release/RELEASE_MANIFEST.json",
    "format": "zip",
    "compression": "deflate",
    "file_count": 0,
    "uncompressed_bytes": 0,
    "compressed_bytes": 0,
    "sha256": "<zip SHA-256>",
    "reproducible": true
  },
  "excluded": [".git/", ".cache/", ".venv/", "images/highres/", "images/thumbs/", "images/display/", "release/", "_site/", "docs/manuscript/output/ except canonical PDF and HTML assets"],
  "files": [{"path": "README.md", "bytes": 0, "sha256": "<file SHA-256>"}]
}
```

`repository.commit` is `git rev-parse HEAD`; `dirty` is `true` when
`git status --porcelain` is non-empty. A release requires `dirty: false` and a
commit that matches the release tag. `archive.sha256` is the SHA-256 of the
finished ZIP; each `files[]` entry records the uncompressed path, byte count,
and SHA-256. ZIP entries are sorted, timestamped from `--date`,
`SOURCE_DATE_EPOCH`, or the commit date, permission-normalized, and written
atomically, so the bundle is reproducible from the same tree and date.

The bundle excludes the high-resolution image tree, thumbnails, display
previews, the Git checkout, `.cache/`, `_site/`, `release/`, and duplicate
renderer outputs. It includes the root files (`README.md`, `CITATION.cff`,
`.zenodo.json`, licenses, `pyproject.toml`, requirements, `Makefile`), viewer
files, `data/`, Python/Swift scripts, tests, documentation, and the rendered
manuscript PDF/HTML.

### `_site/` public artifact

Generated by `scripts/build_pages.py` and deployed by
`.github/workflows/pages.yml`; `_site/` is gitignored. It contains the viewer,
`data/analysis.js`, `data/stats.json`, a rewritten `data/artworks.js`,
`images/thumbs/`, `images/display/<id>.jpg` at a 1440 px long edge, license and
citation files, `docs/README.md`, and manuscript PDF/HTML. It never contains
`images/highres/`.

The rewritten site payload remains `window.DOCXOLOGY_ART` with schema
`docxology-art.site.v1`, but each artwork's `highres.file` becomes
`images/display/<id>.jpg` and two fields are added:

```json
{
  "fullres_url": "https://raw.githubusercontent.com/docxology/docxology-art/main/images/highres/55349041831.jpg",
  "public_preview": true
}
```

The payload root also has `"public_preview": true`. Original dimensions, byte
counts, titles, tags, and licenses are retained. The builder fails when the
artifact exceeds 1 GB or when a required viewer/data file is missing. The
manifest's `excluded` list names the high-resolution tree; deployment must not
reintroduce it.

### `.cache/zenodo-deposit.json`

Local-only deposit receipt, never committed or published. It records the
reserved ids and draft state used by `scripts/publish_zenodo.py` when
`--deposit-id` is not supplied:

```json
{
  "deposit_id": "25024930",
  "version_doi": "10.5281/zenodo.25024930",
  "concept_doi": "10.5281/zenodo.25024929",
  "conceptrecid": "25024929",
  "record_url": "https://zenodo.org/records/25024930",
  "state": "unsubmitted"
}
```

The cache is convenience state, not proof of publication. Verify the live DOI
and Zenodo record instead. Do not put tokens, upload URLs, or credentials in
this file.
