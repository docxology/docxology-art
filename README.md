# docxology-art

Private, local-first archive of Daniel Ari Friedman's Flickr artwork: enriched
metadata, Flickr's high-resolution renditions, and a dependency-free viewer for
browsing the whole collection offline.

This repository is intentionally **only** the art archive:

- `data/` — the indexed metadata (943 works), curated collection membership,
  per-image dimensions/hashes, statistics, and the viewer data bundle.
- `images/highres/` — one high-resolution JPEG per work (4K when Flickr
  provides it, otherwise the best 3K/2K/1K rendition).
- `images/thumbs/` — 640px grid previews so the viewer stays fast.
- `index.html`, `style.css`, `app.js` — the local gallery.
- `scripts/` — reproducible sync, download, build, validation, and serving.

The public source of truth remains
[docxology/docxology](https://github.com/docxology/docxology); this private
repository is the high-resolution working archive and offline browser.

## Quick start

```sh
make sync     # refresh metadata from the public repository
make resolve  # resolve current Flickr download links (stale size secrets)
make fetch    # download missing high-res images + local thumbnails (resumable)
make site     # rebuild data/artworks.js and data/stats.json
make check    # validate metadata, files, hashes, stats, and site bundle
make serve    # http://127.0.0.1:8000
```

`make fetch WORKERS=8` controls download concurrency; the default one-request-
per-second spacing is deliberate because Flickr throttles generated renditions.
The fetch stage is resumable: rerunning it skips verified files and retries only
missing or failed ones. `make test` runs the standard-library unit tests.

The viewer also works when `index.html` is opened directly from disk, because
the data is loaded as a script global rather than fetched over HTTP. Serving it
is still recommended for correct MIME types and browser caching behavior.

## Viewer

- Responsive thumbnail grid with lazy-loaded local previews.
- Full-text search across titles, descriptions, tags, and collections.
- Filters for curated collection, decade, tag, and orientation; sorting by
  newest, oldest, title, views, or a fresh random order.
- Click any work for the local high-resolution image, full metadata, license,
  tags, collection links, and the original Flickr page.
- Deep links (`#/art/<id>`), browser back/forward, `Esc` to close, `←`/`→` to
  move through the filtered set, and `/` to focus search.
- Light/dark theme persisted locally, with `prefers-color-scheme` as the
  default.

## Archive policy

Flickr publishes several renditions. The default `4k` tier selects the largest
available size up to 4096px:

```
X-Large 4K → X-Large 3K → Large 2048 → Large 1600 → Large → Original
```

That keeps the archive around a few gigabytes while preserving materially more
detail than the 640px public gallery. Every record in `data/artworks.json` still
carries Flickr's complete `sizes` map, including 5K/6K and Original URLs. To
build a larger local tier:

```sh
python3 scripts/fetch_images.py --tier 6k --workers 6
```

The manifest records the tier actually used per work, so fallbacks are visible
rather than silent. The downloader also falls back to the next candidate when
Flickr returns 404/403/410 for a generated size.

Current archive (2026-12-09): **867 works at 4K**, 20 at 3K, 33 at 2048, 9 at
1600, 11 at 1024, and 3 old uploads that only expose 640px. The image payload is
about **3.04 GB** of high-resolution files plus **103 MB** of local thumbnails;
the viewer reports 2.9 GiB using binary units.

Flickr's per-size secrets in an old export eventually go stale, so the static
CDN answers `410 Gone` or `429` for generated sizes. `make resolve` reads each
public photo's `/sizes/<size>/` page, extracts the current
`photo_download.gne` link, and writes `data/flickr-downloads.json`; the fetcher
prefers those fresh download URLs. The resolver is resumable and throttled
(one HTML request per second by default). The download endpoint is also
throttled, honors `Retry-After`, and pauses all workers on a 429 rather than
silently downgrading to a smaller tier. `--upgrade` re-downloads entries whose
recorded tier is below the best candidate currently available, replacing the
file only after the better download succeeds. A complete lower-tier archive can
therefore be built first and upgraded later if a limit clears.

## Data contract

See [docs/SCHEMA.md](docs/SCHEMA.md) for exact JSON shapes and ownership:

| Stage | Script | Outputs |
| --- | --- | --- |
| Metadata | `scripts/sync_artworks.py` | `data/artworks.json`, `data/artworks-index.json`, `data/collections.json` |
| Images | `scripts/fetch_images.py` | `data/image-manifest.json`, `images/highres/*.jpg`, `images/thumbs/*.jpg` |
| Site | `scripts/build_site.py` | `data/artworks.js`, `data/stats.json` |
| Validation | `scripts/validate.py` | nonzero exit on any stale or missing artifact |

Metadata enrichment adds stable `slug`, `year`, `decade`, `month`, `tag_count`,
local `highres` and `thumb` objects, and curated `collections` to every source
record while preserving Flickr's original fields. Collection matching follows
the public repository's `pages/ART_COLLECTIONS.md` table: normalized tag
intersection or a case-insensitive title-keyword match.

## Refresh workflow

```sh
# 1. Pull the latest public export (local sibling checkout by default).
python3 scripts/sync_artworks.py

# 2. Download only new or missing images; failures are recorded, not hidden.
python3 scripts/fetch_images.py --workers 8

# 3. Rebuild and validate the viewer.
python3 scripts/build_site.py
python3 scripts/validate.py --hash
```

`scripts/sync_artworks.py --check` and `scripts/build_site.py --check` are
byte-stable freshness gates suitable for CI. Network fetches are explicit
steps; nothing in the viewer or build requires a Flickr API key.

## Provenance and licenses

Artwork metadata and high-resolution images are sourced from Daniel Ari
Friedman's public Flickr photostream (`43693624@N07`), mirrored through the
public docxology export. Images are Creative Commons
Attribution-NonCommercial: 942 works under CC BY-NC 2.0 and 1 under CC BY-NC
4.0, with the exact license stored per record. See
[LICENSE-IMAGES.md](LICENSE-IMAGES.md). Repository code and metadata are under
[LICENSE](LICENSE).

This is a private repository; do not publish the image archive without checking
the per-work license and the owner's intent.
