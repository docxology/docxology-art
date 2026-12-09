# Visual analysis

This document describes the optional visual-analysis layer in
[`data/analysis.js`](../data/analysis.js): how the embeddings are produced,
how the maps and clusters are derived, how the image metrics and duplicate
candidates are computed, and what the results do **not** establish. The data
contract is in [`SCHEMA.md`](SCHEMA.md); the release process is in
[`PUBLISHING.md`](PUBLISHING.md).

The analysis is local and optional. `make analyze` runs
[`scripts/analyze_images.py`](../scripts/analyze_images.py), which invokes
[`scripts/vision_embed.swift`](../scripts/vision_embed.swift) on the local
machine. No model is downloaded, no API key is used, and no image leaves the
machine. The viewer remains plain HTML/CSS/JavaScript; the analysis-only Python
dependencies are `numpy`, `scikit-learn`, and `pillow`.

## Inputs

The analysis reads:

- `data/artworks.json` for artwork ids, tags, collections, views, years, and
  months;
- `data/image-manifest.json` for the high-resolution image path, dimensions,
  bytes, and tier;
- the high-resolution JPEGs under `images/highres/`;
- the 640 px thumbnails under `images/thumbs/` for the image metrics.

Records are processed in `data/artworks.json` order, which is newest upload
first. A record with no manifest entry falls back to
`images/highres/<id>.jpg`; a missing high-resolution file is a hard error, not
a silent skip.

## Embedding model

Each high-resolution JPEG is decoded into an aspect-preserving thumbnail with a
maximum long edge of **1024 px** (`kCGImageSourceThumbnailMaxPixelSize = 1024`,
`kCGImageSourceCreateThumbnailWithTransform = true`). That thumbnail is passed
to Apple Vision's `VNGenerateImageFeaturePrintRequest` with
`imageCropAndScaleOption = .scaleFit`, producing a **768-dimensional Float32**
feature vector.

The Swift helper reports the model name, the Vision `currentRevision` (revision
**2** in the current archive), the dimension actually returned, and the crop
policy in its run metadata; `data/analysis.js` records the name, revision,
dimensions, normalization, and metric. The script asserts the returned
dimension is 768 and that every row has the same length; it does not silently
accept a different model size.

In Python the matrix is checked for non-finite values and zero vectors, then
each row is divided by its L2 norm:

```text
v_i = v_i / ||v_i||_2
```

All later cosine similarities are dot products of these unit vectors. The
normalization happens after the Vision call, so the raw FeaturePrint payload is
not itself assumed to be unit length.

## PCA

The normalized matrix is centered by subtracting the mean vector, then
decomposed with an economy SVD:

```text
X_centered = U S V^T
scores = U S
```

The retained PCA scores are the first
`min(128, available_components)` components, where `available_components` is
`min(n, 768)`. For the full 943-work archive this is 128 components. PCA
scores are **not** whitened.

Two display projections are derived from those scores:

| Field | Components | Scaling |
| --- | --- | --- |
| `px`, `py` | first two PCA scores | one shared 0.5th–99.5th percentile span for both axes |
| `z` | third PCA score | its own 0.5th–99.5th percentile span |

