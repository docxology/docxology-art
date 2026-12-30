# Publishing

> This procedure documents the published version 1.0.0. The development
> correction has no reserved deposit. Keep publication and bundle creation
> on hold for the draft. See the [version guide](guides/versioning-and-releases.md).

This is the release runbook for `docxology-art`: how the archive is frozen,
packaged, deposited in Zenodo, released on GitHub, deployed to GitHub Pages,
and verified. The data contract is in [`SCHEMA.md`](SCHEMA.md); the analysis
methods and limits are in [`ANALYSIS.md`](ANALYSIS.md); editing rules for future
agents are in [`AGENTS.md`](AGENTS.md).

## Current status

As of **2026-12-09**, version **1.0.0** is **published**.

| Item | Value | State |
| --- | --- | --- |
| Concept DOI (cite the archive) | `10.5281/zenodo.25024929` | Published; stable across versions |
| Version DOI (v1.0.0) | `10.5281/zenodo.25024930` | Published; immutable |
| Zenodo deposit / record id | `25024930` | Published record |
| Zenodo record URL | `https://zenodo.org/records/25024930` | Live |
| GitHub repository | `https://github.com/docxology/docxology-art` | Public |
| GitHub Pages | `https://docxology.github.io/docxology-art/` | Deployed from `main` |
| Manuscript PDF | `docs/manuscript/output/pdf/docxology-art_combined.pdf` | Rendered release artifact |

The DOI pair above is the only publication identifier this repository uses.
The concept DOI is the stable citation identifier; the version DOI identifies
this immutable `1.0.0` record. The release process below describes the
pre-publication reservation and upload steps for reproducibility; this release
has completed them. Do not invent substitute DOIs.

## What a release contains

A release freezes one Git commit and publishes five related artifacts:

