# docxology-art

**A public, local-first archive of 943 pen-and-ink artworks by Daniel Ari
Friedman (2009–2026), with enriched metadata, high-resolution renditions, and
an on-device visual-analysis layer.**

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25024929.svg)](https://doi.org/10.5281/zenodo.25024929)
[![Version DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25024930.svg)](https://doi.org/10.5281/zenodo.25024930)
[![GitHub Pages](https://img.shields.io/badge/GitHub%20Pages-docxology--art-2f6f4e)](https://docxology.github.io/docxology-art/)
[![License: CC BY-NC 4.0](https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey)](LICENSE)

> Development version **2026.12.30** is an unreleased correction. The
> published files below belong to the earlier deposit.
>
> **Release 1.0.0 (2026-12-09).** Version 1.0.0 is published on Zenodo as
> record `25024930`. The concept DOI is `10.5281/zenodo.25024929`; the version
> DOI is `10.5281/zenodo.25024930`. Both identifiers resolve to the public
> record.

The archive is designed to work from a checkout, from `file://`, and from a
static GitHub Pages site. It has no database, backend, API key, or runtime
framework: metadata and the viewer are plain files, and the optional visual
analysis runs entirely on the local machine.

## Publication

**A Local-First Visual Archive of Pen-and-Ink Science Art: Metadata,
High-Resolution Renditions, and On-Device Embedding Analysis**

Daniel Ari Friedman · Active Inference Institute · version 1.0.0 · 2026-12-09

- [Manuscript PDF](docs/manuscript/output/pdf/docxology-art_combined.pdf)
- [Manuscript HTML](docs/manuscript/output/web/index.html)
- [Unreleased manuscript correction and build notes](docs/manuscript/README.md)

| Identifier | DOI | Status |
| --- | --- | --- |
| Concept DOI (cite the archive) | [`10.5281/zenodo.25024929`](https://doi.org/10.5281/zenodo.25024929) | Published; stable across versions |
| Version DOI (v1.0.0) | [`10.5281/zenodo.25024930`](https://doi.org/10.5281/zenodo.25024930) | Published; [record 25024930](https://zenodo.org/records/25024930) |

The data descriptor explains how the archive was assembled, how the visual
analysis was produced, what the projections and clusters can and cannot show,
and which claims the data do not support. See
[`docs/PUBLISHING.md`](docs/PUBLISHING.md) for the release runbook and current
deposit status.

## What the archive contains

| Path | Contents |
| --- | --- |
| `data/` | Enriched metadata for 943 works, six curated collections, 2,090 tags, per-image dimensions and hashes, statistics, the viewer payload, and the visual-analysis layer. |
| `images/highres/` | One high-resolution JPEG per work: 867 at X-Large 4K, 20 at 3K, 33 at Large 2048, 9 at 1600, 11 at 1024, and 3 at Medium 640. About 3.04 GB. |
| `images/thumbs/` | 943 local 640px previews used by the viewer. About 103 MB. |
| `index.html`, `style.css`, `app.js`, `map.js`, `dashboard.js` | The dependency-free gallery, interactive embedding map, and analysis dashboard. |
| `docs/` | Data contract, architecture, methods, operations, site, provenance, publishing, and manuscript sources. |
| `scripts/` | Reproducible sync, fresh-link resolution, download, analysis, site build, validation, serving, and release scripts. |
| `tests/` | Standard-library unit tests for the pipeline and viewer payload. |
| `release/` | Generated release bundle and manifest; not tracked in the repository. |

The works span 2009–2026: 26 from the 2000s, 749 from the 2010s, and 168 from
the 2020s. Orientations are 566 landscape, 329 portrait, and 48 square. The six
curated collections are Neuroscience & Molecular Biology (111), Collective
Behavior & Ants (46), Sacred Geometry & Kabbalistic Triangles (63), Active
Inference (8), Americana & Seals (139), and Lettering & Verse (31).

A single near-duplicate pair is flagged for human review: `49465092626` and
`55349041831`, with average-hash distance 0 and embedding cosine similarity
0.9998. Duplicate candidates are suggestions, never automatic deletions.

## Visual analysis

`make analyze` uses Apple Vision's `VNGenerateImageFeaturePrintRequest`
(revision 2) on a 1024px copy of each high-resolution image, producing a
768-dimensional unit vector per work. No model download, API key, or network
call is involved; images and embeddings stay on the machine. The analysis-only
dependencies are `numpy`, `scikit-learn`, and `pillow`, run through `uv`.

From those vectors the pipeline computes:

- **t-SNE 2D** (perplexity 30, PCA initialization, seed 42) and **PCA 2D/3D**
  projections.
- **k-means clusters** (k=12) on 64 PCA components, labelled from the dominant
  curated collection and distinctive Flickr tags.
- **Cosine neighbours** (top 12 in the original 768-dimensional space) for
  every work.
- **Image metrics** from thumbnails: brightness, contrast, ink coverage, edge
  density, a six-colour median-cut palette, and a 64-bit average hash.
- **Duplicate review candidates** using average-hash distance plus an embedding
  similarity floor.

Projection coordinates are navigation aids, not metric distances. Clusters
summarize visual similarity; they are not art-historical categories. See
[`docs/ANALYSIS.md`](docs/ANALYSIS.md) for methods, parameters, limitations, and
regeneration details. `scripts/validate.py` checks analysis coverage, finite
coordinates, palette and hash shapes, and duplicate groups.

## Quick start

Prerequisites: Python 3.11+ and `make`. The optional Apple Vision analysis
requires macOS with Swift and `uv`; manuscript rendering uses the template's
Pandoc/XeLaTeX toolchain.

```sh
git clone https://github.com/docxology/docxology-art.git
cd docxology-art
make serve          # http://127.0.0.1:8000
```

The viewer also opens directly from disk (`index.html`); serving is recommended
for correct MIME types and caching. Validation and tests are standard-library
only:

```sh
make check          # metadata, files, hashes, analysis, stats, and site
make test           # unit tests
```

Rebuild the derived layers when the source metadata or images change:

```sh
make sync           # refresh metadata from the public docxology export
make resolve        # resolve current Flickr download links
make fetch          # download missing images and thumbnails (resumable)
make site           # rebuild data/artworks.js and data/stats.json
make analyze        # rebuild embeddings, projections, clusters, and metrics
```

`make fetch WORKERS=8` controls download concurrency; the default one-request-
per-second spacing is deliberate because Flickr throttles generated renditions.
The fetch stage is resumable and retries only missing or failed files.
`make analyze` is macOS-only. The gallery, search, metadata, and descriptive
statistics work without the analysis layer; the map and dashboard show a
"run `make analyze`" notice until it exists.

Cloning the full repository transfers roughly 3 GB of high-resolution images.
For lightweight browsing, use the public Pages site or a sparse checkout that
omits `images/highres/`.

## Public site

Public address: <https://docxology.github.io/docxology-art/>. Deployment is
tracked in [`docs/PUBLISHING.md`](docs/PUBLISHING.md).

The Pages build deploys the viewer, the 640px thumbnails, a 1440px display
rendition, and the data payload. It does not copy the 3 GB `images/highres/`
tree. Each work links to its full-resolution JPEG on GitHub, alongside the
original Flickr record, license, tags, palette, ink coverage, visual cluster,
and nearest neighbours. The same gallery, map, and dashboard are available
locally.

The viewer is static HTML/CSS/JavaScript. It uses no external fonts, scripts,
images, analytics, cookies, or trackers; theme preference is stored only in the
browser's local storage. See [`docs/SITE.md`](docs/SITE.md) for public versus
local behavior, accessibility, deep links, and `file://` mode.

## Documentation

| Document | What it covers |
| --- | --- |
| [`docs/README.md`](docs/README.md) | Documentation map and reading order |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Pipeline, data flow, viewer modules, and publication path |
| [`docs/ANALYSIS.md`](docs/ANALYSIS.md) | Embeddings, projections, clustering, metrics, duplicates, limitations |
| [`docs/SCHEMA.md`](docs/SCHEMA.md) | Exact JSON and JavaScript data contracts |
| [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | Setup, make targets, refresh, throttling, failure modes, validation |
| [`docs/SITE.md`](docs/SITE.md) | Local and public viewer behavior, accessibility, privacy |
| [`docs/PROVENANCE.md`](docs/PROVENANCE.md) | Flickr source, transformations, resolution policy, licensing, DOI roles |
| [`docs/PUBLISHING.md`](docs/PUBLISHING.md) | Release runbook, Zenodo deposit, Pages deployment, verification |
| [`docs/AGENTS.md`](docs/AGENTS.md) | Editing and release rules for future contributors and agents |
| [`docs/manuscript/README.md`](docs/manuscript/README.md) | Manuscript source order and render instructions |
| [`LICENSE-IMAGES.md`](LICENSE-IMAGES.md) | Per-work image licenses and attribution |

The pipeline is `sync_artworks.py` → `resolve_flickr_downloads.py` →
`fetch_images.py` → `analyze_images.py` → `build_site.py` → `validate.py`, with
the manuscript renderer and release scripts downstream. Network fetches are
explicit steps; the viewer and site build require no Flickr API key.

## Citation

The archive's citation identifier is the concept DOI; the version DOI
identifies the immutable v1.0.0 record. Cite the concept DOI for the archive as
a whole, or the version DOI for this exact release. Machine-readable metadata
is in [`CITATION.cff`](CITATION.cff).

```bibtex
@dataset{friedman_docxology_art_2026,
  author    = {Friedman, Daniel Ari},
  title     = {A Local-First Visual Archive of Pen-and-Ink Science Art:
               Metadata, High-Resolution Renditions, and On-Device
               Embedding Analysis},
  year      = {2026},
  version   = {1.0.0},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25024929},
  url       = {https://doi.org/10.5281/zenodo.25024929},
  note      = {Version DOI: 10.5281/zenodo.25024930}
}
```

The accompanying data descriptor can be cited with the same concept DOI. If
your citation style requires an immutable record, use the version DOI.

## Licensing

- **Repository code, metadata, documentation, and site:** CC BY-NC 4.0. See
  [`LICENSE`](LICENSE).
- **Artwork images:** Creative Commons Attribution-NonCommercial, with the
  exact license stored per record in `data/artworks.json`. Of the 943 works,
  942 are CC BY-NC 2.0 and one is CC BY-NC 4.0. See
  [`LICENSE-IMAGES.md`](LICENSE-IMAGES.md).
- **Attribution:** Daniel Ari Friedman, with a link to the original Flickr
  source recorded per work.
- **Commercial reuse:** not granted by either license. Contact the artist for
  permission.

The image licenses are not interchangeable with the repository license. When
reusing an image, follow the per-work license rather than the repository
license. No image is relicensed by inclusion in this archive.

## Privacy

The archive is local-first. The viewer is a static site with no application-
level analytics, cookies, tracking pixels, third-party fonts, or third-party
scripts. It sends no data to an application server; opening a full-resolution
link is the reader's explicit choice. Visual analysis runs on-device, and its
embedding cache lives in `.cache/`, which is not committed. GitHub Pages and
GitHub itself may log standard HTTP requests under their own policies.

## Contact

- Artist and archive: <https://danielarifriedman.com/art.html>
- Issues and corrections: <https://github.com/docxology/docxology-art/issues>
- Source metadata: <https://github.com/docxology/docxology>

<!-- docxology-public-standard -->
## Public-repository standard

This repository follows the docxology public-repository standard
([`docs/repository-standard.md`](docs/repository-standard.md)).

- **Documentation:** [`docs/README.md`](docs/README.md) · [`docs/documentation-index.md`](docs/documentation-index.md) · [`docs/verification.md`](docs/verification.md)
- **Guides:** [`docs/guides/getting-started.md`](docs/guides/getting-started.md) · [`docs/guides/testing.md`](docs/guides/testing.md) · [`docs/guides/manuscript-rendering.md`](docs/guides/manuscript-rendering.md) · [`docs/guides/versioning-and-releases.md`](docs/guides/versioning-and-releases.md)
- **Manuscript:** [`docs/manuscript/README.md`](docs/manuscript/README.md)
- **API reference:** [`docs/api/README.md`](docs/api/README.md)
- **Tests:** `python3 -m unittest discover -s tests -v` (see [`tests/`](tests/) and CI under [`.github/workflows/`](.github/workflows/))
- **License:** see [`LICENSE`](LICENSE)
- **Citation:** see [`CITATION.cff`](CITATION.cff) and [`CHANGELOG.md`](CHANGELOG.md)

