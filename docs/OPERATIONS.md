# Operations

This is the operator's guide to building, refreshing, validating, and repairing
the archive. The pipeline is resumable and deliberately polite to Flickr; most
failures are recovered by rerunning the affected stage rather than rebuilding
everything.

## Prerequisites

| Requirement | Needed for | Check |
| --- | --- | --- |
| macOS with Apple Vision and `sips` | On-device embeddings; local thumbnails; public display images | `swift --version`, `sips --help` |
| Swift toolchain (Xcode Command Line Tools) | `scripts/vision_embed.swift` | `swift --version` |
| Python 3.11 or newer | Every stage and the test suite | `python3 --version` |
| `uv` | Analysis, manuscript figures, and the template renderer environment | `uv --version` |
| Pandoc and XeLaTeX | Manuscript PDF/HTML only | `pandoc --version`, `xelatex --version` |
| Enough disk space | About 3.14 GB of working images plus Git objects and temporary files | `df -h .` |
| Git | Clone, review, release | `git --version` |

The base pipeline uses only the Python standard library. `uv` creates the
analysis environment from the `--with` flags in the Makefile; there is no
repository-wide virtualenv to activate. `make figures` uses
`requirements-analysis.txt` with `uv`.

macOS is required for Apple Vision and for the Makefile's local
`--thumb-mode local`; the metadata, site, validation, and test stages are
standard-library Python. The Pages builder falls back to Pillow when `sips` is
unavailable, and the fetcher can use Flickr thumbnails with
`--thumb-mode remote`.

## Local setup

```sh
git clone https://github.com/docxology/docxology-art.git
cd docxology-art

python3 --version
swift --version
uv --version

python3 -m unittest discover -s tests -v
make serve
```

The checked-in `data/` and `images/` trees are sufficient for the viewer. If a
checkout is missing images or generated files, follow the refresh workflow
below. `make serve` starts a standard-library server at
<http://127.0.0.1:8000/>; `python3 scripts/serve.py --open` opens a browser
automatically.

## Make targets

| Target | Runs | Notes |
| --- | --- | --- |
| `make all` | `sync`, `resolve`, `fetch`, `site`, `analyze`, `check` | Full refresh. Site and analysis are independent after fetch. |
| `make sync` | `scripts/sync_artworks.py` | Rebuilds metadata from the public export. |
| `make resolve` | `scripts/resolve_flickr_downloads.py --min-interval 1` | Resolves fresh Flickr download links; resumable per work. |
| `make fetch` | `scripts/fetch_images.py --resolved data/flickr-downloads.json --thumb-mode local --workers 3 --min-interval 1 --upgrade` | Downloads missing images, makes local 640 px thumbnails, and upgrades lower tiers. |
| `make analyze` | `uv run --with numpy --with scikit-learn --with pillow python3 scripts/analyze_images.py` | Local Vision embeddings, projections, clusters, neighbours, metrics, and duplicate candidates. |
| `make figures` | `uv run --with-requirements requirements-analysis.txt python3 scripts/build_manuscript_figures.py` | Writes the three manuscript figures from local data. |
| `make site` | `scripts/build_site.py` | Writes `data/artworks.js` and `data/stats.json`. |
| `make check` | `scripts/validate.py` | Validates metadata, images, analysis, stats, and site data; use `--hash` for SHA-256 checks. |
| `make test` | `python3 -m unittest discover -s tests -v` | Standard-library unit tests for the pipeline. |
| `make serve` | `scripts/serve.py` | Local viewer at <http://127.0.0.1:8000/>. |
| `make clean-partials` | `find . -name '*.part' -delete` | Removes interrupted download files. Do not run during an active fetch. |

Make variables: `PYTHON` (default `python3`), `WORKERS` (default `3`),
`RESOLVE_INTERVAL` (default `1`), `FETCH_INTERVAL` (default `1`), and
`ANALYSIS_DEPS` (the `uv --with` dependency flags). For example:

```sh
make fetch WORKERS=8 FETCH_INTERVAL=2
```

## Refresh workflow

1. **Sync metadata.** `make sync` reads the sibling public checkout when it
   exists, otherwise the raw GitHub export. Review the `data/` diff, then run
   `python3 scripts/sync_artworks.py --check` as a freshness gate.
