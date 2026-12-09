# Reproducibility {#sec:reproducibility}

## Environment

The metadata, fetch, site, and validation stages use only the Python standard
library. Visual analysis needs `numpy`, `scikit-learn`, and `pillow`, which the
`Makefile` supplies through `uv` so they do not enter the viewer's runtime:

```bash
uv run --with numpy --with scikit-learn --with pillow \
  python3 scripts/analyze_images.py
```

Embeddings are produced by `scripts/vision_embed.swift`, which requires macOS,
a Swift toolchain, and the system Vision framework. The manuscript needs
Pandoc and a XeLaTeX installation with the Latin Modern fonts
[@macfarlane2026pandoc; @friedman2026template]. No analysis step downloads a
model or contacts a remote service; only metadata sync, link resolution, and
image fetching use the network, and those stages are explicit.

## Regeneration order

The archive stages are independent and write disjoint file sets. Run them in
dependency order:

```bash
make sync
make resolve
make fetch
make analyze
make site
make check
make test
```

`make sync` refreshes metadata from the public export. `make resolve` obtains
current Flickr download links. `make fetch` downloads missing renditions and
thumbnails, skipping files that already match the manifest. `make analyze`
builds the embeddings, projections, clusters, neighbours, metrics, and
duplicate review. `make site` rebuilds the viewer data bundle and statistics.
`make check` validates the result, and `make test` runs the standard-library
unit tests.

The analysis cache is `.cache/embeddings.f32` plus
`.cache/embeddings.meta.json`. The cache is reused only when the artwork count,
file sizes, and modification times match the current inputs;
`--force-embeddings` rebuilds it. A changed high-resolution file therefore
invalidates the cache instead of silently mixing old and new vectors.

## Determinism and provenance

The t-SNE and k-means stages are seeded with 42, k-means uses `n_init = 20`,
and the projections read fixed PCA scores. JSON writers use a temporary file
followed by an atomic replace, and an unchanged payload keeps its previous
`generated_at` value. These choices make repeated runs on one machine
reproducible in content. They do not promise bit-for-bit identical
floating-point output across scikit-learn, NumPy, macOS, or Vision revisions;
the model and revision are recorded so a future difference is attributable.

`data/artworks.json` records the source repository, source paths, source
count, and the source's `generated_at` value. `data/collections.json` records
the SHA-256 of the exact collection file used. `data/image-manifest.json`
records a SHA-256 for every high-resolution image and thumbnail.
`data/analysis.js` records the model name, revision, dimension, normalization,
metric, projection parameters, cluster parameters, and its own build time.
Together these fields make the release's inputs and derived state inspectable
without relying on this paper's prose.

## Validation boundaries

`make check` runs `scripts/validate.py`. It checks metadata identity and
duplicate identifiers, the presence and readability of every local image and
thumbnail, manifest completeness, recorded statistics, and the viewer data
bundle. `python3 scripts/validate.py --hash` additionally recomputes every
SHA-256 and fails on mismatch. The tests exercise the sync, fetch, build,
analysis, and validation code with local fixtures; they do not certify that a
title, tag, or collection assignment is semantically correct.

Structural validation is deliberately separated from scholarly judgment. A
green check means the archive is internally consistent with its manifest. It
does not mean that the corpus is representative, that the licenses were
interpreted for a particular reuse, or that the clusters correspond to
art-historical categories.

## Manuscript render

The manuscript configuration enables PDF and HTML and disables slides, DOCX,
and EPUB. The render is performed with the docxology/template standalone
manuscript pipeline at the pinned template revision, not by a command in this
repository's `Makefile`. This section therefore documents the data pipeline
only; `README.md` gives the exact render and validation commands and the
template checkout revision.

The manuscript uses the same bibliography for both editions: natbib for the
PDF and citeproc for HTML. Figure accessibility text is authored in
`figures/figure_registry.json`, so a figure cannot silently lose its
alternative when the rendered format changes. Prose values are pinned to the
version 1.0.0 artifacts and name their source in the surrounding text; the
manuscript source contains no build-time substitution of numeric values.
