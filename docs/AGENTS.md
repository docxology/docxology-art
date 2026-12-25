# Editing and release rules

These rules apply to human contributors and automated agents working in this
repository. The data contract is [`SCHEMA.md`](SCHEMA.md); the release procedure
is [`PUBLISHING.md`](PUBLISHING.md); the analysis methods and limits are
[`ANALYSIS.md`](ANALYSIS.md).

## Source ownership

Each generated file has one writer. Do not hand-edit a generated file and do
not make a second stage depend on another stage's uncommitted output.

| Path | Writer | Rule |
| --- | --- | --- |
| `data/artworks.json`, `data/artworks-index.json`, `data/collections.json` | `scripts/sync_artworks.py` | Preserve source order, ids, and fields; never invent records or collections. |
| `data/flickr-downloads.json` | `scripts/resolve_flickr_downloads.py` | Resumable link resolution; failures stay visible. |
| `data/image-manifest.json`, `images/highres/`, `images/thumbs/` | `scripts/fetch_images.py` | Atomic downloads; never downgrade a tier silently; record the tier actually used. |
| `data/analysis.js` | `scripts/analyze_images.py` + `scripts/vision_embed.swift` | Local Vision embeddings; do not substitute a cloud model. |
| `data/artworks.js`, `data/stats.json` | `scripts/build_site.py` | Rebuild after metadata, image, or collection changes. |
| `docs/manuscript/` sources, figure registry | manuscript owner | Authored inputs; keep sources and figures in sync. |
| `docs/manuscript/figures/*.png` | `scripts/build_manuscript_figures.py` | Regenerate rather than editing the PNGs. |
| `docs/manuscript/output/` | manuscript renderer | Render from committed sources; do not hand-edit the PDF/HTML. |
| `CITATION.cff`, `.zenodo.json` | release owner | Authored metadata; keep version, DOI pair, license, and title consistent. |
| `README.md`, `docs/*.md` | maintainers | Describe only verified state; never invent a DOI, count, or release. |
| `_site/` | `scripts/build_pages.py` | Generated public artifact; gitignored, never committed. |
| `release/` | `scripts/build_release_bundle.py` | Generated bundle and manifest; gitignored, never committed. |
| `.cache/` | analysis and publisher | Local scratch; never commit or publish. |

The viewer files (`index.html`, `style.css`, `app.js`, `map.js`,
`dashboard.js`) and the scripts are authored source. The site must remain plain
HTML/CSS/JavaScript with no runtime framework, external fonts, external scripts,
third-party images, analytics, cookies, or trackers.

## Editing rules

- Make the smallest correct change. Preserve artwork ids and source order.
- All image paths in generated files are repository-relative and use `images/`.
- Generated writers use a temporary file plus `os.replace`; do not introduce a
  non-atomic writer.
- Preserve the byte-stable freshness semantics of `sync_artworks.py` and
  `build_site.py`; do not add nondeterministic fields to their payloads. The
  analysis output intentionally records a new `generated_at` on each run.
- When a contract changes, update [`SCHEMA.md`](SCHEMA.md) and the owning
  writer/validator in the same change. Do not leave documentation describing an
  old shape.
- Do not delete or rewrite images, metadata, or manuscript files outside your
  assigned scope. Near-duplicate candidates are review evidence; never delete
  a work because of a hash or embedding score.
- Do not use `--allow-incomplete`, `--allow-missing`, or a partial image tree to
  make a release build pass. Those flags are for deliberate previews only.
- Network fetches are explicit. Do not add a network call to the viewer, the
  analysis stage, or the site build. The Flickr resolver/fetcher are the only
  stages that contact Flickr.
- Do not add API keys, tokens, cookies, or credentials to the repository,
  documentation, manuscript, issues, or release notes.

## Local-first and privacy

Visual analysis runs on-device through Apple Vision; images never leave the
machine. The embedding cache lives in `.cache/` and is not committed. The
public site uses local thumbnails and 1440 px display previews, not the 3 GB
`images/highres/` tree. Full-resolution links point at the GitHub raw image and
open only when a reader chooses them.

## No secrets

- The only token names used by this project are `ZENODO_TOKEN` and
  `GITHUB_TOKEN`.
- Token values come from the environment or `gh auth login`. Never commit a
  `.env` file; this repository does not ignore one. Never print a token, paste
  it into a command shown in a transcript, or include it in an error report.
