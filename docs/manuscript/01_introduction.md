# Introduction {#sec:introduction}

Pen-and-ink science art occupies a narrow intersection: the images are made
with inexpensive tools, but they encode scientific motifs, diagrams, lettering,
and commentary that reward close visual and textual study. Daniel Ari Friedman
has published 943 such works on Flickr between 2009 and 2026, under
noncommercial Creative Commons licenses
[@flickr2026services; @creativecommons2013bync]. The public photostream
preserves the works as platform records, but it does not provide a stable
local corpus, a documented metadata schema, file-integrity evidence, or an
analysis layer that a reader can reproduce offline.

This paper describes the archive built to fill that gap. It is a data
descriptor and methods report, not an art-historical interpretation. Its
subject is the archive itself: what was collected, how each field was derived,
which computations produced the derived layers, how the release can be
reproduced, and what the evidence does and does not support. The distinction
matters because visual archives often present derived coordinates, clusters,
and similarity scores as if they were neutral descriptions. Here the
provenance of every layer is explicit, and the interpretive limits are stated
alongside the results.

The archive is deliberately local-first. High-resolution renditions,
thumbnails, metadata, analysis outputs, and the browser viewer live in one
repository. The viewer is plain HTML, CSS, and JavaScript and has no runtime
dependencies. The visual-analysis stage runs on the machine that holds the
images, through Apple's Vision framework, with no downloaded model, API key, or
network request. That design keeps a study of the corpus possible when a
platform changes its terms, retires a rendition size, or stops serving an old
URL. It also makes the archive's failures visible: a missing image is a
manifest failure, a stale link is a resolver failure, and a hash mismatch is a
validation failure rather than a silent substitution.

The archive makes five contributions. First, it provides a versioned metadata
schema and provenance chain for 943 works, including source identifiers,
collection membership, license fields, dates, and the untouched Flickr size
map. Second, it provides a complete local rendition set at the best available
tier up to 4096 pixels, together with grid previews up to 640 pixels and a manifest of
dimensions, byte counts, and SHA-256 digests. Third, it provides a reproducible
on-device embedding analysis: 768-dimensional Vision FeaturePrint vectors,
PCA and t-SNE projections, 12 k-means clusters, exact cosine neighbours, image
metrics, and a perceptual-hash duplicate review. Fourth, it provides an offline
viewer and a manuscript whose figures and tables are bound to the same
generated records. Fifth, it gives a bounded account of the archive's
limitations, including platform dependence, uneven rendition quality, and the
difference between geometric similarity and artistic similarity.

The work follows the FAIR principles for findable, accessible, interoperable,
and reusable data [@wilkinson2016fair], and it follows the data-citation
principle that a release should have a stable identifier and a citable record
separate from the paper that describes it [@force112014data]. The manuscript
source is rendered through the docxology/template standalone manuscript
contract [@friedman2026template]; the archive itself is the citable object
[@friedman2026docxologyart]. The remainder of the paper describes the data and
file inventory, the acquisition and analysis methods, the results, the
reproduction path, the limitations, and the release identity.
