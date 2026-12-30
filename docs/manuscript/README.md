# docxology-art manuscript source

These sources are an **unreleased correction** to the descriptor of the
943-work archive. The correction separates measured image dimensions from
Flickr rendition tiers and dates taken from upload dates.

The [published dataset](https://zenodo.org/records/25024930) is version
1.0.0, dated 2026-12-09. Its concept DOI is `10.5281/zenodo.25024929`.
The version DOI `10.5281/zenodo.25024930` identifies the original deposit.
The correction has no new DOI. The retained PDF and HTML below still
describe the original edition.

## Source order

The renderer assembles the files in lexicographic filename order:

1. [`00_abstract.md`](00_abstract.md) — abstract and headline counts.
2. [`01_introduction.md`](01_introduction.md) — scope, local-first rationale, and contributions.
3. [`02_data_and_archive.md`](02_data_and_archive.md) — source, metadata, renditions, temporal coverage, duplicate review, and file inventory.
4. [`03_methods.md`](03_methods.md) — acquisition, validation, embeddings, projections, clusters, metrics, and rendering.
5. [`04_results.md`](04_results.md) — completeness, temporal profile, embedding structure, and duplicate evidence.
6. [`05_reproducibility.md`](05_reproducibility.md) — environment, regeneration order, determinism, provenance, and validation boundaries.
7. [`06_limitations.md`](06_limitations.md) — sampling, platform dependence, model limits, licensing, and preservation.
8. [`07_conclusion.md`](07_conclusion.md) — contribution, extensions, and release identity.
9. [`99_references.md`](99_references.md) — bibliography section.

`config.yaml` carries the title, author, DOI, repository, license, version,
date, and render toggles. `preamble.md` supplies the XeLaTeX preamble.
[`references.bib`](references.bib) supplies every citation.

## Figures

The three committed PNGs under [`figures/`](figures/README.md) are generated
from the archive's data by `scripts/build_manuscript_figures.py`. The renderer
uses those PNGs as inputs.

| Label | File | Registry |
|---|---|---|
| `fig:embedding` | [`figures/embedding-map.png`](figures/embedding-map.png) | `embedding-map.png` |
| `fig:timeline` | [`figures/timeline.png`](figures/timeline.png) | `timeline.png` |
| `fig:resolution` | [`figures/resolution.png`](figures/resolution.png) | `resolution.png` |

`figures/figure_registry.json` carries the caption, generator, and required
`metadata.alt_text` for each figure. The Markdown image blocks repeat the same
alternative text as `fig-alt` so that Pandoc HTML keeps it even before the
registry is applied.

## Render and validate

To read one Markdown file in the checkout, install the development dependencies
and run `python3 scripts/render_manuscript.py --formats md` at the repository
root. Open `output/manuscript/_combined_manuscript.md`. Its links lead back
to the source figures and bibliography. The retained web Markdown is an
intermediate file whose digest appears in the published render provenance.

The manuscript uses the docxology/template standalone manuscript contract at
template commit `f7cf79d74f8e460681f8b9f610f0a1833b0cdf65` (version 5.2.0).
Run these commands from the root of a clean source checkout, not from the
template checkout. Use a disposable checkout. Run the navigation tests
before excluding historical outputs. The isolated render excludes the
archived reports from the evidence scan, while the complete Git tree
retains every published artifact.

```bash
git sparse-checkout set --no-cone '/*' '!/docs/manuscript/output/'
python3 scripts/manuscript_evidence.py
source_checkout="$(pwd -P)"
project_name="${source_checkout##*/}"
project="working/$project_name"
renderer_checkout="$(mktemp -d)/template"

mkdir -p output/figures
cp docs/manuscript/figures/embedding-map.png \
   docs/manuscript/figures/timeline.png \
   docs/manuscript/figures/resolution.png \
   docs/manuscript/figures/figure_registry.json output/figures/

git clone https://github.com/docxology/template.git "$renderer_checkout"
git -C "$renderer_checkout" checkout --detach f7cf79d74f8e460681f8b9f610f0a1833b0cdf65
cd "$renderer_checkout"
uv sync --locked
mkdir -p projects/working
ln -s "$source_checkout" "projects/$project"

ENABLE_HTML=1 uv run --no-sync python scripts/pipeline/stage_03_render.py --project "$project"
cp "$source_checkout/docs/manuscript/references.bib" "$source_checkout/output/web/"
ENABLE_HTML=1 uv run --no-sync python scripts/pipeline/stage_04_validate.py --project "$project"
```

The measurement script derives `output/data/archive-measurements.json`
from the archived metadata, image dimensions, retained analysis and its
source settings. It does not regenerate embeddings. Both the combined HTML
and the references chapter link to the bibliography beside the HTML files.
Use a complete checkout for release checks.

The configuration enables PDF and HTML and disables slides, DOCX, and EPUB.
The renderer writes the combined PDF and reports under the source checkout's
`output/` tree. Check the PDF, the combined and split HTML, the figure
alternatives, the tables, and every bibliography target before release.

For a manuscript-only check, use the committed plot PNGs and figure registry.
The render and validation commands can run with the manuscript, metadata, and
other non-gallery files in an isolated checkout. They need no Flickr downloads
or Vision embedding run when the figure inputs are unchanged. Use the complete
image tree for the archive and release checks in the
[publication guide](../PUBLISHING.md#preflight).

## Retained render outputs for version 1.0.0

- Read the [combined PDF](output/pdf/docxology-art_combined.pdf) or
  [HTML edition](output/web/index.html).
- Review the [validation report](output/reports/validation_report.md) and
  [rendered provenance](output/reports/rendered_provenance.json) for the
  retained render.

The checked-in copies are generated publication artifacts. A fresh build
writes to `output/` at the repository root.

## License

The repository and this manuscript are CC BY-NC 4.0. The archived images
retain their Flickr licenses: 942 works are CC BY-NC 2.0 and one is CC BY-NC
4.0. The repository license does not relicense an image.
