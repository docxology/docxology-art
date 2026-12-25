# Architecture

`docxology-art` is a local-first archive with two outputs: a complete offline
working tree and a bounded public artifact. Metadata, images, analysis, and the
viewer are separate stages with explicit file ownership; no stage reads a file
that a later stage owns.

## Pipeline and data flow

```mermaid
flowchart TD
  subgraph Sources
    PUB["docxology/docxology<br/>data/artworks.json<br/>pages/ART_COLLECTIONS.md"]
    FLICKR["Flickr photostream<br/>43693624@N07"]
  end

  subgraph Metadata
    SYNC["scripts/sync_artworks.py"]
    ART["data/artworks.json<br/>data/artworks-index.json<br/>data/collections.json"]
  end

  subgraph Images
    RESOLVE["scripts/resolve_flickr_downloads.py"]
    DL["data/flickr-downloads.json"]
    FETCH["scripts/fetch_images.py"]
    IMG["images/highres/*.jpg<br/>images/thumbs/*.jpg"]
    MAN["data/image-manifest.json"]
  end

  subgraph Analysis
    ANALYZE["scripts/analyze_images.py<br/>scripts/vision_embed.swift"]
    CACHE[".cache/embeddings.f32<br/>.cache/embeddings.meta.json"]
    AN["data/analysis.js"]
  end

  subgraph Viewer
    BUILD["scripts/build_site.py"]
    SITE["data/artworks.js<br/>data/stats.json"]
    VIEWER["index.html<br/>app.js / map.js / dashboard.js<br/>style.css"]
  end

  subgraph Public
    PAGES["scripts/build_pages.py"]
    ARTIFACT["_site/<br/>images/display/*.jpg"]
    WORKFLOW[".github/workflows/pages.yml"]
    URL["docxology.github.io/docxology-art"]
  end

  VALIDATE["scripts/validate.py"]

  PUB --> SYNC
  SYNC --> ART
  FLICKR --> RESOLVE
  FLICKR --> FETCH
  ART --> RESOLVE
  RESOLVE --> DL
  ART --> FETCH
  DL --> FETCH
  FETCH --> IMG
  FETCH --> MAN
  ART --> ANALYZE
  MAN --> ANALYZE
  IMG --> ANALYZE
  ANALYZE --> CACHE
  ANALYZE --> AN
  ART --> BUILD
  MAN --> BUILD
  BUILD --> SITE
  SITE --> VIEWER
  AN --> VIEWER
  SITE --> PAGES
  AN --> PAGES
  VIEWER --> PAGES
  IMG --> PAGES
  PAGES --> ARTIFACT
  ARTIFACT --> WORKFLOW
  WORKFLOW --> URL

  ART -.-> VALIDATE
  DL -.-> VALIDATE
  MAN -.-> VALIDATE
  IMG -.-> VALIDATE
  AN -.-> VALIDATE
  SITE -.-> VALIDATE
```

The canonical build order is:

```
sync → resolve → fetch → analyze → build_site → validate
```

`make all` runs `sync → resolve → fetch → site → analyze → check`. The site and
analysis stages are independent once the images and manifest exist, so their
relative order does not change the result. The diagram follows the data
dependencies rather than the Makefile's display order.

## Stage ownership

| Stage | Script | Reads | Writes | Guarantees |
| --- | --- | --- | --- | --- |
| Metadata | [`scripts/sync_artworks.py`](../scripts/sync_artworks.py) | Public `data/artworks.json` and `pages/ART_COLLECTIONS.md` | `data/artworks.json`, `data/artworks-index.json`, `data/collections.json` | Preserves source fields and order; adds slugs, dates, local paths, and collection membership. `--check` is a byte-stable freshness gate. |
| Fresh links | [`scripts/resolve_flickr_downloads.py`](../scripts/resolve_flickr_downloads.py) | `data/artworks.json`, Flickr size pages | `data/flickr-downloads.json` | Resumable per-work map of current `photo_download.gne` URLs; failures are recorded, not hidden. |
| Images | [`scripts/fetch_images.py`](../scripts/fetch_images.py) | `data/artworks.json`, optional `data/flickr-downloads.json`, existing manifest | `data/image-manifest.json`, `images/highres/*.jpg`, `images/thumbs/*.jpg` | `.part` → probe → atomic publish; verifies existing files; records the tier actually downloaded. |
| Analysis | [`scripts/analyze_images.py`](../scripts/analyze_images.py), [`scripts/vision_embed.swift`](../scripts/vision_embed.swift) | `data/artworks.json`, `data/image-manifest.json`, high-resolution images, embedding cache | `data/analysis.js`, `.cache/embeddings.f32`, `.cache/embeddings.meta.json` | On-device Apple Vision embeddings; deterministic projections and clusters with a seed; optional at runtime. |
| Site data | [`scripts/build_site.py`](../scripts/build_site.py) | `data/artworks.json`, `data/collections.json`, `data/image-manifest.json` | `data/artworks.js`, `data/stats.json` | Cross-checks local images; deterministic body and reusable `generated_at`; `--check` detects stale output. |
| Validation | [`scripts/validate.py`](../scripts/validate.py) | Every generated file and image | None | Nonzero exit on missing, duplicate, stale, unreadable, or mismatched artifacts. |
| Figures | [`scripts/build_manuscript_figures.py`](../scripts/build_manuscript_figures.py) | `data/artworks.js`, `data/analysis.js`, `data/stats.json` | `docs/manuscript/figures/*.png` | Deterministic print figures for the manuscript; does not touch source data. |
| Public pages | [`scripts/build_pages.py`](../scripts/build_pages.py) | Viewer files, generated data, thumbnails, high-resolution images, manuscript output | `_site/`, `images/display/*.jpg` | Excludes `images/highres/`; rewrites viewer data to public previews; fails above the 1 GB budget. |
| Release bundle | [`scripts/build_release_bundle.py`](../scripts/build_release_bundle.py) | Documentation, data, viewer, scripts, tests, manuscript output | `release/docxology-art-v1.0.0.zip`, `release/RELEASE_MANIFEST.json` | Reproducible bundle; never copies the high-resolution or thumbnail image trees. |
| Zenodo deposit | [`scripts/publish_zenodo.py`](../scripts/publish_zenodo.py) | `.zenodo.json`, release files | Zenodo draft and record | Explicit steps only; token comes from `ZENODO_TOKEN`; never prints the token. |

