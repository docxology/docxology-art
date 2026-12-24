# Interfaces

The archive exposes files, command-line scripts, and browser hash routes.
[Operations](../OPERATIONS.md) covers setup and recovery, and
[Schema](../SCHEMA.md) defines the machine-readable data and artifact formats.

## Command line

Run commands from the repository root. Each linked Python entry point accepts
`--help` for its complete option list.

| Entry point | Inputs and effects |
| --- | --- |
| `make sync` · [`sync_artworks.py`](../../scripts/sync_artworks.py) | Imports upstream public metadata into the local artwork list, index, and collections. `--check` reports stale generated metadata. |
| `make resolve` · [`resolve_flickr_downloads.py`](../../scripts/resolve_flickr_downloads.py) | Reads the artwork list and resolves Flickr renditions into `data/flickr-downloads.json`. Set the rendition preference with `--tier` and select a subset with `--ids` or `--limit`. |
| `make fetch` · [`fetch_images.py`](../../scripts/fetch_images.py) | Downloads into the image tree and records sizes and hashes in `data/image-manifest.json`. `--verify` checks existing files locally. |
| `make site` · [`build_site.py`](../../scripts/build_site.py) | Builds `data/artworks.js` and `data/stats.json` from archive data. `--check` compares the outputs byte-for-byte. |
| `make analyze` · [`analyze_images.py`](../../scripts/analyze_images.py) | Uses local images and [`vision_embed.swift`](../../scripts/vision_embed.swift) on macOS to build `data/analysis.js`. `--force-embeddings` refreshes the embedding cache. |
| `make figures` · [`build_manuscript_figures.py`](../../scripts/build_manuscript_figures.py) | Builds [three PNGs](../manuscript/figures/README.md) from existing viewer and analysis data. Use `--output-dir` for a separate destination. |
| `make check` · [`validate.py`](../../scripts/validate.py) | Checks the archive and generated data. `--json` emits machine-readable results and `--hash` also re-hashes the images. |
| `make serve` · [`serve.py`](../../scripts/serve.py) | Serves the checkout as static files on `127.0.0.1:8000` by default. `--host` and `--port` set the bind address; dot-directories are hidden, and a non-loopback `--host` requires `--allow-non-loopback`. |
| [`build_pages.py`](../../scripts/build_pages.py) | Builds the bounded GitHub Pages tree in `_site/`. `--check-size` checks an existing artifact without rebuilding it. |
| [`build_release_bundle.py`](../../scripts/build_release_bundle.py) | Builds the release ZIP and manifest. `--output` and `--manifest` select their destinations. |
| [`publish_zenodo.py`](../../scripts/publish_zenodo.py) | Uses the Zenodo API to inspect or update a deposit. `--status` is the read-only mode. See the [release procedure](../PUBLISHING.md#3-upload-and-publish-the-zenodo-record) for the mutating modes. |

`validate.py --json` writes a single object with `root`, archive and
analysis counts, image byte totals, `errors`, and `ok`. It exits 1 when
validation reports errors and 0 when validation passes.

## Files and routes

- For metadata lookup, read [`data/artworks.json` and
  `data/artworks-index.json`](../SCHEMA.md#dataartworksjson). The
  [image manifest](../SCHEMA.md#dataimage-manifestjson) records paths,
  dimensions, byte counts, and hashes for the archived renditions.
- The [viewer payload](../SCHEMA.md#dataartworksjs) and [analysis
  payload](../SCHEMA.md#dataanalysisjs) are JavaScript files that define
  `window.DOCXOLOGY_ART` and `window.DOCXOLOGY_ART_ANALYSIS`. The
  [Pages artifact](../SCHEMA.md#_site-public-artifact) contains local
  display previews and links to the archived full-resolution images.
- Bookmark `#/`, `#/map`, `#/map/<photo-id>`, `#/dashboard`, or
  `#/art/<photo-id>` using the [viewer routes](../SITE.md#routes-and-deep-links).
  The static server exposes the checkout tree over HTTP. The viewer also runs
  from a local `file://` URL.
- For release verification, use the
  [release manifest](../SCHEMA.md#releaserelease_manifestjson). For the
  manuscript PDF, HTML, and generated reports, see the
  [render contract](../manuscript/README.md#render-and-validate).

## External integrations

- Metadata sync reads the upstream public export from a local checkout or
  over HTTP. Rendition resolution reads Flickr size pages, and the fetcher
  downloads the resolved images. See the
  [source and refresh workflow](../OPERATIONS.md#refresh-workflow).
- The [Pages workflow](../../.github/workflows/pages.yml) deploys `_site/`.
  Public full-resolution links use the archived files on GitHub.
- The Zenodo script reads deposit metadata and uses the deposit's returned
  links for uploads and publication. The
  [release runbook](../PUBLISHING.md#3-upload-and-publish-the-zenodo-record)
  covers credentials and the order of operations.

## Internal interfaces

[`app.js`](../../app.js) reads the two data globals, handles routes and
filters, and initializes [`DocxArtMap`](../../map.js) and
[`DocxArtDashboard`](../../dashboard.js) with the artwork index, data, and
callbacks. These two globals expose the view lifecycle methods `init`,
`setActive`, and `resize`. The map also exposes `setVisibleIds`,
`focusWork`, `focusCluster`, `clearSelection`, and `selectIds`. Both
views listen for `docxart:theme`. The Python modules under `scripts/`
are implementation and test helpers; call the command-line entry points
for automation.

The local Vision bridge runs `vision_embed.swift INPUT.json OUTPUT.f32`
via Swift. It takes a nonempty array of `{id, file}` items in row order
and writes a row-major Float32 matrix on macOS. Standard output provides a
JSON object with the row count, dimensions, bytes, and model metadata.
The Python caller reads little-endian floats and verifies that the row
count matches the request and the dimension is 768.