| Artifact | Owner | Location |
| --- | --- | --- |
| Source and generated data | Git commit | GitHub `main` and the release tag |
| Manuscript PDF and HTML | manuscript render | `docs/manuscript/output/pdf/docxology-art_combined.pdf`, `docs/manuscript/output/web/index.html` |
| Reproducible bundle and manifest | [`scripts/build_release_bundle.py`](https://github.com/docxology/docxology-art/blob/ca8dfad7bb1eb91d0d2255c4dfbea9d2fc2bf543/scripts/build_release_bundle.py) | `release/docxology-art-v1.0.0.zip`, `release/RELEASE_MANIFEST.json` |
| Public web artifact | [`scripts/build_pages.py`](https://github.com/docxology/docxology-art/blob/ca8dfad7bb1eb91d0d2255c4dfbea9d2fc2bf543/scripts/build_pages.py) and [`.github/workflows/pages.yml`](https://github.com/docxology/docxology-art/blob/ca8dfad7bb1eb91d0d2255c4dfbea9d2fc2bf543/.github/workflows/pages.yml) | `_site/`, deployed to the Pages URL |
| Zenodo record | [`scripts/publish_zenodo.py`](https://github.com/docxology/docxology-art/blob/ca8dfad7bb1eb91d0d2255c4dfbea9d2fc2bf543/scripts/publish_zenodo.py) | Deposit `25024930` → published record `25024930` |

The release bundle is a manifest-backed ZIP of the public source, data,
documentation, viewer, scripts, tests, and rendered manuscript artifacts. It
does **not** contain `images/highres/`, `images/thumbs/`, `images/display/`,
`.cache/`, `_site/`, `release/`, or the Git checkout. The high-resolution image
tree remains in the Git repository and is linked from the public viewer; it is
not copied into Zenodo or the bundle.

The GitHub release, Zenodo record, and bundle manifest must describe the same
version, DOI pair, license, and commit.

### Supplemental v1.0.0 thumbnail archive

The published v1.0.0 Zenodo record (`25024930`) contains one file outside the
manifest-backed bundle: `docxology-art-v1.0.0-thumbnails.zip` (102,000,624
bytes; SHA-256
`1021e61e5f48edd9bdb07780fb90448bf028cf4fbb1612ea5a5a567d0dcdc139`). It is a
ZIP of the 943 local thumbnails under `images/thumbs/`, produced outside any
committed script. It is not listed in `release/RELEASE_MANIFEST.json`, not
covered by `archive.sha256`, and not part of the documented per-file manifest.
Treat it as a supplemental artifact of that immutable record, not as part of
the reproducible release contract.

Future versions intentionally exclude the thumbnail archive from the manifest
builder and the Zenodo `--upload` set. The release file set is the bundle ZIP,
`RELEASE_MANIFEST.json`, and the combined PDF. If a future version should
publish thumbnails, first extend `scripts/build_release_bundle.py` to build and
hash the archive deterministically and record it in the manifest.

## Publication metadata

The canonical metadata files are [`CITATION.cff`](../CITATION.cff),
[`.zenodo.json`](https://github.com/docxology/docxology-art/blob/509cc3cd255efbae22ea573c4cb4e2bbb7456a12/.zenodo.json), and `docs/manuscript/config.yaml`. Keep them
consistent with each other and with the release manifest. The manuscript
configuration also carries the renderer's format toggles and the same DOI pair.

| Field | Required value |
| --- | --- |
| Title | `A Local-First Visual Archive of Pen-and-Ink Science Art: Metadata, High-Resolution Renditions, and On-Device Embedding Analysis` |
| Creator | Daniel Ari Friedman, Active Inference Institute, ORCID `0000-0001-6232-9096` |
| Version | `1.0.0` |
| Release date | Actual publication date (`CITATION.cff` `date-released`; prepared as 2026-12-09) |
| Language | `eng` |
| Access | `open` |
| Upload type | `publication` / `other` |
| Repository license | `CC-BY-NC-4.0` |
| Image licenses | Per work; 942 at CC BY-NC 2.0 and 1 at CC BY-NC 4.0 |
| Concept DOI | `10.5281/zenodo.25024929` |
| Version DOI | `10.5281/zenodo.25024930` |
| Related repository | `https://github.com/docxology/docxology-art` (`isSupplementTo`) |
| Related site | `https://docxology.github.io/docxology-art/` (`isDocumentedBy`) |

Keywords and the abstract/description are maintained in `.zenodo.json` and
`CITATION.cff`. The Zenodo description must name the version DOI, and
`.zenodo.json` must relate the deposit to the concept DOI with
`relation: isVersionOf`; the bundle builder refuses to build otherwise.

The repository license covers code, metadata, documentation, and the site. It
does **not** relicense the artwork images. The exact per-work license remains in
`data/artworks.json` (`license`, `license_name`, `license_url`) and is
summarized in [`LICENSE-IMAGES.md`](../LICENSE-IMAGES.md). Commercial reuse is
not granted by either license.

## DOI roles

Zenodo mints two identifiers for the deposit series:

- the **concept DOI** `10.5281/zenodo.25024929` identifies the archive across
  versions and is the citation identifier;
- the **version DOI** `10.5281/zenodo.25024930` identifies the immutable
  `1.0.0` record.

The manuscript, `CITATION.cff`, and the suggested citation use the concept DOI.
The version DOI appears in the record metadata and may appear in a citation
block or release notes; it is not a substitute for the concept DOI. Never
re-purpose either DOI for a different deposit, and never mint a new concept DOI
for a normal version update.

The draft id is also `25024930` because it is the draft of that version record.
The deposit cache `.cache/zenodo-deposit.json` records `state: unsubmitted`;
that file is local scratch and is not part of the release.

## Artifact bundle

The citable artifact bundle is
`release/docxology-art-v1.0.0.zip`, built by
[`scripts/build_release_bundle.py`](https://github.com/docxology/docxology-art/blob/ca8dfad7bb1eb91d0d2255c4dfbea9d2fc2bf543/scripts/build_release_bundle.py) with
its manifest `release/RELEASE_MANIFEST.json`. It contains the public source,
`data/`, documentation, viewer, Python/Swift scripts, tests, and the rendered
manuscript PDF/HTML. It excludes `images/highres/`, `images/thumbs/`,
`images/display/`, `.cache/`, `.venv/`, `_site/`, `release/`, and the Git
checkout.

The ZIP is written deterministically: entries are sorted, timestamps come from
`--date`, `SOURCE_DATE_EPOCH`, or the commit date, permissions are normalized
to `0644`, and both files are written atomically. The manifest records the
commit, branch, dirty state, DOI pair, license, counts, image payload metadata,
the bundle SHA-256, and one SHA-256 per bundled file. Build it only after the
manuscript is rendered and the metadata is final; the builder validates
`.zenodo.json`/`CITATION.cff` agreement and refuses a missing manuscript PDF or
HTML. Upload the ZIP, manifest, and PDF together, and publish their hashes in
the GitHub release notes.

`release/` is gitignored. Keep a verified copy outside the repository for
audit; do not commit the bundle or manifest.

## Preflight

Run every gate on the release host before changing repository visibility or
touching a public API.

1. **Confirm the exact commit.** The working tree must be clean and the commit
   must be the one that will be tagged. Rendered manuscript outputs and release
   artifacts must already be committed or regenerated from committed inputs.

   ```sh
   git status --porcelain
   git rev-parse HEAD
   ```

2. **Validate the archive.** A complete archive has all 943 works, all images
   and thumbnails, `data/analysis.js`, the viewer payload, and statistics.

   ```sh
   make check
   python3 scripts/validate.py --hash
   make test
   ```

   `--allow-incomplete` is a preview aid and must never be used for a release.
   The full hash pass is slower but verifies every image manifest SHA-256.

3. **Regenerate the analysis if its inputs changed.** The analysis cache must
   be valid for the current images, and the output must match the artwork set.

   ```sh
   make analyze
   ```

   Then inspect the script-global payload directly:

   ```sh
   python3 - <<'PY'
   import json, re
   text = open("data/analysis.js", encoding="utf-8").read()
   payload = json.loads(re.search(r"=\s*(\{.*\})\s*;\s*$", text, re.S).group(1))
   assert payload["count"] == 943
   assert len(payload["clusters"]) == 12
   assert len(payload["neighbors"]) == 943
   assert len(payload["duplicates"]["groups"]) == 1
   print("analysis ok: 943 works, 12 clusters, 1 duplicate group")
   PY
   ```

   If the image set or macOS Vision revision changed, run
   `make analyze` with a forced embedding rebuild:

   ```sh
   uv run --with numpy --with scikit-learn --with pillow \
     python3 scripts/analyze_images.py --force-embeddings
   ```

   If the rebuild changes `data/analysis.js` (or the later site rebuild changes
   `data/artworks.js` or `data/stats.json`), commit those generated changes and
   re-run `make check` before building the release bundle. The manifest must be
   built from the clean commit, not from uncommitted generated output.

4. **Build the manuscript.** The bundle builder requires both the combined PDF
   and an HTML build under `docs/manuscript/output/`. Render the manuscript from
   committed sources; the exact procedure, template commit, and section order
   are in `docs/manuscript/README.md`. The template renderer writes its project
   `output/pdf/` and `output/web/` tree at the checkout root; stage the release
   copies explicitly:

   ```sh
   mkdir -p docs/manuscript/output/pdf docs/manuscript/output/web
   cp output/pdf/docxology-art_combined.pdf \
     docs/manuscript/output/pdf/docxology-art_combined.pdf
   cp -R output/web/. docs/manuscript/output/web/
   ```

   Confirm the staged files exist before continuing. Verify the PDF
   title/citation block carries the concept DOI, not a placeholder:

   ```sh
   pdftotext -f 1 -l 1 -layout \
     docs/manuscript/output/pdf/docxology-art_combined.pdf - \
     | grep -F '10.5281/zenodo.25024929'
   ```

   The check must print the DOI. Also search the full PDF text for placeholder
   identifiers (`XXXX`, `zenodo.XXXX`) and for the version DOI where the
   citation block is expected. Commit the rendered PDF/HTML and any figure
   outputs that are part of the release before building the bundle.

5. **Build the public web artifact.** This is the artifact the Pages workflow
   will deploy.

   ```sh
   python3 scripts/build_pages.py
   python3 scripts/build_pages.py --check-size
   ```

   The builder copies the viewer, `data/artworks.js` (rewritten to public
   previews), `data/analysis.js`, `data/stats.json`, thumbnails, license and
   citation files, `docs/README.md`, and any manuscript PDF/HTML. It generates
   `images/display/<id>.jpg` at a 1440 px long edge and refuses to publish
   `images/highres/`. The output must stay within the **1 GB** Pages limit.

6. **Build the release bundle and manifest.** The manuscript must exist first;
   `release/` is generated and gitignored.

   ```sh
   python3 scripts/build_release_bundle.py
   ```

   This writes `release/docxology-art-v1.0.0.zip` and
   `release/RELEASE_MANIFEST.json`. The manifest records the commit, dirty
   state, file hashes, counts, DOI pair, license, and image-payload exclusion.
   The builder refuses to run on a dirty tree or without a resolved commit:
   commit or revert those changes and rebuild so the manifest describes the
   tagged commit. A local inspection bundle can be forced with
   `--allow-dirty`, which records the true dirty state and sets
   `archive.reproducible` to `false`.

7. **Check metadata agreement.**

   ```sh
   jq -r '.version, .license, .title' .zenodo.json
   grep -E '^(version|doi|title|license):' CITATION.cff
   jq -r '.version, .doi, .version_doi, .repository.commit, .repository.dirty' \
     release/RELEASE_MANIFEST.json
   ```

   All descriptions of the version and DOI pair must agree, and
   `repository.dirty` must be `false`.

8. **Scan for secrets.** Confirm no token, password, `.env`, `.cache/`,
   `_site/`, or `release/` file is staged or tracked. Token values never belong
   in the repository, documentation, manuscript, or release notes. The only
   accepted credential environment variable names are `ZENODO_TOKEN` and
   `GITHUB_TOKEN`.

9. **Confirm the manuscript and site are internally consistent.** The viewer,
   dashboard, analysis, figures, and manuscript must describe the same counts
   (943 works, 12 clusters, 867 4K works, 2,090 tags, one duplicate group).
   `make check` verifies data cross-file consistency; it does not verify prose
   claims, figure captions, or the PDF. Read those against the generated data.

## Release sequence

The order below keeps the public identifiers and artifacts consistent. A
release manager performs the actions; no build stage contacts GitHub or Zenodo.

### 1. Freeze and tag the commit

All source, generated data, manuscript outputs, and metadata must be committed
before this step. Do not tag a dirty tree.

```sh
git fetch --tags origin
git tag -a v1.0.0 -m "docxology-art v1.0.0" "$(git rev-parse HEAD)"
git push origin v1.0.0
```

Record the full 40-character commit SHA. The tag must resolve to exactly that
commit and must not be moved later:

```sh
git rev-parse v1.0.0^{}
git rev-parse HEAD
```

Both commands must print the same SHA.

### 2. Publish the repository and deploy Pages

The intended repository is public and the public site is
`https://docxology.github.io/docxology-art/`. Make the repository public only
after the preflight passes and the owner has approved publication; changing
visibility is a publication action, not a build step. Ensure the release commit
is on `main` (the Pages workflow builds `main`, not the tag) and that the GitHub
Pages environment is allowed to deploy from `main`.

The Pages workflow runs on pushes to `main` and on manual dispatch:

```sh
gh workflow run pages.yml
gh run list --workflow=pages.yml --limit 5
gh run watch <run-id>
```

The workflow builds `_site/` on macOS (for `sips`), uploads the Pages artifact,
and deploys it. Confirm the deployment URL in the workflow summary. The repository is public;
Pages deploys from `main` on pushes and manual dispatch. Do not publish the
Zenodo record until the related Pages URL is live and matches this release
commit.

The public payload is not the local payload: `highres.file` points at
`images/display/<id>.jpg`, `fullres_url` points at the raw GitHub
high-resolution JPEG, and `public_preview` is `true`. The full-resolution tree
is not part of `_site/`.

### 3. Upload and publish the Zenodo record

The publisher reads the token only from the environment and the deposit id from
`.cache/zenodo-deposit.json` (or `--deposit-id`). It updates metadata first,
then uploads, then publishes only when `--publish` is present.

```sh
# Set ZENODO_TOKEN in the release shell; never write its value into the repo.
python3 scripts/publish_zenodo.py --status
python3 scripts/publish_zenodo.py \
  --upload release/docxology-art-v1.0.0.zip \
  --upload release/RELEASE_MANIFEST.json \
  --upload docs/manuscript/output/pdf/docxology-art_combined.pdf
```

Inspect the printed draft summary: title, version `1.0.0`, DOI pair, license,
and the three file names/sizes. The published v1.0.0 record also contains the
supplemental thumbnail archive described under "What a release contains"; it
is outside the manifest-backed set and is not part of future `--upload` runs.
This is the historical pre-publication check.
Verify the files in the Zenodo UI and check their sizes/checksums against the
local artifacts, then publish without re-uploading:

```sh
python3 scripts/publish_zenodo.py --publish
```

This updates the draft metadata one final time and publishes it. Do not create
a second deposit or a new concept DOI. If the draft contains a stale or wrong
file, remove it in the Zenodo draft before publishing; publication is
irreversible.

After a successful publish, the reserved DOI links become live. Do not change
the version DOI, concept DOI, record id, or files in the published record.

### 4. Create the GitHub release

Create the release at the already-tagged, verified commit. Attach the manifest,
the reproducible bundle, and the DOI-bearing PDF. Do not use the GitHub-
generated source archives as the primary artifact; the bundle manifest records
the exact file hashes. Write `/tmp/docxology-art-release-notes.md` with the
items listed below (or pass the same text with `--notes`).

```sh
# Use `gh auth login`, or set GITHUB_TOKEN in the release shell only.
RELEASE_COMMIT="$(git rev-parse v1.0.0^{})"

gh release create v1.0.0 \
  release/docxology-art-v1.0.0.zip \
  release/RELEASE_MANIFEST.json \
  docs/manuscript/output/pdf/docxology-art_combined.pdf \
  --target "$RELEASE_COMMIT" \
  --title "docxology-art v1.0.0" \
  --notes-file /tmp/docxology-art-release-notes.md
```

The release notes must include:

- the concept DOI `10.5281/zenodo.25024929` as the citation identifier;
- the version DOI `10.5281/zenodo.25024930` and record URL;
- the exact commit SHA and tag `v1.0.0`;
- the SHA-256 of `release/docxology-art-v1.0.0.zip` from
  `RELEASE_MANIFEST.json`;
- the license statement: repository CC BY-NC 4.0, images per work (942 CC
  BY-NC 2.0, 1 CC BY-NC 4.0).

Verify the release target and assets:

```sh
git ls-remote origin refs/tags/v1.0.0 'refs/tags/v1.0.0^{}'
gh release view v1.0.0 \
  --json tagName,targetCommitish,url,assets \
  --jq '{tag:.tagName, target:.targetCommitish, url:.url, assets:[.assets[].name]}'
```

The local tag, the remote tag ref, and `git rev-parse v1.0.0^{}` must all
resolve to the release commit. `targetCommitish` may record the branch name
used when the tag was created; it is not by itself proof of the commit. If the
release is attached to a different tag, stop and correct the release target;
do not move the tag.

## Verification

Publication is not complete when the API returns success. Verify the public
record, the deposited files, the PDF text, the Pages site, and the asset hashes.

### DOI resolution

```sh
curl -sSI https://doi.org/10.5281/zenodo.25024929 | sed -n '1,8p'
curl -sSI https://doi.org/10.5281/zenodo.25024930 | sed -n '1,8p'
```

Both must redirect (HTTP 301/302) to Zenodo, not return 404. The version DOI
must resolve to record `25024930`; the concept DOI must resolve to the latest
record in the series.

### Zenodo metadata and files

```sh
curl -s https://zenodo.org/api/records/25024930 \
  | jq '{doi, conceptdoi, title:.metadata.title, version:.metadata.version,
         license:.metadata.license, files:[.files[] | {key, size, checksum}]}'
```

Check:

- `doi` is `10.5281/zenodo.25024930` and `conceptdoi` is
  `10.5281/zenodo.25024929`;
- `version` is `1.0.0` and the title matches `CITATION.cff`;
- the license is CC BY-NC 4.0;
- the file list contains the bundle ZIP, manifest, and combined PDF with the
  expected sizes and checksums; the published v1.0.0 record additionally
  carries the supplemental thumbnail archive described above;
- the related identifiers include the repository and Pages URLs.

Zenodo's record API reports a file checksum (MD5 for uploaded files in the
current API). Compare it with the local file's MD5, and use the bundle
manifest's SHA-256 for the stronger local and GitHub comparison.

### PDF DOI text

```sh
pdftotext -f 1 -l 1 -layout \
  docs/manuscript/output/pdf/docxology-art_combined.pdf - \
  | grep -F '10.5281/zenodo.25024929'

pdftotext -layout \
  docs/manuscript/output/pdf/docxology-art_combined.pdf - \
  | grep -E '10\.5281/zenodo\.(25024929|25024930)'
```

The title/citation block must carry the concept DOI. The full text must not
contain a placeholder DOI. The version DOI may appear in a citation or record
note; it must not replace the concept DOI on the cover.

### Pages deployment

```sh
curl -sSI https://docxology.github.io/docxology-art/ | sed -n '1,10p'
curl -fsS https://docxology.github.io/docxology-art/ | grep -o '<title>[^<]*</title>'
curl -fsS https://docxology.github.io/docxology-art/data/artworks.js \
  | head -c 200
```

Load the page in a browser and check the gallery, map, and dashboard; confirm
the viewer reports 943 works and 12 clusters. Check that a detail view opens a
display preview and that its full-resolution link targets the GitHub raw image,
not a local high-resolution path. Confirm the site has no external fonts,
scripts, images, analytics, or trackers.

### Asset hashes

```sh
shasum -a 256 release/docxology-art-v1.0.0.zip
jq -r '.archive.sha256' release/RELEASE_MANIFEST.json
jq -r '.files[] | "\(.sha256)  \(.path)"' release/RELEASE_MANIFEST.json \
  | head

mkdir -p /tmp/docxology-release-check
gh release download v1.0.0 \
  --pattern 'docxology-art-v1.0.0.zip' \
  --dir /tmp/docxology-release-check
shasum -a 256 /tmp/docxology-release-check/docxology-art-v1.0.0.zip
```

The local bundle hash, the manifest `archive.sha256`, and the downloaded GitHub
release asset hash must match. Verify the PDF hash against the same manifest
entry and against the Zenodo file checksum (MD5) or a downloaded copy.

### Final consistency check

```sh
grep -F '10.5281/zenodo.25024929' \
  CITATION.cff .zenodo.json docs/manuscript/config.yaml README.md docs/README.md
grep -F '10.5281/zenodo.25024930' \
  CITATION.cff .zenodo.json docs/manuscript/config.yaml README.md docs/README.md
python3 scripts/validate.py --hash
python3 scripts/build_pages.py --check-size
```

Update this document's [Current status](#current-status) section and the
README release block only after every check passes. Make that status update in
a separate post-release commit; do not move the `v1.0.0` tag or rebuild the
published bundle from it. Record the publication date, live record URL, Pages
URL, commit SHA, bundle SHA-256, and the verification results. Also update the
manuscript configuration's `publication.release_status`/`doi_status` and
`CITATION.cff`'s `date-released` to the actual publication state. If those
values are embedded in the frozen PDF, changing them requires a new version; do
not silently replace a published PDF.

## Versioning and rollback

### A new version

A published Zenodo version's files and version identity are immutable. Any
change to data, analysis, images,
manuscript, metadata, or documentation that must be part of the citable record
requires a **new version** in the same concept series:

1. update the version in `CITATION.cff`, `.zenodo.json`, the manuscript, and the
   release manifest
2. create a new draft from the existing record, not a new deposit
3. reserve the next version DOI; keep `10.5281/zenodo.25024929` as the concept
4. rebuild the manuscript, Pages artifact, and release bundle at the new exact
   commit
5. publish the new version, tag it (`v1.0.1`, `v1.1.0`, …), and create the
   matching GitHub release
6. verify the concept DOI now resolves to the latest version and the previous
   version DOI still resolves to its immutable record

Do not overwrite a published version DOI or delete the previous version. If a
release is withdrawn, publish a corrected version and state the withdrawal in
the release notes; Zenodo retains the historical record.

### Pre-publication rollback

Before `--publish`, the draft can be corrected:

- fix metadata in `.zenodo.json` and re-run the publisher without `--publish`;
- remove a wrong uploaded file in the Zenodo draft, then re-upload the correct
  file;
- rebuild the bundle after any source change and re-upload it;
- delete the draft only if the reserved DOI pair will not be used, and record
  why. Never publish a draft with a known-wrong artifact.

### Post-publication rollback

There is no rollback of a published DOI. Use these recovery paths:

| Problem | Recovery |
| --- | --- |
| Wrong or missing file in the record | Publish a new version with the corrected artifact; do not edit the published record |
| Wrong metadata (title, license, related id) | Correct it in the next version and note the correction; contact Zenodo support only for a metadata correction that does not change the record's files |
| Broken Pages deployment | Revert the offending commit on `main`, push, and let the Pages workflow redeploy; verify the prior known-good commit |
| Wrong GitHub release asset | Replace the asset only with the exact reviewed artifact and update the release notes; never move the tag |
| Broken viewer at a later commit | Deploy the last verified commit; keep the tag and Zenodo record frozen |

Keep the verified release bundle, its manifest, and the release notes outside
the repository for audit. `release/` is gitignored and must not be committed.

## Tokens and credentials

- `ZENODO_TOKEN` — Zenodo personal access token, read by
  `scripts/publish_zenodo.py` from the environment. It is never accepted as a
  command-line flag and never read from a repository file.
- `GITHUB_TOKEN` — GitHub token for `gh` or the REST API. Prefer `gh auth login`
  over exporting a token in a shared shell.

Export tokens only in the release shell, never in a tracked `.env`, script,
notebook, documentation page, issue, or release note. The repository does not
ignore `.env`; do not create one. Do not print a token, paste it into a command
shown in a transcript, or include it in an error report. If a token is exposed,
revoke it in the provider's settings before continuing.

## Release checklist

- [ ] Working tree clean; release commit selected and recorded
- [ ] `make check`, `scripts/validate.py --hash`, and `make test` pass
- [ ] `data/analysis.js` has 943 points, 12 clusters, 943 neighbour lists, and
      the expected single duplicate group
- [ ] Manuscript PDF and HTML rendered; PDF carries the concept DOI
- [ ] `_site/` built and within the 1 GB budget
- [ ] Release bundle and manifest built at the clean release commit
- [ ] Metadata agrees across `CITATION.cff`, `.zenodo.json`, manifest, and PDF
- [ ] No credentials, caches, build trees, or high-resolution images in the
      bundle or repository staging area
- [ ] Tag `v1.0.0` resolves to the release commit
- [ ] Repository public; Pages deployment live at the expected URL
- [ ] Zenodo draft metadata and files verified; record published
- [ ] GitHub release targets the exact commit and carries the bundle, manifest,
      and PDF
- [ ] DOI links resolve; Zenodo file checksums, PDF text, Pages assets, and
      bundle hashes verified
- [ ] [Current status](#current-status) and README release block updated with
      actual results
