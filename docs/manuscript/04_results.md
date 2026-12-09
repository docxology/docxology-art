# Results {#sec:results}

## Completeness and storage

The version 1.0.0 manifest reports `complete: true`, 943 high-resolution
images, 943 thumbnails, and no failures. The high-resolution tree occupies
3,043,445,671 bytes (3.04 GB), the thumbnails 102,670,149 bytes (103 MB), and
every image record carries probed dimensions and a SHA-256 digest. The
resolution tiers in [@tbl:tiers] show a clear concentration: 867 works (91.9%)
are archived at X-Large 4K, 920 (97.6%) are at least 2048 pixels on the long
edge, and 940 (99.7%) are at least 1024 pixels. Only three works fall back to
the 640-pixel Medium rendition.

This distribution is a property of what Flickr generated and still served, not
a curatorial preference for higher-resolution works. A work's tier can change
if a larger rendition becomes available and the fetch stage is rerun with
upgrade enabled; the manifest records the tier actually probed, so a later
change is visible in review.

## Temporal profile

[@fig:timeline] shows the upload-year profile. The archive grows slowly in its
first years, accelerates through 2014–2017, and peaks at 186 works in 2017.
The cumulative curve reaches 617 works by 2018, 775 by 2019, and 943 by 2026.
The zero-height years 2011, 2024, and 2025 are part of the record, not missing
values: the export contains no work with those upload years. The 2026 point is
a single work uploaded on 21 June 2026.

Because these dates come from Flickr's upload metadata, they measure when a
work entered the photostream, not when it was drawn. The archive preserves the
distinction by naming the field `date_upload` alongside `date`. Any
chronological argument about the artist's development should use the dates
with that caveat, and should check individual records where the two fields
differ.

## Embedding structure

![Two-dimensional t-SNE projection of the 943 works from 768-dimensional Apple Vision FeaturePrint revision 2 embeddings, coloured by the 12 k-means clusters. The projection uses the first 50 PCA scores, perplexity 30, PCA initialization, 1000 iterations, and seed 42. Numbers mark cluster centres; the legend gives each cluster's tag summary and size. Axes are robustly scaled t-SNE coordinates without units, and cluster overlap is expected.](figures/embedding-map.png){#fig:embedding width=88% fig-alt="Scatter plot of 943 works in a two-dimensional t-SNE projection, coloured by 12 k-means clusters. Numbered white boxes mark cluster centres and a side legend lists each cluster's tag summary and size. The largest cluster has 141 works and the smallest 53; overlap between clusters is visible and the axes are dimensionless."}

The 943 works form 12 k-means clusters whose sizes range from 53 to 141 and
sum to 943. In `data/analysis.js`, the largest cluster contains 141 works and
its label combines Neuroscience & Molecular Biology with the tags
`blackandwhite` and `triangle`. The next largest contains 110 works and its
label combines Americana & Seals with the tags `lettering` and `letters`; a
third contains 100 works and its label begins with the tags `rojo` and
`contrast`. The smallest cluster contains 53 works and its label combines
Sacred Geometry & Kabbalistic Triangles with the tags `trippy` and `pattern`.
Nine of the twelve `label` values begin with a dominant curated collection;
three are built from distinctive tags alone. The figure legend shows the first
three tags for each cluster, so it displays the tag part of each label and the
cluster size.

[@fig:embedding] displays the t-SNE plane with cluster colours, numbered
centres, and a legend that gives each cluster's tag summary and size. The
clusters overlap substantially. That overlap is expected: the partition
minimizes within-cluster variance in a 64-dimensional PCA space, while the
figure shows a different, nonlinear 2D projection. Neither the colours nor the
labels identify an artwork's genre. They provide a coarse way to move through
943 works and to compare a work with its neighbours.

The archive also reports exact top-12 cosine neighbours for every work. Those
neighbours are computed in the original 768-dimensional FeaturePrint space, so
they do not inherit the distortion of the t-SNE plane. The neighbour lists are
the appropriate evidence for visual similarity; the map is the navigation aid.

## Duplicate evidence

The duplicate audit reports one near-duplicate pair. Works `49465092626` and
`55349041831` have average-hash Hamming distance 0 and cosine similarity
0.9998, which is consistent with the same artwork being represented twice in
the photostream. The archive keeps both records and both files. A duplicate
finding is evidence for review, not a license to delete a record that may have
distinct metadata, comments, or views.

Lower-confidence candidates appear at Hamming distances 1–4. Their cosine
scores are lower than the distance-0 pair, and the group rule requires a mean
cosine of at least 0.93, so they remain candidates rather than confirmed
duplicates. No work was removed or merged on the basis of the audit.

## Metric coverage

Brightness, contrast, saturation, ink coverage, edge density, a six-colour
palette, and a 64-bit average hash are present for all 943 works. These
metrics can support stratified sampling, figure selection, or quality control
on the image pipeline. They cannot establish artistic quality, originality, or
historical importance, and they should not be used as a ranking of the works.