Shared support modules: [`scripts/common.py`](../scripts/common.py) owns paths,
the tier policy, atomic JSON/text writes, and record helpers;
[`scripts/art_collections.py`](../scripts/art_collections.py) parses the curated
collection table; [`scripts/image_probe.py`](../scripts/image_probe.py) reads
image dimensions and format from headers without decoding pixels.

Exact file shapes are in [`SCHEMA.md`](SCHEMA.md). Analysis methods and limits
are in [`ANALYSIS.md`](ANALYSIS.md). Operational commands are in
[`OPERATIONS.md`](OPERATIONS.md).

## Metadata stage

`sync_artworks.py` reads the public export and the curated collection table. It
copies every source record and adds stable archive fields: `slug`, `year`,
`decade`, `month`, `tag_count`, local `highres` and `thumb` objects, and
`collections`. Descriptions are reduced to plain text. Source order (newest
upload first) is retained.

The public checkout is preferred when it exists beside this repository;
otherwise the script falls back to the raw GitHub URLs in
[`scripts/common.py`](../scripts/common.py). `data/collections.json` records the
SHA-256 of the exact `ART_COLLECTIONS.md` bytes used, so a curation change is
visible in review. The six collections are matched by normalized tag
intersection or a case-insensitive title keyword.

## Image stages

Flickr's static size URLs carry per-size secrets that eventually go stale.
`resolve_flickr_downloads.py` reads each public photo's `/sizes/<size>/` page,
extracts the current `photo_download.gne` link, and writes
`data/flickr-downloads.json`. `fetch_images.py --resolved` prepends that URL to
the static candidates, then falls back through the archive policy:

```
X-Large 4K → X-Large 3K → Large 2048 → Large 1600 → Large → Original
```

The manifest records the actual tier per work, so fallbacks are visible. The
fetcher writes to a sibling `.part` file, probes dimensions and format, then
publishes with an atomic rename. Existing files are verified by size and
dimensions; `--verify` re-hashes without downloading. `--upgrade` replaces a
lower-tier file only after a better candidate succeeds. With
`--thumb-mode local`, `sips` derives the 640 px preview from the high-resolution
file and the manifest records the `Local 640` tier.

Current archive: 867 works at 4K, 20 at 3K, 33 at 2048, 9 at 1600, 11 at 1024,
and 3 at 640. See [`PROVENANCE.md`](PROVENANCE.md) for the resolution policy in
context.

## Analysis stage

`analyze_images.py` sends a 1024 px copy of each high-resolution image through
`vision_embed.swift`, which uses Apple Vision's
`VNGenerateImageFeaturePrintRequest` revision 2 on the local machine. The
result is a 768-dimensional Float32 vector per work; Python normalizes each
vector to unit length. No model is downloaded and no image is uploaded.

The stage computes PCA scores, t-SNE 2D (perplexity 30, PCA init, seed 42),
PCA 2D/3D, k-means clusters (k=12) on 64 PCA components, exact cosine top-12
neighbours in 768-dimensional space, image metrics from thumbnails, a 64-bit
average hash, and near-duplicate review candidates. Embeddings are cached in
`.cache/` with a fingerprint of artwork count and each image's size and mtime;
`--force-embeddings` rebuilds them. The resulting `data/analysis.js` is a
script global, not a runtime API call.

If `data/analysis.js` is absent, the gallery and descriptive statistics still
work; the map and dashboard show a build notice.

## Viewer modules