Robust scaling maps the bulk of each distribution into roughly `[-1, 1]` and
clips at `[-1.15, 1.15]`, so a few extreme works cannot collapse every other
point into the center. The clipping and the percentile choice are display
decisions; see [Coordinates are navigation aids](#coordinates-are-navigation-aids).

PCA signs are arbitrary (an SVD can return `U` or `-U`). Do not interpret the
positive or negative direction of a component as a semantic axis.

## t-SNE

The 2D t-SNE projection uses the first 50 PCA scores, not the raw 768-d
vectors. The configured parameters are:

| Parameter | Value |
| --- | --- |
| Components | 2 |
| Perplexity | 30 (requested) |
| Initialization | PCA |
| Learning rate | `auto` |
| Iterations | 1000 |
| Random seed | 42 |

The effective perplexity is
`min(requested, max(5, (n - 1) / 3))`. For 943 works it is 30. The
`projection.tsne.perplexity` field records the **requested** value; a small
`--limit` run can therefore use a lower effective perplexity than the field
states.

The t-SNE output is robust-scaled with the same global 0.5th–99.5th percentile
transform used for PCA 2D. The output is a visualization of local neighborhood
structure, not a distance-preserving embedding.

## k-means clusters

Clusters are fit on the first 64 PCA scores with scikit-learn `KMeans`:

| Parameter | Value |
| --- | --- |
| `n_clusters` | 12 (clamped to `max(2, min(k, n - 1))`) |
| `n_init` | 20 |
| `random_state` | 42 |

Cluster ids are remapped after fitting so that id `0` is the largest cluster,
id `1` the next largest, and so on; ties keep the original scikit-learn id
order. The `clusters` array is in that display order.

Each cluster record contains:

- `size` and `representative`: the representative is the member with the
  highest cosine similarity to the normalized mean of the cluster's **768-d**
  embeddings, not to the PCA centroid;
- `tags`: up to four distinctive Flickr tags. A tag is eligible when it is not
  in the generic-tag stop list, occurs in at least `max(3, 8% of the cluster)`
  members, has lift `(local share) / (global share) > 1.40`, and ranks among the
  top four by lift, then count, then tag;
- `collection`: the most common curated collection with at least
  `max(3, 12% of the cluster)` members, if any;
- `collections`: up to four collection counts;
- `label`: the dominant collection title plus the first two distinctive tags,
  otherwise the first three tags, otherwise `Cluster N`. Duplicate labels get a
  `#1`, `#2`, … suffix;
- `color`: one of twelve fixed palette colours;
- `center`: mean `x` and `y` of the cluster's t-SNE points, plus the mean `z`
  of the third PCA score (the third element is not a t-SNE coordinate);
- `pca_center`: mean `px` and `py` of the cluster's PCA-2D points.

Labels are editorial summaries of a geometric partition. They are not
ground-truth categories, and a work can be visually similar to a cluster
without sharing its label.

## Neighbours, closest pairs, and outliers

Nearest neighbours are computed exactly in the original normalized 768-d
FeaturePrint space:

- each point is compared with every other point by cosine similarity
  (dot product);
- the **top 12** neighbours are kept per work, sorted by descending score, with
  artwork id as the tie-breaker;
- scores are rounded to four decimals in the published file.

A similarity tie at the 12th position can select an arbitrary member of the
tied set because the candidate set is built with `argpartition`. The
`closest_pairs` list is the 24 highest-scoring unique pairs across the corpus,
also rounded to four decimals.

`outliers` lists the 12 works with the largest isolation, where isolation is
`1 - max(cosine similarity to any other work)`. Outliers are visually unusual
**relative to this corpus**, not bad or incorrect works.

## Image metrics

Metrics are computed from the local 640 px thumbnail when available, falling
back to `images/thumbs/<id>.jpg`. They describe the thumbnail, not the
high-resolution original.

| Field | Computation |
| --- | --- |
| `brightness` | mean Rec. 709 luma of an RGB resize to 128×128, in `[0, 1]` |
| `contrast` | standard deviation of that luma |
| `saturation` | mean of `max(R,G,B) - min(R,G,B)` per pixel, in `[0, 1]` |
| `ink` | fraction of luma pixels below `0.32` |
| `edge` | mean absolute horizontal and vertical luma gradient, averaged over the two directions |
| `palette` | six-colour median-cut palette from a 96×96 resize, ranked by pixel count, lowercase `#rrggbb`, padded by repeating the last colour if quantization returns fewer |
| `hash` | 64-bit average hash from an 8×8 grayscale resize, thresholded at its mean and written as 16 lowercase hexadecimal characters |

The `0.32` ink threshold is a display heuristic for dark marks on light paper,
not a calibrated ink-density measurement. Brightness, contrast, saturation, and
edge are sRGB thumbnail statistics; no ICC profile or scanner calibration is
applied. The palette is quantized, so similar tones can map to the same hex
value across works.

If a thumbnail cannot be decoded, the work receives zero-valued metrics, a
white palette, the all-zero hash, and an `error` string. `scripts/validate.py`
still requires a palette and a well-formed 16-character hash, so a broken
thumbnail is visible but does not abort the entire analysis.

## Duplicate review rule

Near-duplicate detection is deliberately conservative and is **review evidence
only**. No work is deleted, merged, or hidden automatically.

Two signals are combined:

1. **Average-hash (aHash) distance** — Hamming distance between the 64-bit
   `hash` values. A pair at distance `<= 5` is emitted in `duplicates.pairs`,
   sorted by distance, then descending cosine score, then ids; the list is
   capped at 60.
2. **Embedding agreement** — cosine similarity of the 768-d unit vectors.

For groups, the rule is stricter:

- union-find joins every pair at hash distance `<= 3`;
- a group is kept only when its **mean pairwise cosine similarity is at least
  `0.93`**;
- `distance` is the minimum pair distance in the group, `score` is that mean,
  and groups are capped at 30.

`duplicates.threshold` records the pair distance threshold (`5`); it is not the
group threshold (`3`) and not the similarity floor (`0.93`). The current archive
has one group: `49465092626` and `55349041831` at hash distance `0`, cosine
similarity `0.9998`.

An average hash is a coarse perceptual hash. It is sensitive to cropping,
rotation, borders, and large colour/contrast changes, and a small Hamming
distance alone does not prove duplication. The similarity floor prevents a
hash collision between unrelated works from becoming a group.

## Dashboard aggregates

`aggregates` is recomputed from the same records, manifest, metrics, clusters,
and points:

- `timeline`: one entry per year from the first to the last year, including
  zero-count years, with count, parsed views, and cumulative count;
- `monthly`: counts for `YYYY-MM` months present in the metadata;
- `tag_counts`: top 40 tags by count, ties alphabetical;
- `tag_pairs`: top 30 co-occurring tag pairs;
- `orientation`: counts derived from manifest dimensions, falling back to
  record dimensions; `landscape`, `portrait`, `square`, or `unknown`;
- `tiers`: counts of the tier actually recorded in the image manifest,
  falling back to the record's high-res tier;
- `collections`: member counts by collection slug;
- `clusters`: id, label, and size for each cluster;
- `brightness_hist`, `ink_hist`, `size_hist`: fixed-bin histograms;
- `metrics_summary`: mean brightness, contrast, and ink, plus median and total
  high-resolution megabytes.

These are descriptive summaries. The dashboard does not run significance
tests, and counts are not weighted to any population beyond this archive.

## Cache fingerprint and regeneration

Embeddings are expensive, so the `Vision` results are cached in `.cache/`:

- `.cache/embeddings.f32` — row-major little-endian Float32, `count × 768`;
- `.cache/embeddings.meta.json` — the fingerprint;
- `.cache/embeddings.input.json` — the absolute-path input list for the Swift
  helper (local scratch, never published).

The fingerprint is:

```json
{"count": 943, "files": [{"id": "55349041831", "size": 1772757, "mtime_ns": 1700000000000000000}]}
```

The cache is reused only when all of the following hold:

- the output file exists and its byte size equals `count × 768 × 4`;
- `.meta.json` parses as JSON;
- its `count` and every `id`, `size`, and `mtime_ns` match the current inputs;
- the matrix can be read as exactly `count × 768` Float32 values.

Otherwise the Swift helper runs again. `--force-embeddings` bypasses the cache
unconditionally. The fingerprint does **not** hash image pixels, Vision model
revision, macOS version, or library versions: a file replaced with the same
size and modification time can reuse stale embeddings, and an OS-level Vision
revision change is invisible until the cache is forced. Force a rebuild after
changing images, upgrading macOS, or changing the model assumptions.

Regenerate the whole layer with:

```sh
make analyze
```

or directly, with explicit parameters:

```sh
uv run --with numpy --with scikit-learn --with pillow \
  python3 scripts/analyze_images.py \
  --artworks data/artworks.json \
  --manifest data/image-manifest.json \
  --output data/analysis.js \
  --clusters 12 \
  --neighbors 12 \
  --perplexity 30 \
  --seed 42
```

Useful options:

- `--limit N` analyzes only the first `N` records; the output `count` is then
  `N`, so it is suitable for experiments, not for a complete archive;
- `--force-embeddings` re-runs Vision even when the cache is valid;
- `--embeddings PATH` changes the cache location;
- `--clusters`, `--neighbors`, `--perplexity`, `--seed` change the analysis
  parameters.

The output is written through a temporary file plus `os.replace`, so a reader
never sees a partial `data/analysis.js`. `generated_at` is the run time; the file
is not byte-stable across runs even when the underlying data is unchanged.

After regeneration, rebuild the site data and validate:

```sh
make site
python3 scripts/validate.py
```

`scripts/validate.py` checks the analysis count against `data/artworks.json`,
point coverage and finite coordinates, cluster ids/sizes/representatives,
top-12 neighbour coverage and score ranges, palette/hash shape, duplicate group
membership/size, and the presence of the timeline aggregate. It does not judge
whether the cluster labels are meaningful or whether the metrics are correct.

## Reproducibility

The pipeline fixes the seed (`42`), the initialization (`pca`), `n_init` (20),
and the input order, and rounds published values deterministically. Given the
same images, cache state, Python/scikit-learn/numpy versions, and macOS Vision
revision, reruns should reproduce the same partition and coordinates. Do not
assume byte-for-byte identity across:

- different scikit-learn, numpy, or macOS versions;
- a cache hit versus a fresh Vision embedding;
- a changed `--limit`, `--perplexity`, `--clusters`, or `--neighbors`;
- different threading or BLAS builds, which can perturb floating-point
  reductions and, at cluster or neighbour boundaries, change a membership.

Compare results at the level of counts, cluster sizes, and neighbour overlap,
not raw coordinate equality.

## Coordinates are navigation aids

The `x`, `y`, `z`, `px`, and `py` values exist to place points in an
interactive map. They are **not** physical units, metric distances, or a
low-dimensional embedding whose Euclidean distances estimate FeaturePrint
cosine distances.

Reasons:

- t-SNE preserves local neighborhoods, not global distances; the distance
  between two far-apart clusters is not meaningful.
- The t-SNE and PCA outputs are robust-scaled with corpus-specific percentiles
  and clipped at `±1.15`, so the same coordinate value means different things
  in different runs or subsets.
- PCA is a linear projection of the centered embeddings, and its signs and
  axes are arbitrary; the first components may reflect orientation, background,
  or image format as much as subject matter.
- k-means partitions the PCA space and does not imply that every member is
  close to every other member.
- Similarity claims belong to the original cosine scores in `neighbors`,
  `closest_pairs`, and `duplicates`, not to distances measured on the map.

Use the map to find neighborhoods and candidate relationships; use the cosine
scores and the source images to judge them.

## Limitations

- **Generic model.** Apple Vision FeaturePrint is a general-purpose image
  embedding, not a model trained to distinguish pen-and-ink techniques,
  handwriting, or artistic intent. Similarity can reflect composition, paper
  tone, scan quality, or image format.
- **Small, single-artist corpus.** The archive has 943 works by one artist.
  Clusters, outliers, and neighbor lists describe this corpus only and do not
  generalize to other artists or collections.
- **No ground truth.** There are no human relevance judgments or held-out
  labels. Cluster labels are heuristic tag/collection summaries, not validated
  categories.
- **Thumbnail metrics.** Brightness, contrast, saturation, ink, edge, palette,
  and hash are computed from 640 px thumbnails, not originals, without ICC
  calibration. They are descriptive, not measurements of the artwork.
- **Coarse duplicate hash.** Average hashes are not rotation-, crop-, or
  colour-profile-invariant. The pair list can contain false positives; the
  group list requires embedding agreement but is still review evidence.
- **Model drift.** Vision revision, macOS, numpy, and scikit-learn versions can
  change the vectors and the resulting partition. The cache fingerprint does not
  encode them.
- **Projection distortion.** t-SNE and the robust scaling distort distances;
  map coordinates are navigation aids, not metric quantities.
- **No uncertainty estimates.** Counts, means, and cluster sizes are
  descriptive summaries without confidence intervals or significance tests.
- **Optional layer.** If `data/analysis.js` is absent, the gallery and
  descriptive statistics still work, but the map and dashboard show a build
  notice. A complete archive requires the file.

## Verification

```sh
# Structural and cross-file checks
python3 scripts/validate.py

# Full checksum pass over the image manifest (slower)
python3 scripts/validate.py --hash

# Analysis unit tests; requires the optional dependencies
uv run --with numpy --with scikit-learn --with pillow \
  python3 -m unittest tests.test_analysis -v
```

The analysis tests cover robust scaling, palette/hash shape, distinctive-tag
labelling, zero-filled year timelines, and the duplicate group's embedding
agreement. They do not validate the scientific meaning of the clusters.