2. **Resolve current links.** `make resolve` reads each public photo's size
   page and records the current download URL. Existing ids are skipped unless
   `--force` is used, so a normal rerun is cheap and resumable.
3. **Fetch images.** `make fetch` skips verified files, retries only missing or
   failed entries, and upgrades a work only when a higher tier is available and
   the new download succeeds.
4. **Analyze.** `make analyze` reuses a valid embedding cache and rebuilds the
   projections, clusters, neighbours, metrics, and duplicate candidates.
5. **Build site data.** `make site` cross-checks every referenced image and
   writes the viewer payload and statistics.
6. **Validate.** `make check`, then `python3 scripts/validate.py --hash` for a
   full checksum pass, then `make test`.

For a metadata-only change, steps 1, 5, and 6 are usually enough. For new
works, steps 1–6 are required. For a viewer-only change, `make site` plus
`make check` is enough; rerun `make analyze` when the image set changes.

### Sync sources

`sync_artworks.py` accepts `--source` and `--collections-source` as local paths
or URLs, plus `--out`, `--index-out`, and `--collections-out` for alternate
output locations. Its default is the sibling public checkout; when that is
absent it uses:

- `https://raw.githubusercontent.com/docxology/docxology/main/data/artworks.json`
- `https://raw.githubusercontent.com/docxology/docxology/main/pages/ART_COLLECTIONS.md`

`--dry-run` prints a summary without writing. `--check` regenerates in memory
and exits nonzero if any owned file is stale.

### Resolve options

```sh
python3 scripts/resolve_flickr_downloads.py --min-interval 1
python3 scripts/resolve_flickr_downloads.py --ids 49465092626,55349041831 --force
python3 scripts/resolve_flickr_downloads.py --limit 10
```

`--tier` selects the resolution policy (`4k` by default; other keys follow the
archive tier map). `--base` overrides the photostream base URL for testing.
`--timeout` controls each HTML request. Failures are written to the
`failures` array with the work id and error.

### Fetch options

```sh
python3 scripts/fetch_images.py --resolved data/flickr-downloads.json \
  --thumb-mode local --workers 4 --min-interval 1 --upgrade
python3 scripts/fetch_images.py --verify          # re-hash/re-probe, no download
python3 scripts/fetch_images.py --dry-run         # print candidate URLs
python3 scripts/fetch_images.py --ids 49465092626 --force
python3 scripts/fetch_images.py --tier 2048       # smaller working archive
```

The default policy is `4k`. `--resolved` prepends fresh URLs from the resolver
to the static `sizes` candidates. `--thumb-mode local` generates 640 px
thumbnails with `sips`; `remote` downloads Flickr's thumbnail instead.
`--upgrade` replaces a verified lower-tier file only after a better candidate
downloads and probes successfully. `--limit` and `--ids` are useful for small
repairs; `--root` relocates all default paths.

### Analysis options

```sh
uv run --with numpy --with scikit-learn --with pillow \
  python3 scripts/analyze_images.py --force-embeddings
uv run --with numpy --with scikit-learn --with pillow \
  python3 scripts/analyze_images.py --limit 50
uv run --with numpy --with scikit-learn --with pillow \
  python3 scripts/analyze_images.py --clusters 12 --neighbors 12 --seed 42
```

`--perplexity` defaults to `30`, `--clusters` to `12`, `--neighbors` to `12`,
and `--seed` to `42`. `--artworks`, `--manifest`, `--output`, and
`--embeddings` override paths. The cache fingerprint covers artwork count and
each image's size and mtime; deleting `.cache/` is safe but forces a full
re-embedding. See [`ANALYSIS.md`](ANALYSIS.md) for the method and its limits.

### Site and freshness checks

```sh
python3 scripts/build_site.py
python3 scripts/build_site.py --check
python3 scripts/sync_artworks.py --check
```

`build_site.py --check` compares freshly generated bytes with
`data/artworks.js` and `data/stats.json` and exits nonzero when either is stale.
`--allow-missing` downgrades missing manifest entries or image files to warnings
for an incomplete preview; do not use it for a release.

## Resumability

- **Resolver:** `data/flickr-downloads.json` is rewritten after every success
  or failure. Existing successful ids are skipped on the next run; `--force`
  refreshes selected ids.