| File | Responsibility |
| --- | --- |
| [`index.html`](../index.html) | Static shell: masthead, view tabs, filter form, gallery, map and dashboard panels, native detail `<dialog>`. |
| [`style.css`](../style.css) | Pitch-black responsive visual system; system fonts only; no external assets. |
| [`app.js`](../app.js) | Boots from `window.DOCXOLOGY_ART`, prepares records, renders gallery and filters, owns hash routing, opens the detail dialog, and initializes the two analysis views. |
| [`map.js`](../map.js) | Canvas embedding map: t-SNE 2D, PCA 2D, PCA 3D, colors, point sizing, pan/zoom/rotation, shift-drag selection, hulls, labels, and neighbour display. Exposes `window.DocxArtMap`. |
| [`dashboard.js`](../dashboard.js) | KPI cards, timeline, tag/collection/resolution/orientation charts, cluster cards, closest pairs, outliers, duplicate review, and metric histograms. Exposes `window.DocxArtDashboard`. |
| [`scripts/serve.py`](../scripts/serve.py) | Standard-library local HTTP server rooted at the repository; no-cache headers for HTML/CSS/JS so rebuilds appear on refresh. |

`data/artworks.js` assigns `window.DOCXOLOGY_ART`; `data/analysis.js` assigns
`window.DOCXOLOGY_ART_ANALYSIS`. The viewer reads both as script globals, which
is why it also works from `file://` without a data fetch.

## Manuscript renderer

The manuscript source lives in `docs/manuscript/`:

- `config.yaml` — publication metadata, source order, and output formats.
- `README.md` — source order, figure staging, and render commands.
- `preamble.md` — XeLaTeX-safe preamble.
- `00_abstract.md`, `01_introduction.md`, `02_data_and_archive.md`,
  `03_methods.md`, `04_results.md`, `05_reproducibility.md`,
  `06_limitations.md`, `07_conclusion.md`, `99_references.md` — one ordered H1
  section per file.
- `references.bib` — citations used by the Pandoc manuscript.
- `SYNTAX.md` — citation, cross-reference, and token conventions.
- `figures/figure_registry.json` — declared figures, captions, and alt text.
- `figures/*.png` — generated by `scripts/build_manuscript_figures.py`.

The manuscript is rendered with Pandoc and XeLaTeX using the docxology/template
standalone contract; the template renderer is
`infrastructure/rendering/pdf_renderer.py` in the `docxology/template`
repository. The exact invocation, template commit, and section order are
documented in [`manuscript/README.md`](manuscript/README.md). The template
writes its project `output/pdf/` and `output/web/` tree; the release layout
stages the combined PDF and HTML at
`docs/manuscript/output/pdf/docxology-art_combined.pdf` and
`docs/manuscript/output/web/index.html`, where the Pages builder and release
bundle expect them.

The archive pipeline and the manuscript build are deliberately separate:
`make analyze` and `make site` do not require Pandoc, and the manuscript
renderer does not modify archive data.

## Pages and Zenodo publication path

### GitHub Pages

`scripts/build_pages.py` creates `_site/` from the local archive without copying
`images/highres/`:

1. Copy the viewer, generated data, `images/thumbs/`, license files, citation
   metadata, `docs/README.md`, and any rendered manuscript PDF/HTML.
2. Generate `images/display/<id>.jpg` at a maximum long edge of 1440 px (JPEG
   quality 82, macOS `sips` with a Pillow fallback; existing fresh files are
   skipped).
3. Rewrite the `window.DOCXOLOGY_ART` payload so `highres.file` points to
   `images/display/<id>.jpg`, add
   `fullres_url = https://raw.githubusercontent.com/docxology/docxology-art/main/images/highres/<id>.jpg`,
   retain the original dimensions, and set `public_preview`.
4. Fail if `_site/` exceeds 1 GB.

`.github/workflows/pages.yml` deploys that artifact on pushes to `main` and
manual dispatches, using the standard Pages configure/upload/deploy actions.
The expected site is <https://docxology.github.io/docxology-art/>.

### Zenodo

`CITATION.cff` records the concept DOI `10.5281/zenodo.25024929`, the version
DOI `10.5281/zenodo.25024930`, version `1.0.0`, and the CC BY-NC 4.0 license;
`.zenodo.json` carries the deposit metadata and related identifiers.
`scripts/build_release_bundle.py` creates a manifest-backed zip without the
high-resolution, thumbnail, or display image trees; `scripts/publish_zenodo.py`
updates the metadata, uploads the files, and publishes only when explicitly
asked. Record `25024930` (version `1.0.0`) is published (2026-12-09); the
concept and version DOIs both resolve. A future version draft stays reserved
until its DOI resolves and its record is public. See
[`PUBLISHING.md`](PUBLISHING.md).

## Consistency rules

- Artwork ids are Flickr photo ids and are stable across every stage.
- All image paths in generated files are repository-relative.
- A stage writes only the files listed in the ownership table; `validate.py`
  never writes.
- JSON and JavaScript writers use a temporary file plus `os.replace`, so a
  reader never sees a partial file. The fetcher publishes both image files only
  after both downloads and probes succeed.
- `generated_at` is reused when the payload body is unchanged, keeping
  `--check` meaningful and diffs reviewable.
- Public publication is explicit. No build stage contacts Zenodo, and no token
  is stored in the repository.
