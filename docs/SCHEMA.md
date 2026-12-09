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
| Visual analysis | `scripts/analyze_images.py` | `data/analysis.js` |
| Site | `scripts/build_site.py` | `data/artworks.js`, `data/stats.json` |

`scripts/validate.py` reads every output and fails on any missing, duplicate,
stale, or unreadable entry.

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
      "count": 84,
      "member_ids": ["55349041831"]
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
  "points": {
    "55349041831": {"x": -0.11, "y": 0.28, "z": 0.02, "px": 0.51, "py": 0.14, "cluster": 2}
  },
  "clusters": [
    {"id": 2, "label": "Americana & Seals · lettering · letters", "tags": ["lettering"], "size": 110, "representative": "55349041831", "center": [0.1, -0.2, 0.3], "pca_center": [0.4, 0.1], "collections": [{"slug": "americana-seals", "count": 15}], "color": "#c65f3a"}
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
    "55349041831": {"brightness": 0.86, "contrast": 0.11, "saturation": 0.04, "ink": 0.004, "edge": 0.04, "palette": ["#cbcecc"], "hash": "f7a7c193af0f0103"}
  },
  "aggregates": {
    "timeline": [{"year": 2009, "count": 26, "views": 45806, "cumulative": 26}],
    "tiers": {"X-Large 4K": 867}
  }
};
```

`points` is keyed by artwork id and contains the t-SNE coordinates (`x`, `y`),
the first three PCA components (`z` is the third; `px`/`py` are the 2D PCA
projection), and the k-means cluster id. `neighbors` is the exact top-12 cosine
list in the original 768-d FeaturePrint space. `metrics` is keyed by artwork id;
`palette` has up to six CSS hex colours and `hash` is a 16-character average
hash. `duplicates` is review evidence only. `aggregates` feeds the dashboard
and is recomputed from the same inputs.

The analysis is optional at runtime: if `data/analysis.js` is absent, the map
and dashboard show a build notice while the gallery and descriptive statistics
continue to work. `scripts/validate.py` requires the file in a complete archive.

## `data/stats.json`

```json
{
  "schema_version": "docxology-art.stats.v1",
  "generated_at": "2026-12-09T00:00:00Z",
  "count": 943,
  "image_count": 943,
  "years": {"min": 2009, "max": 2026},
  "decades": [{"label": "2000s", "count": 4}],
  "collections": [{"slug": "active-inference", "title": "Active Inference", "count": 84}],
  "top_tags": [{"tag": "drawing", "count": 909}],
  "orientations": {"landscape": 700, "portrait": 200, "square": 43},
  "tag_count": 2090,
  "license_counts": [{"name": "CC BY-NC 2.0", "count": 942}],
  "totals": {"highres_bytes": 1, "thumb_bytes": 1, "all_bytes": 2}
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
