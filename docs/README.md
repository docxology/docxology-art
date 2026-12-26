# docxology-art documentation

This repository is a public, citable archive of 943 pen-and-ink works by
Daniel Ari Friedman (2009–2026): enriched Flickr metadata, high-resolution
renditions, an on-device visual-analysis layer, and a dependency-free viewer.
The archive is built locally; the public site is produced as a bounded GitHub
Pages artifact.

## Reading order

1. [`../README.md`](../README.md) — project landing page, contents, quick start,
   and citation.
2. [`ARCHITECTURE.md`](ARCHITECTURE.md) — pipeline, data flow, viewer modules,
   manuscript renderer, and the Pages/Zenodo path.
3. [`SITE.md`](SITE.md) — local and public viewer behavior, routes, filters,
   public previews, theme, and accessibility.
4. [`SCHEMA.md`](SCHEMA.md) — exact JSON and JavaScript shapes owned by each
   stage.
5. [`ANALYSIS.md`](ANALYSIS.md) — embedding, projection, clustering, metrics,
   duplicate rule, and limitations.
6. [`OPERATIONS.md`](OPERATIONS.md) — prerequisites, `make` targets, refresh,
   resumability, throttling, failure recovery, and validation.
7. [`PROVENANCE.md`](PROVENANCE.md) — source chain, metadata transformations,
   resolution policy, hashes, licenses, privacy, and DOI roles.
8. [`manuscript/README.md`](manuscript/README.md) — manuscript sources, figure
   registry, and the render procedure.
9. [`PUBLISHING.md`](PUBLISHING.md) — release runbook for GitHub, Pages, and
   Zenodo.
10. [`api/README.md`](api/README.md) — command-line, artifact, and browser
    interfaces.

## Documentation map

| Document | Answers |
| --- | --- |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | How the stages, viewer, manuscript, and publication artifacts fit together. |
| [`SCHEMA.md`](SCHEMA.md) | What each generated file contains and which script owns it. |
| [`api/README.md`](api/README.md) | How to use the scripts, data files, and browser routes as interfaces. |
| [`ANALYSIS.md`](ANALYSIS.md) | How the 768-dimensional Vision embeddings become maps, clusters, neighbours, metrics, and duplicate candidates. |
| [`SITE.md`](SITE.md) | How to use the gallery, map, dashboard, and detail dialog; what differs between the local archive and the public Pages build. |
| [`OPERATIONS.md`](OPERATIONS.md) | How to set up, refresh, resume, throttle, validate, and recover the archive. |
| [`PROVENANCE.md`](PROVENANCE.md) | Where the works and metadata came from, what was transformed, what the hashes prove, and how to cite it. |
| [`PUBLISHING.md`](PUBLISHING.md) | How to cut a release, build the public artifact, deposit it in Zenodo, and verify the result. |
| [`manuscript/README.md`](manuscript/README.md) | How the data-descriptor manuscript is assembled and rendered. |
| [`../README.md`](../README.md) | The public project page and the shortest path to the archive. |

## Canonical links

| Resource | Link |
| --- | --- |
| Source repository | <https://github.com/docxology/docxology-art> |
| Public viewer (GitHub Pages) | <https://docxology.github.io/docxology-art/> |
| Concept DOI (citation) | <https://doi.org/10.5281/zenodo.25024929> |
| Version DOI (v1.0.0 record) | <https://doi.org/10.5281/zenodo.25024930> |
| Zenodo record | <https://zenodo.org/records/25024930> |
| Manuscript PDF | [`manuscript/output/pdf/docxology-art_combined.pdf`](manuscript/output/pdf/docxology-art_combined.pdf) |
| Upstream public export | <https://github.com/docxology/docxology> |

The Zenodo record is **published** (2026-12-09). The concept DOI is the citation
identifier; the version DOI identifies the immutable `1.0.0` record. The Pages
URL is the public deployment address. See [`PROVENANCE.md`](PROVENANCE.md)
for the DOI roles and [`PUBLISHING.md`](PUBLISHING.md) for the release state.

## At a glance

- 943 works, 2009–2026, from Daniel Ari Friedman's Flickr photostream
  (`43693624@N07`).
- 867 works at X-Large 4K, 20 at 3K, 33 at Large 2048, 9 at 1600, 11 at 1024,
  and 3 at Medium 640.
- About 3.04 GB of high-resolution images and 943 local 640 px thumbnails
  (about 103 MB).
- 6 curated collections, 2,090 distinct tags, and 12 k-means visual clusters.
- Apple Vision FeaturePrint revision 2, 768-dimensional unit vectors, computed
  locally; no cloud inference.
- One near-duplicate group: `49465092626` and `55349041831` (hash distance 0,
  cosine similarity 0.9998).
- Artwork images are CC BY-NC (942 under 2.0, one under 4.0); the repository
  is CC BY-NC 4.0. See [`PROVENANCE.md`](PROVENANCE.md).

## Common commands

```sh
make serve    # local viewer at http://127.0.0.1:8000/
make check    # validate metadata, images, analysis, and site data
make all      # sync, resolve, fetch, site, analyze, check
```

Local setup and the full command reference are in
[`OPERATIONS.md`](OPERATIONS.md). Viewer behavior is in [`SITE.md`](SITE.md).

## Repository standard and navigation

- [documentation-index.md](documentation-index.md) — complete index of repository and standard documents
- [repository-standard.md](repository-standard.md) — docxology public-repository standard followed here
- [verification.md](verification.md) — reproducible verification commands and scope
- [guides/getting-started.md](guides/getting-started.md) · [guides/testing.md](guides/testing.md) · [guides/manuscript-rendering.md](guides/manuscript-rendering.md) · [guides/versioning-and-releases.md](guides/versioning-and-releases.md)
- [manuscript/README.md](manuscript/README.md) — manuscript sources and build/validation notes
- [api/README.md](api/README.md) — API reference index