- **Fetcher:** `data/image-manifest.json` is the source of truth. A work is
  skipped when its high-resolution file and thumbnail match the recorded size
  and dimensions. Interrupted downloads remain as `.part` files and are
  replaced atomically only after validation.
- **Embeddings:** `.cache/embeddings.f32` and `.cache/embeddings.meta.json`
  are reused when the signature matches. `--force-embeddings` rebuilds the
  matrix; a changed image size or mtime invalidates the cache automatically.
- **Display previews:** `scripts/build_pages.py` skips a display JPEG that is
  newer than its high-resolution source; `--force-display` regenerates all.
- **Analysis output:** `data/analysis.js` is rebuilt from the cached matrix and
  the current metadata. Deleting it does not require re-embedding.

## Throttling and rate limits

- The resolver serializes its HTML requests with a one-second minimum interval
  by default. Do not lower it for a full pass.
- The fetcher spaces request starts across all workers with
  `--min-interval` (default `0.75`; the Makefile uses `1`). `WORKERS` controls
  concurrency, not request rate.
- A `429` response honors `Retry-After` and pauses all workers for the shared
  cooldown (`--rate-limit-cooldown`, default 300 seconds). A work fails after
  its retry budget instead of silently recording a smaller tier.
- `403`, `404`, and `410` mark a candidate unavailable, so the fetcher tries the
  next candidate. `--retries` controls transient retries per candidate.
- If Flickr is slow or rate-limiting, reduce `WORKERS`, raise the interval, and
  let the resumable run continue later.

## Failure modes and recovery

| Symptom | Likely cause | Recovery |
| --- | --- | --- |
| Static CDN URLs return `403`, `404`, or `410` | Flickr size secrets went stale | Run `make resolve`, then rerun `make fetch`; use `--ids`/`--force` for a targeted repair. |
| `429 Too Many Requests` or a long cooldown | Request rate too high, or Flickr is throttling generated sizes | Lower `WORKERS`, raise the interval, wait for the cooldown, and rerun; the manifest preserves completed work. |
| `data/image-manifest.json` has `complete: false` or a `failures` entry | A candidate set was exhausted or a file failed validation | Read the error, run `python3 scripts/fetch_images.py --verify`, then retry the id; `--force` only for a genuinely bad local file. |
| `.part` files remain | Interrupted or failed download | Rerun `make fetch`; use `make clean-partials` only after the fetch has stopped. |
| A work is at a lower tier than expected | Flickr does not offer the higher rendition, or the upgrade has not run | Check `highres.tier`; run `make fetch` with `--upgrade`; the manifest records the tier actually available. |
| `analysis dependencies are missing` | Plain `python3` was used instead of the `uv` environment | Run `make analyze`. |
| `Swift is required for Apple Vision embeddings` | Xcode Command Line Tools/Swift is absent | Install the command-line tools, verify `swift --version`, and rerun. |
| Map or dashboard shows “run `make analyze`” | `data/analysis.js` is absent or unreadable | Run `make analyze`, then reload; the gallery still works. |
| Embeddings look stale after replacing images | Cache signature changed | Rerun `make analyze`; use `--force-embeddings` if the cache is suspect. |
| `validation FAILED` | Missing/stale metadata, image, manifest, stats, or analysis entry | Read the bounded error list; rerun the owning stage; use `--hash` for checksum mismatches. |
| `sync --check` or `build_site --check` exits 1 | Owned generated files are stale | Rerun the matching builder; do not hand-edit generated files. |
| Pages build exceeds 1 GB | Display previews or copied assets are too large | Inspect `_site/`; confirm `images/highres/` was not copied; use `--check-size` to test without deploying. |
| Manuscript render fails | Pandoc or XeLaTeX missing, or a source/registry error | Install the tools and follow [`manuscript/README.md`](manuscript/README.md); the archive build is unaffected. |

`validate.py --allow-incomplete` is only for a known partial preview. It is not
a release check.

## Handling the 3 GB image archive

The working archive is about 3.04 GB of high-resolution JPEGs plus 103 MB of
thumbnails (roughly 3.14 GB total). The images are ordinary Git binary files,
not Git LFS objects, so a clone also carries Git object data. Plan for headroom
beyond the working tree and avoid making duplicate copies.

- Do not copy `images/highres/` into `_site/`, `release/`, or a manuscript
  directory. The Pages builder and release bundle explicitly exclude it.
