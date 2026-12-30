# Methods {#sec:methods}

## Acquisition and rendition selection

Metadata sync is a dependency-free Python stage. It prefers a sibling checkout
of the public `docxology/docxology` repository and otherwise reads the raw
GitHub files; it writes `data/artworks.json`, `data/artworks-index.json`, and
`data/collections.json` through a temporary file followed by an atomic
replace. When a payload body is unchanged, the existing `generated_at`
timestamp is reused, so an idempotent run does not manufacture a new build
time.

Flickr's static per-size URLs contain secrets that eventually go stale,
usually answering 410 Gone or 429. The resolver reads each public photo's
size page, selects the best available rendition under the archive's `4k`
policy, and records the current download URL and any advertised dimensions in
`data/flickr-downloads.json`. It is resumable and defaults to one HTML request
per second. The fetch stage prefers the resolved URL and then the static
candidates; it downloads to a partial file, probes the result, and records the
outcome atomically. The manifest stores width, height, bytes, format, tier,
SHA-256, and source URL for every image and thumbnail. A rerun skips verified
files and retries only missing or failed ones.

The rendition policy takes the largest available generated size up to 4096
pixels on the long edge: X-Large 4K, X-Large 3K, Large 2048, Large 1600,
Large, then the original-size fallback. No image is upscaled, and the manifest
records the tier actually served; three works resolve to Medium 640.
Thumbnails measure up to 640 pixels on the long edge. The command
`fetch_images.py --thumb-mode local`
creates them from the high-resolution file with `sips`, and six works instead
use Flickr's Medium 640 rendition. The manifest's probed dimensions are
authoritative, not the advisory values on the size page.

`scripts/validate.py` checks metadata identity and duplicate identifiers,
every local image and thumbnail, manifest completeness, the recorded
statistics, and the viewer data bundle. Passing `--hash` recomputes SHA-256 for
every file and fails on a mismatch. Validation is structural: it can establish
that a file is the file the manifest describes, not that a title or tag is
correct.

## Embedding model

Each high-resolution JPEG is decoded into an aspect-preserving thumbnail with a
maximum long edge of 1024 pixels (`kCGImageSourceThumbnailMaxPixelSize`), then
passed to `VNGenerateImageFeaturePrintRequest` with
`imageCropAndScaleOption = .scaleFit`. The helper is a small Swift program that
uses the system Vision framework [@apple2026featureprint]. It records the
request's current revision, which is revision 2 for this release, and the
dimension actually returned, which is 768. The analysis asserts that every row
has the same length. No model is downloaded, no API key is used, and no image,
embedding, or metadata leaves the machine.

In Python the matrix is rejected if it contains non-finite values or a zero
vector, and every row is divided by its L2 norm. For unit vectors $v_i$ and
$v_j$, cosine similarity is the dot product $s_{ij} = v_i \cdot v_j$, so the
published neighbour scores are comparable across works without further
rescaling. The raw FeaturePrint payload is not assumed to be unit length.

## PCA, t-SNE, and k-means

The normalized matrix is centered by subtracting its mean vector and
decomposed with an economy singular value decomposition:
$X_{\mathrm{centered}} = U S V^{\top}$, with the retained scores $U S$. For
943 works the analysis keeps 128 PCA components; the scores are not whitened.
PCA signs are arbitrary, so the positive or negative direction of a component
carries no meaning.

Two display projections use the first two and first three PCA scores. The 2D
plane and the t-SNE plane share one 0.5th–99.5th percentile span across both
axes; the 3D view scales each axis separately. Coordinates are clipped to
$[-1.15, 1.15]$ so that a few extreme works cannot collapse the rest of the
cloud into the centre. The third coordinate $z$ is a PCA score, not a t-SNE
coordinate. These scales are display decisions; the PCA and t-SNE planes are
navigation aids, not metric reconstructions of the original space.

The 2D t-SNE projection uses the first 50 PCA scores, not the raw 768-d
vectors [@vandermaaten2008tsne]. The configured parameters are two components,
requested perplexity 30, PCA initialization, automatic learning rate, 1000
iterations, and random seed 42. The effective perplexity is
$\min(30, \max(5, (n-1)/3))$, which is 30 for 943 works. The output is
robust-scaled with the same global percentile transform used for the PCA
plane.

Clusters are fit with scikit-learn's `KMeans` on the first 64 PCA scores:
$k = 12$, `n_init = 20`, and `random_state = 42`
[@macqueen1967kmeans; @pedregosa2011scikit]. Cluster identifiers are remapped
after fitting so that id 0 is the largest cluster, id 1 the next largest, and
so on. Each cluster receives up to four distinctive tags. A tag is eligible
when it is absent from a generic stop list, occurs in at least 8% of the
cluster (with a floor of three works), and has lift above 1.40, where lift is
the tag's share inside the cluster divided by its share in the archive. The
display label combines the dominant curated collection, when one is present,
with the first two distinctive tags. These labels are editorial summaries of a
geometric partition, not ground-truth categories.

## Neighbours, image metrics, and duplicate review

For every work the analysis retains the exact top 12 cosine neighbours in the
original normalized 768-dimensional space, sorted by descending score and
then by artwork identifier. A similarity tie at the twelfth position can
therefore select an arbitrary member of the tie, but the score distribution is
not approximated or sampled.

Image metrics are computed from a 128×128 RGB resize of each high-resolution
image. Brightness is mean luma using the ITU-R BT.709 coefficients; contrast is
the standard deviation of luma; saturation is the mean channel range; ink
coverage is the fraction of pixels with luma below 0.32; and edge density is
the mean absolute horizontal and vertical gradient. A 96×96 median-cut
quantization supplies up to six palette colours, and an 8×8 grayscale average
hash supplies a 64-bit perceptual hash. These statistics describe pixels, not
artistic quality.

Near-duplicate review compares average-hash Hamming distances. Pairs at
distance at most 5 enter the review list, which is ordered by distance and
score and capped at 60 entries. Groups unite members at distance at most 3
only when the mean cosine similarity of all member pairs is at least 0.93.
This yields one near-duplicate pair, a group of size two, in the current
archive. The wider list is a review aid; it does not delete, merge, or relabel
any work.

## Viewer and manuscript rendering

The viewer is plain HTML, CSS, and JavaScript. Its data is loaded as script
globals so that `index.html` also works when opened from `file://`; the page
requests no external font, script, image, or tracker. It provides a thumbnail
grid, a detail view with local high-resolution images, search and filters, a
t-SNE/PCA map, and an analysis dashboard. Rendering the archive does not
require a web server, although serving the directory is recommended for
correct MIME types and caching.

The manuscript is authored in Pandoc Markdown and rendered through the
docxology/template standalone manuscript contract [@friedman2026template].
Pandoc converts the source [@macfarlane2026pandoc]; the PDF route uses XeLaTeX
and natbib, while the HTML route uses citeproc, and both consume the same
`references.bib`. Figure labels and accessibility text are declared in
`figures/figure_registry.json` and bound to the rendered image paths. Prose
values are pinned to the version 1.0.0 artifacts named in the text, and the
manuscript source carries no build-time substitution of numeric values.