- If a credential is exposed, revoke it at the provider before continuing.
- Do not put upload URLs, deposit bucket URLs, or tokens in
  `.cache/zenodo-deposit.json`.

## Validate before publishing

Run the local gates on the exact release tree:

```sh
make check
python3 scripts/validate.py --hash
make test
```

A complete archive also requires `data/analysis.js` with 943 points, 12
clusters, 943 top-12 neighbour lists, and the expected duplicate evidence. If
images or the Vision environment changed, force a fresh embedding run:

```sh
make analyze
uv run --with numpy --with scikit-learn --with pillow \
  python3 scripts/analyze_images.py --force-embeddings
```

Run the analysis-specific tests separately because they need the optional
dependencies:

```sh
uv run --with numpy --with scikit-learn --with pillow \
  python3 -m unittest tests.test_analysis -v
```

Before a release, also render the manuscript, build the figures, build the
public pages artifact, and build the release bundle. Verify the PDF DOI text,
the Pages size budget, and the manifest's hashes. See
[`PUBLISHING.md`](PUBLISHING.md#preflight) for the full checklist.

Never publish from a dirty working tree. The release manifest records the
commit and dirty state; `dirty: false` is required.

## Release rules

- **DOIs are fixed and real.** The concept DOI is
  `10.5281/zenodo.25024929`; the version DOI for `1.0.0` is
  `10.5281/zenodo.25024930`; deposit id `25024930` is the published `1.0.0`
  record (2026-12-09). Never invent, fabricate, alter, or substitute a DOI.
  For future versions, a draft is **reserved, not yet published** until the
  DOI resolves and the record is public.
- The concept DOI is the citation identifier. The version DOI identifies the
  immutable `1.0.0` record. Do not use the version DOI as the concept DOI.
- **Exact-commit release.** Tag the verified commit (`v1.0.0`), create the
  GitHub release at that same commit, and never move or force-push the tag.
  The release bundle manifest must record that commit with `dirty: false`.
- **Hashes, not trust.** Verify the bundle SHA-256 from
  `release/RELEASE_MANIFEST.json` against the local ZIP, the GitHub release
  asset, and the downloaded copy. Verify the PDF and Zenodo file sizes and
  checksums.
- **Published version files are immutable.** Correct a published record with a
  new version in the same concept series; never overwrite a version DOI or
  delete a published record.
- **Pages is a bounded artifact.** Deploy `_site/` through
  `.github/workflows/pages.yml`; it must stay within 1 GB and must not contain
  `images/highres/`.
- **Visibility is a publication action.** Make the GitHub repository public
  only after preflight passes and the owner approves; do not publish the Zenodo
  record while the related Pages URL is dead.
- Only a release owner publishes. A normal code or data change does not publish
  anything.

## Image license

The artwork images are **not** relicensed by the repository license.

- The 943 works are CC BY-NC: 942 under CC BY-NC 2.0 and one under CC BY-NC
  4.0. The exact license is stored per record in `data/artworks.json` and
  summarized in [`LICENSE-IMAGES.md`](../LICENSE-IMAGES.md).
- Repository code, metadata, documentation, and the site are CC BY-NC 4.0;
  see [`LICENSE`](../LICENSE).
- Preserve the per-work license, attribution, and Flickr source link. Do not
  change a work's `license`, `license_name`, or `license_url` without a source
  record that proves the change.
- Do not describe the archive as CC BY, public domain, or commercially
  reusable. Commercial reuse is not granted.
- `CITATION.cff` and `.zenodo.json` carry the repository/metadata license
  (CC BY-NC 4.0). The Zenodo description and release notes must also describe
  the per-work image licenses. Do not put a single license on the images that
  contradicts `data/artworks.json`.

## Manuscript and claims

- The manuscript is a data descriptor: describe what the archive contains and
  how it was produced, with the limitations in
  [`ANALYSIS.md`](ANALYSIS.md#limitations).
- Every number, table, figure, and caption must be traceable to the generated
  data (`data/analysis.js`, `data/stats.json`, `data/artworks.js`). Do not
  hand-enter a count that the pipeline can produce.
- Do not claim that t-SNE/PCA coordinates are metric distances, that clusters
  are validated categories, or that near-duplicate candidates are deletions.
- The PDF title/citation block must carry the concept DOI. Do not render a
  placeholder DOI or a DOI that is not the reserved pair.
- Figures are deterministic; regenerate them with `make figures` after a data
  change rather than editing the PNGs.
