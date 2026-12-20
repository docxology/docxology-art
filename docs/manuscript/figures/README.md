# Manuscript figures

The [figure registry](figure_registry.json) is an authored manifest. It pairs
each committed PNG with its manuscript label, caption, generating script, and
alternative text.

| Figure | Inputs read by the generator |
| --- | --- |
| `embedding-map.png` | `data/analysis.js` points and clusters |
| `timeline.png` | `data/artworks.js` works and `data/stats.json` year counts |
| `resolution.png` | High-resolution tier values in `data/artworks.js`, derived from the image manifest |

Run `make figures` from the repository root to regenerate the three PNGs with
[`scripts/build_manuscript_figures.py`](../../../scripts/build_manuscript_figures.py).
The script reads the existing data files and leaves the registry untouched.
The [manuscript build](../README.md#render-and-validate) stages the PNGs and
registry into its render directory.