- Use `--limit`, `--ids`, `--tier`, or the fetcher's `--dry-run` when testing
  a change; do not run a full refresh just to exercise a code path.
- `make clean-partials` removes interrupted `.part` files without touching
  validated images.
- Back up `data/` and the image tree before a bulk upgrade. `--upgrade`
  replaces a file only after the replacement succeeds, but a disk-full event
  still needs free space for the temporary file.
- `python3 scripts/validate.py --hash` is the slow, complete integrity check.
  `make check` is the fast structural check used during normal work.
- `.cache/`, `_site/`, `release/`, and the root `output/` directory are ignored
  build artifacts; they can be deleted and regenerated.

## Public Pages artifact

```sh
python3 scripts/build_pages.py
python3 scripts/build_pages.py --check-size
python3 scripts/serve.py --root _site --port 8001

# optional: build into another directory and regenerate every preview
python3 scripts/build_pages.py --output /tmp/docxology-pages --force-display
```

The builder copies the viewer, `data/artworks.js` (rewritten),
`data/analysis.js`, `data/stats.json`, `images/thumbs/`, license and citation
files, `docs/README.md` when present, and rendered manuscript PDF/HTML. It
generates `images/display/<id>.jpg` with a maximum long edge of 1440 px and
does **not** copy `images/highres/`. The payload keeps original dimensions but
points `highres.file` at the display image, adds `fullres_url` to the raw
GitHub path, and sets `public_preview`.

The deployment workflow is `.github/workflows/pages.yml`; it runs on pushes to
`main` and manual dispatches, with the Pages permissions and environment
required by GitHub. The expected public viewer is
<https://docxology.github.io/docxology-art/>. See [`PUBLISHING.md`](PUBLISHING.md)
for the release sequence and verification checklist.

## Manuscript and figures

```sh
make figures
```

This writes the embedding map, timeline, and resolution figures declared in
`docs/manuscript/figures/figure_registry.json`. Render the manuscript with
Pandoc and XeLaTeX following the exact procedure in
[`manuscript/README.md`](manuscript/README.md); the template writes its project
`output/` tree. Stage the combined PDF at
`docs/manuscript/output/pdf/docxology-art_combined.pdf` and the HTML build at
`docs/manuscript/output/web/index.html` for the Pages builder and release
bundle. Rendering is a separate step from `make all`; the manuscript consumes
the archive data and figures but does not modify them.

## Validation commands

| Command | Checks |
| --- | --- |
| `make check` | Metadata identity/order, collections, manifest completeness, image dimensions/bytes/format, stats, site payload, analysis coverage. |
| `python3 scripts/validate.py --hash` | The same checks plus every SHA-256 in the image manifest; slower. |
| `python3 scripts/validate.py --skip-image-checks` | Metadata, manifest, license, and generated-payload checks without probing `images/`; used by the pull-request CI job on a sparse checkout. |
| `python3 scripts/validate.py --json` | Machine-readable summary and error list for CI. |
| `python3 scripts/validate.py --allow-incomplete` | Permits missing images for a deliberate partial preview; not for release. |
| `python3 scripts/fetch_images.py --verify` | Re-hashes and re-probes existing files without downloading. |
| `python3 scripts/sync_artworks.py --check` | Byte-stable metadata freshness against the current source. |
| `python3 scripts/build_site.py --check` | Byte-stable viewer data and stats freshness. |
| `python3 scripts/build_site.py --check --skip-image-checks` | The same byte comparison without probing the 3 GB image tree; used on pull requests. |
| `make test` | Pipeline unit tests (standard library). |
| `uv run --with numpy --with scikit-learn --with pillow python3 -m unittest tests.test_analysis -v` | Analysis-specific tests, including the optional dependencies. |
| `uv run --with-requirements requirements-analysis.txt python3 -m unittest tests.test_build_manuscript_figures -v` | Manuscript figure input-validation tests, including matplotlib. |
| `python3 scripts/build_pages.py --check-size` | Public artifact size budget without deploying. |

Pull requests run `validate.py --skip-image-checks` and
`build_site.py --check --skip-image-checks` in
`.github/workflows/tests.yml`. `sync_artworks.py --check` fetches the upstream
public export and therefore remains a post-merge/manual check; the Pages
workflow still runs the full image-probing validator before deploying.
