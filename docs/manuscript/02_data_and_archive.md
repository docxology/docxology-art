# Data and Archive {#sec:data}

## Source and scope

The archive contains every work in the public `docxology/docxology` artwork
export snapshot dated 2026-10-06: 943 pen-and-ink works dated 2009–2026. The
export supplies `data/artworks.json` and the curated table
`pages/ART_COLLECTIONS.md`; the sync stage copies the first and records the
SHA-256 of the second. Records remain in the export's newest-first order.
Flickr remains the authoritative source for each work's identity, original
page, license, and remote size map [@flickr2026services].

The unit of observation is one Flickr photo record. Inclusion is exhaustive
with respect to the export: no work is dropped for style, quality, resolution,
or license. Three works lack a rendition larger than 640 pixels, and they
remain in the archive with their actual tier recorded. The archive is a
derived artifact. It does not replace the original Flickr records, and it does
not claim to be a catalogue raisonné.

## Metadata

Each master record preserves the source fields `id`, `title`, `desc`, `tags`,
`date`, `date_upload`, `views`, `media`, `flickr_url`, `license`,
`license_name`, `license_url`, and the untouched `sizes` map. The sync stage
adds `slug`, `year`, `decade`, `month`, `tag_count`, `highres`, `thumb`, and
`collections`. Descriptions are converted from Flickr markup to plain text;
tags are kept as published. Year and month use the date taken when present and
otherwise fall back to the upload date.

Six curated collections organize 398 memberships across the 943 works:
Neuroscience & Molecular Biology (111 works), Americana & Seals (139), Sacred
Geometry & Kabbalistic Triangles (63), Collective Behavior & Ants (46),
Lettering & Verse (31), and Active Inference (8). A work joins a collection
when any normalized Flickr tag appears in the collection's tag list, or when a
configured keyword phrase occurs in the title; matching is case-insensitive.
Collections may overlap, so the counts are not a partition of the archive. The
archive contains 2,090 distinct tags. The most frequent tags are `drawing`
(909 works), `ink` (907), `draw` (897), and `art` (881).

The collection definitions, membership, and the SHA-256 of the source
collection file live in `data/collections.json`. A curation change therefore
changes a recorded hash instead of silently rewriting the archive's history.

## Images and renditions

The archive selects the largest Flickr-generated rendition up to 4096 pixels
on the long edge, in this order: X-Large 4K, X-Large 3K, Large 2048, Large
1600, Large, and the original-size fallback. There is no upscaling. The
fetched image is probed for format, dimensions, byte count, and SHA-256 before
it enters `data/image-manifest.json`; a failed probe is a fetch failure, not a
silent substitution. The manifest reports `complete: true`, 943 images, and an
empty failure list.

The resulting distribution is uneven because it follows Flickr's available
renditions [@fig:resolution]. In total, 867 works are archived at X-Large 4K,
20 at X-Large 3K, 33 at Large 2048, nine at Large 1600, 11 at Large, and three
at Medium 640. The 640-pixel works are retained rather than upscaled: the
manifest records the tier actually served, which is Flickr's Medium rendition
for these three files. In total, 940 of the 943 renditions have a long edge of
at least 1024 pixels. The high-resolution tree occupies 3,043,445,671 bytes
(3.04 GB), and the thumbnails occupy 102,670,149 bytes (103 MB). Thumbnails
are generated locally from the high-resolution file for 937 works and taken
from Flickr's Medium 640 rendition for six.

The manifest also records orientation from the probed dimensions: 566
landscape, 329 portrait, and 48 square works. These labels describe the image
rectangle, not the composition.

## Temporal coverage

Upload years span 2009–2026 with substantial gaps [@fig:timeline]. The record
peaks at 186 works in 2017, followed by 145 in 2018 and 158 in 2019. No works
carry 2011, 2024, or 2025 upload dates, and 2026 contains one work. These are
upload dates, not creation dates. A drawing made earlier can appear later in
the photostream, and a year with no uploads is not a year without work.

## Duplicate review

The archive computes a 64-bit average hash from an 8×8 grayscale thumbnail and
compares every pair by Hamming distance. One near-duplicate pair stands out:
`49465092626` and `55349041831` have distance 0 and cosine similarity 0.9998.
The audit also lists lower-confidence candidates at distances 1–4. Those are
review suggestions, not confirmed duplicates and not grounds for deletion.

## File inventory

[@tbl:inventory] summarizes the files a reader needs in order to reuse or
verify the release.

| Path | Role | Scale in version 1.0.0 |
|---|---|---|
| `data/artworks.json` | Master metadata records | 943 works |
| `data/artworks-index.json` | Compact navigation index | 943 works |
| `data/collections.json` | Collection definitions and membership | 6 collections, 398 memberships |
| `data/flickr-downloads.json` | Current per-work rendition links | 943 works |
| `data/image-manifest.json` | Dimensions, bytes, SHA-256, and tier | 943 images |
| `data/analysis.js` | Embeddings, projections, clusters, neighbours, metrics | 943 works |
| `data/stats.json` | Descriptive statistics and viewer distributions | 943 works |
| `data/artworks.js` | Viewer data bundle | 943 works |
| `images/highres/` | Archived high-resolution renditions | 943 JPEG files |
| `images/thumbs/` | 640-pixel grid previews | 943 JPEG files |

: File inventory for version 1.0.0. `data/artworks.json` is the master record set; the other JSON and JavaScript files are derived, and the two image trees hold the local renditions. {#tbl:inventory}

The resolution tiers are repeated as a compact table for readers who need the
counts without reading the figure [@tbl:tiers].

| Rendition tier | Long edge (pixels) | Works |
|---|---:|---:|
| X-Large 4K | 4096 | 867 |
| X-Large 3K | 3072 | 20 |
| Large 2048 | 2048 | 33 |
| Large 1600 | 1600 | 9 |
| Large | 1024 | 11 |
| Medium 640 | 640 | 3 |
| **Total** | — | **943** |

: High-resolution rendition tiers recorded in `data/image-manifest.json`, ordered from largest to smallest. The long-edge values are the nominal tier labels; the manifest's probed dimensions are authoritative for each file. {#tbl:tiers}

![High-resolution rendition tier for the 943 archived works, ordered from largest to smallest. Counts are the tier values recorded in `data/image-manifest.json`: 867 X-Large 4K, 20 X-Large 3K, 33 Large 2048, nine Large 1600, 11 Large, and three Medium 640. The rendered figure labels each bar with its count and share; the 4K tier accounts for 91.9% of works, and 920 works (97.6%) are at least 2048 pixels on the long edge.](figures/resolution.png){#fig:resolution width=78% fig-alt="Horizontal bar chart of the six archived rendition tiers. X-Large 4K has 867 works, X-Large 3K has 20, Large 2048 has 33, Large 1600 has 9, Large has 11, and Medium 640 has 3. Each bar is labelled with its count and percentage; the 4K bar dominates the chart."}

![Works per upload year, 2009–2026. Bars show annual counts from the 943 records; the red line is the cumulative total, which reaches 943 in 2026. The peak is 186 works in 2017. Zero-height years are years without an upload in this export, not missing data. Upload dates are not creation dates.](figures/timeline.png){#fig:timeline width=82% fig-alt="Bar chart of works per upload year from 2009 to 2026 with a cumulative line. Counts are 26, 3, 0, 25, 4, 50, 75, 103, 186, 145, 158, 121, 24, 19, 3, 0, 0, and 1; the cumulative line rises to 943. The peak year is 2017 with 186 works."}
