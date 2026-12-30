# Abstract {#sec:abstract}

**Unreleased correction.** This draft clarifies the image measurements and
dates in the published descriptor. The archived files are unchanged.
Cite the archive series using DOI `10.5281/zenodo.25024929`.

The local-first `docxology-art` collection covers 943 pen-and-ink science
artworks by Daniel Ari Friedman with Flickr records spanning 2009–2026.
The version 1.0.0 archive contains the complete metadata record set,
943 archived image renditions, 943 thumbnails up to 640 pixels, six curated
collections, 2,090 distinct tags, and a dependency-free browser viewer that
runs from local files. The high-resolution tree occupies 3.04 GB and the
thumbnails 103 MB. Rendition quality is uneven because it follows the sizes
Flickr offered: 867 works are archived at X-Large 4K, 20 at X-Large 3K, 33 at
Large 2048, nine at Large 1600, 11 at Large, and three at Medium 640.

The descriptor separates stable metadata from derived evidence. Metadata sync,
rendition acquisition, image probing, manifest hashing, statistics, and site
generation are deterministic, resumable stages with atomic JSON writes. The
visual-analysis layer uses Apple Vision FeaturePrint revision 2 to embed each
1024-pixel working copy as a 768-dimensional unit vector, entirely on-device
and without a network call. A two-dimensional t-SNE projection (perplexity 30,
seed 42), 2D and 3D PCA views, 12 k-means clusters, and exact top-12 cosine
neighbours support browsing and exploratory comparison. The same pass computes
brightness, contrast, saturation, ink coverage, edge density, palettes, and
64-bit average hashes. The duplicate audit isolates one near-duplicate pair:
`49465092626` and `55349041831`, with average-hash Hamming distance 0 and
cosine similarity 0.9998. We document the archive's provenance, validation
boundaries, and limits, and align the release with the FAIR principles
[@wilkinson2016fair] and data citation guidance [@force112014data].
