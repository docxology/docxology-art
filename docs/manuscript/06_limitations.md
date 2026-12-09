# Limitations {#sec:limitations}

## Sampling and scope

The archive is exhaustive with respect to one public export of one artist's
Flickr photostream, not a probability sample of pen-and-ink art. It supports
statements about these 943 records and should not be generalized to other
artists, periods, or platforms without a new sampling frame. The export
snapshot is dated 2026-10-06; later uploads, deletions, edits, or license
changes are outside the version 1.0.0 record unless the sync stage is rerun and
a new version is released.

The archive is also not a catalogue raisonné. It does not adjudicate
attribution, completion, exhibition history, or provenance beyond the Flickr
record. Titles and descriptions are the artist's published metadata, and the
archive preserves them rather than correcting them.

## Platform and metadata dependence

Flickr is a live platform. Its size labels, generated renditions, download
links, and metadata can change. The resolver exists because per-size secrets
expire, and the manifest records the URL and SHA-256 that actually produced
each local file. A future fetch can therefore fail, or obtain a different
rendition, without rewriting the evidence for an earlier run.

Upload dates are not creation dates, and view counts are time-dependent.
Descriptions are converted from HTML to plain text, which can lose emphasis or
link structure. Tags are kept as published, including variants and
misspellings; collection matching normalizes case and whitespace but does not
lemmatize or disambiguate. A work can therefore be absent from a collection
that a human reader would expect, or present because of a broad keyword.

Three works have no rendition larger than 640 pixels. The archive retains them
rather than upscaling, but their effective resolution is far below the rest of
the corpus. Any image-level comparison that treats all 943 works as equally
resolved is misleading.

## Embedding and clustering limits

Apple Vision FeaturePrint revision 2 is a general-purpose image embedding, not
a model trained for pen-and-ink drawings, scientific diagrams, or art
historical classification [@apple2026featureprint]. Its 768 dimensions have no
named semantic axes. The model is opaque, closed, and tied to Apple's
framework; a revision change can alter every distance even when the images do
not change. The archive records the revision and dimensions so that such a
change is visible, but it cannot reproduce an unavailable revision on another
platform.

The t-SNE plane preserves local neighbourhood structure at the expense of
global distances [@vandermaaten2008tsne]. Two distant regions of the map are
not a measured dissimilarity, and the axes have no units. The 12-cluster
k-means partition is a fixed choice, fitted on PCA scores rather than the raw
embeddings; a different $k$, initialization, or feature space would produce a
different partition [@macqueen1967kmeans]. Cluster labels come from distinctive
tags and a dominant collection. They are editorial summaries, not validated
categories, and no inter-rater reliability study was performed.

Exact top-12 cosine neighbours are more stable than the map, but cosine
similarity in FeaturePrint space is still a model-specific notion of visual
similarity. It can group works by paper tone, line weight, or framing rather
than by subject. A neighbour list is evidence for comparison, not an
interpretation of influence or meaning.

## Image metrics and duplicate review

Brightness, contrast, saturation, ink coverage, edge density, palettes, and
average hashes are low-level pixel statistics. They are sensitive to exposure,
scanning, JPEG compression, and background paper. They do not measure
draftsmanship, legibility, iconographic content, or aesthetic value. Palette
extraction uses a median-cut quantization and does not recover artist pigments.

The duplicate audit uses a 64-bit average hash, which is robust to small
global changes but weak against crops, rotations, overlays, or strong
recompression. A Hamming distance above 5 does not prove that two works are
different, and a low distance does not prove that they are the same file. The
one reported pair is strong evidence because the hash distance is 0 and the
embedding similarity is 0.9998, but even that pair was retained rather than
merged. The wider candidate list is a review queue.

The archive does not perform optical character recognition. Lettering,
captions, and handwritten text inside the works are not transcribed, so the
search index covers titles, descriptions, tags, and collection labels, not the
words drawn in the images.

## Licensing and reuse

The repository license is CC BY-NC 4.0, but the images retain their per-work
Flickr licenses: 942 works are CC BY-NC 2.0 and one is CC BY-NC 4.0. The
repository license does not relicense an image, and a reuse must satisfy the
image's own license and attribution terms. Noncommercial restrictions apply.
The archive does not provide legal advice or a rights clearance for any work.

## Validation and interpretation

The validation suite establishes internal consistency: identifiers, files,
dimensions, hashes, manifests, statistics, and the viewer bundle agree. It
cannot establish that a record is historically accurate, that a collection
assignment is apt, or that a cluster is meaningful. Those are interpretive
judgments that require reading the works and the metadata.

Finally, the archive is not a preservation system. It stores JPEG renditions
obtained from a platform, not camera-original files, and it does not implement
fixity monitoring, replicated storage, or format migration beyond the
manifest's hashes. Long-term preservation would require an independent
repository with a preservation policy.
