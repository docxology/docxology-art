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
at Medium 640. These labels describe the rendition Flickr served. A file
can be smaller than its nominal tier. Taking the larger of the two measured
dimensions in each manifest entry gives 933 files with a long edge of at
least 1024 pixels. The high-resolution tree occupies 3,043,445,671 bytes
(3.04 GB), and the thumbnails occupy 102,670,149 bytes (103 MB). Thumbnails
are generated locally from the high-resolution file for 937 works and taken
from Flickr's Medium 640 rendition for six.

The manifest also records orientation from the probed dimensions: 566
landscape, 329 portrait, and 48 square works. These labels describe the image
rectangle, not the composition.

## Temporal coverage

Each record in this export has a date taken. Its year supplies the
`year` field used in [@fig:timeline]. The series spans 2009–2026 and
peaks at 186 records in 2017, followed by 145 in 2018 and 158 in 2019.
The upload year differs for 11 records. Grouping by `date_upload`
instead gives 187 uploads in 2017. Neither field establishes the date
when the artist made the drawing.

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
| `images/thumbs/` | Grid previews up to 640 pixels | 943 JPEG files |

: File inventory for version 1.0.0. `data/artworks.json` is the master record set; the other JSON and JavaScript files are derived, and the two image trees hold the local renditions. {#tbl:inventory}

The resolution tiers are repeated as a compact table for readers who need the
counts without reading the figure [@tbl:tiers].

| Rendition tier | Nominal long edge (pixels) | Works |
|---|---:|---:|
| X-Large 4K | 4096 | 867 |
| X-Large 3K | 3072 | 20 |
| Large 2048 | 2048 | 33 |
| Large 1600 | 1600 | 9 |
| Large | 1024 | 11 |
| Medium 640 | 640 | 3 |
| **Total** | — | **943** |

: High-resolution rendition tiers recorded in `data/image-manifest.json`, ordered from largest to smallest. The long-edge values are the nominal tier labels; the manifest's probed dimensions are authoritative for each file. {#tbl:tiers}

![Flickr rendition tiers for 943 files. The 867 works in X-Large 4K account for 91.9% of the archive. The bars group files by tier name. To measure their actual long edges, use the width and height fields in data/image-manifest.json.](figures/resolution.png){#fig:resolution width=78% fig-alt="Horizontal bar chart of the six archived rendition tiers. X-Large 4K has 867 works, X-Large 3K has 20, Large 2048 has 33, Large 1600 has 9, Large has 11, and Medium 640 has 3. Each bar is labelled with its count and percentage; the 4K bar dominates the chart."}

![Records by Flickr date taken, 2009–2026. Bars show annual counts for 943 photos. The red line shows the cumulative count. The peak is 186 in 2017. A zero bar means no records in this export for that year. Source data come from data/artworks.js and data/stats.json.](figures/timeline.png){#fig:timeline width=82% fig-alt="Bar chart of records by year taken from 2009 to 2026 with a cumulative line. Counts are 26, 3, 0, 25, 4, 50, 75, 103, 186, 145, 158, 121, 24, 19, 3, 0, 0, and 1. The cumulative line rises to 943. The peak year is 2017 with 186 works."}
