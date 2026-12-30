# Provenance, licensing, and citation

This page records what the archive contains, where it came from, what was
computed locally, and how the published record should be cited. The archive is
a derived, local-first artifact; it does not replace the original Flickr
records or the public export.

## Source and chain of custody

- **Creator:** Daniel Ari Friedman.
- **Original photostream:** Flickr NSID [`43693624@N07`](https://www.flickr.com/photos/43693624@N07).
- **Public metadata export:** [`docxology/docxology`](https://github.com/docxology/docxology),
  using `data/artworks.json` and the curated table `pages/ART_COLLECTIONS.md`.
- **Archive repository:** [`docxology/docxology-art`](https://github.com/docxology/docxology-art).

`scripts/sync_artworks.py` prefers a sibling checkout of the public repository
when one exists and otherwise reads the raw GitHub files. It records the source
repository, source paths, source count, and the source's `generated_at` value
as `source_generated_at` in `data/artworks.json`. `data/collections.json` stores
the SHA-256 of the exact `ART_COLLECTIONS.md` bytes used, so a curation change
is reviewable.

The sync produced 943 works dated 2009–2026. The source order — newest upload
first — is retained. Flickr remains the authoritative source for each work's
identity, original page, license, and remote size map.

## Metadata transformations

The sync copies each source record and preserves its original fields, including
`id`, `title`, `desc`, `tags`, dates, `views`, `media`, `flickr_url`, license
fields, and the complete `sizes` map. It then adds archive fields:

| Added field | Meaning |
| --- | --- |
| `slug` | ASCII, lowercase, hyphenated title slug; empty for untitled works. |
| `year`, `decade`, `month` | Date-taken year, with upload date as the fallback; the month is `YYYY-MM`. |
| `tag_count` | Number of source tags. |
| `highres` | Selected local high-resolution tier, source URL, and relative file path. |
| `thumb` | 640 px grid preview tier, source URL, and relative file path. |
| `collections` | Curated collection slugs and titles matched for this work. |

Descriptions are converted from Flickr markup to plain text. Tags are kept as
published; collection matching normalizes tag whitespace and case, and also
tests collection title keywords against the title. The result is one master
file, `data/artworks.json`; a compact navigation index,
`data/artworks-index.json`; and the collection definitions and membership in
`data/collections.json`.

The archive currently has 6 curated collections, 2,090 distinct tags, and 943
works. `data/artworks.js` and `data/stats.json` are derived viewer artifacts,
not independent sources.

## Resolution policy

Flickr publishes several renditions per photo. The default `4k` policy takes
the largest available generated size up to 4096 px, in this order:

```
X-Large 4K → X-Large 3K → Large 2048 → Large 1600 → Large → Original
```

There is no upscaling. If Flickr does not expose a generated size, the fetcher
falls back through the next labels; a few old uploads expose only 640 px. The
manifest records the actual tier per work, so a fallback is visible rather than
silent. The current distribution is:

| Tier | Works |
| --- | ---: |
| X-Large 4K | 867 |
| X-Large 3K | 20 |
| Large 2048 | 33 |
| Large 1600 | 9 |
| Large (1024) | 11 |
| Medium 640 | 3 |

That is about 3.04 GB of high-resolution files and 103 MB of thumbnails. The
viewer reports 2.9 GiB using binary units.

Flickr's static size URLs carry per-size secrets that eventually go stale,
usually answering `410 Gone` or `429`. `scripts/resolve_flickr_downloads.py`
reads each public photo's `/sizes/<size>/` page and records the current
`photo_download.gne` URL. `fetch_images.py --resolved` prefers that URL, then
falls back to the static candidates. `--upgrade` replaces a lower-tier file
only after a better candidate has downloaded and probed successfully. The
manifest's probed width and height are authoritative, not the advisory values
in `flickr-downloads.json`.

## Apple Vision embeddings

The visual analysis is local. `scripts/analyze_images.py` invokes
`scripts/vision_embed.swift`, which:

- decodes a maximum 1024 px thumbnail of each high-resolution image with
  `kCGImageSourceThumbnailMaxPixelSize`;
- uses `VNGenerateImageFeaturePrintRequest` revision 2 with `scaleFit`;
- returns a 768-dimensional Float32 FeaturePrint vector per work;
- runs entirely on the machine through Apple Vision.

Python normalizes every vector to unit length, rejects non-finite or zero
vectors, and uses cosine similarity. No model is downloaded, no API key is
used, and no image or embedding is sent to a cloud service.

The embedding cache is `.cache/embeddings.f32` plus
`.cache/embeddings.meta.json`. Its signature records the artwork count and each
image's size and mtime; a matching cache is reused, and
`--force-embeddings` rebuilds it. From the normalized matrix the analysis
computes:

- PCA scores, a PCA 2D/3D view, and a t-SNE 2D map (perplexity 30, PCA init,
  seed 42);
- k-means clusters (k=12, `n_init=20`, seed 42) on 64 PCA components, labelled
  by distinctive collection/tag evidence;
- exact top-12 cosine neighbours in the original 768-dimensional space;
- brightness, contrast, saturation, ink coverage, edge density, a six-colour
  median-cut palette, and a 64-bit average hash from each local thumbnail.

The t-SNE and PCA coordinates are robust-scaled navigation aids, not metric
distances. The nearest-neighbour scores and the original embedding space are
the similarity evidence. See [`ANALYSIS.md`](ANALYSIS.md) for the full method
and limitations.

## Hashes and duplicate evidence

Two different hashes serve two different purposes:

- **SHA-256** is recorded for every high-resolution image and thumbnail in
  `data/image-manifest.json`. `scripts/validate.py --hash` recomputes them and
  fails on any mismatch. This is file-integrity evidence.
- **Average hash (aHash)** is a 64-bit perceptual hash computed from an 8×8
  grayscale thumbnail. It is used only to propose near-duplicate review
  candidates.

The duplicate review rule compares average-hash Hamming distance and embedding
similarity. Pairs at distance at most 5 are listed; groups unite members at
distance at most 3 and require a mean cosine similarity of at least 0.93.
These are review suggestions, not deletions.

The archive currently reports one near-duplicate group (one pair that passes
the embedding floor):

| A | B | Hash distance | Cosine |
| --- | --- | ---: | ---: |
| `49465092626` | `55349041831` | 0 | 0.9998 |

## Licensing

The artwork images are CC BY-NC, with the exact license stored per record:

- **942 works:** [CC BY-NC 2.0](https://creativecommons.org/licenses/by-nc/2.0/)
- **1 work:** [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)

The repository code, metadata, and site are licensed under
[`LICENSE`](../LICENSE) (CC BY-NC 4.0). The image licenses are separate: reuse
of an image follows the per-work license, not the repository license. The
archive does not relicense any image. Attribution belongs to Daniel Ari
Friedman, with the original Flickr source linked from each record; see
[`LICENSE-IMAGES.md`](../LICENSE-IMAGES.md).

The public Pages artifact contains thumbnails and 1440 px display previews, not
the high-resolution tree. It does not change the license of either.

## Privacy and network boundary

The archive is local-first:

- Metadata sync, Flickr link resolution, and image fetch are the only pipeline
  network calls. They contact the public export and Flickr.
- Vision embedding, projections, clusters, metrics, and duplicate detection run
  on the local machine. Images never leave it.
- The viewer has no analytics, trackers, external fonts, external scripts, or
  embedded third-party images. Its data is loaded as local script globals;
  full-resolution links are explicit outbound links.
- Publication is explicit. Building `_site/` and the release bundle is local.
  Uploading to Zenodo requires a deliberate `scripts/publish_zenodo.py` run
  with a `ZENODO_TOKEN` supplied through the environment; the token is never
  printed or stored in the repository.

## DOI roles and citation

Zenodo distinguishes a stable concept DOI from an immutable version DOI:

| Role | DOI | Meaning |
| --- | --- | --- |
| Concept | [`10.5281/zenodo.25024929`](https://doi.org/10.5281/zenodo.25024929) | Stable citation identifier; resolves to the latest version. |
| Version | [`10.5281/zenodo.25024930`](https://doi.org/10.5281/zenodo.25024930) | Immutable record for version `1.0.0`. |
| Record | <https://zenodo.org/records/25024930> | Version record URL. |

As of 2026-12-09 the deposit is **published** and both DOIs resolve to the
public version `1.0.0` record. The manuscript's publication metadata and
`CITATION.cff` use the concept DOI for the citation and record the version DOI
for the exact deposit. The expected public site is
<https://docxology.github.io/docxology-art/>.

The published v1.0.0 record also contains
`docxology-art-v1.0.0-thumbnails.zip` (102,000,624 bytes; SHA-256
`1021e61e5f48edd9bdb07780fb90448bf028cf4fbb1612ea5a5a567d0dcdc139`), a ZIP of
the 943 local thumbnails. It is a supplemental artifact produced outside any
committed script. The release builder generates a local manifest called
`RELEASE_MANIFEST.json` in the ignored release directory. That manifest
excludes the supplemental archive. Future release bundles exclude thumbnails. See
[`PUBLISHING.md`](PUBLISHING.md).

Suggested citation for the archive:

> Friedman, D. A. (2026). *A Local-First Visual Archive of Pen-and-Ink Science
> Art: Metadata, High-Resolution Renditions, and On-Device Embedding Analysis*.
> Zenodo. <https://doi.org/10.5281/zenodo.25024929>

Use the version DOI above when an immutable `1.0.0` reference is required. The
manuscript PDF is
[`docs/manuscript/output/pdf/docxology-art_combined.pdf`](manuscript/output/pdf/docxology-art_combined.pdf);
release details are in [`PUBLISHING.md`](PUBLISHING.md).

## Provenance limits

- Metadata is as exported and transformed; it is not an independent
  re-cataloguing of the physical works.
- Resolution tiers describe what Flickr made available and what was
  downloaded, not an original capture resolution.
- Visual clusters, labels, projections, and nearest neighbours are
  computational descriptions. They are not art-historical classifications.
- Near-duplicate candidates require human review and do not imply deletion or
  deduplication.
- The archive preserves the source license and attribution fields; downstream
  reuse must check the per-work license.
