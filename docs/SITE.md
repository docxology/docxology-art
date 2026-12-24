# Site and viewer

The viewer is a static, dependency-free HTML/CSS/JavaScript application. It
has two deployments:

| | Local archive | Public Pages artifact |
| --- | --- | --- |
| Data | Full `data/artworks.js` and `data/analysis.js` | Same globals, with public preview paths |
| Images | `images/highres/` plus `images/thumbs/` | `images/display/` plus `images/thumbs/`; no high-resolution tree |
| Build | `make site` | `python3 scripts/build_pages.py` |
| Size | About 3.14 GB of images | Bounded to 1 GB |
| Address | `http://127.0.0.1:8000/` or `file://` | Expected: <https://docxology.github.io/docxology-art/> |

The public target is a deployment of the same viewer, not a separate frontend.
Only the image paths and the added full-resolution links differ. The masthead
and footer expose the concept DOI, GitHub repository, manuscript PDF,
documentation index, and expected public site.

## Opening the viewer locally

```sh
make serve
# or
python3 scripts/serve.py --open --port 8000
```

`make serve` serves the repository root with a standard-library HTTP server at
<http://127.0.0.1:8000/>. Dot-directories such as `.git`, `.cache`, and
`.venv` return 404, and binding to a non-loopback address requires
`--allow-non-loopback`. HTML, CSS, and JavaScript are sent with no-cache
headers, so a rebuild appears on refresh. The server is for local use only; the
public artifact is static files.

The viewer also opens directly from disk using a `file://` URL. `index.html`
loads `data/artworks.js` and `data/analysis.js` as script globals rather than
fetching JSON, and all image paths are relative. Serving is still recommended
for consistent MIME types and browser caching.

## Routes and deep links

| Route | View |
| --- | --- |
| `#/` | Gallery (default) |
| `#/map` | Visual embedding map |
| `#/map/<photo-id>` | Map focused on one work |
| `#/dashboard` | Analysis dashboard |
| `#/art/<photo-id>` | Detail dialog for one work |

Routing is hash-based. Browser back/forward works, and every view or artwork
has a shareable URL. Filters are session state, not part of the hash; a deep
link opens the work or view but does not serialize the current search and
filter selection. Closing a detail dialog opened from the map or dashboard
returns to that view.

## Gallery

- Responsive grid of all 943 works, using the 640 px local thumbnails with
  native lazy loading.
- Each card links to `#/art/<id>`; a normal click opens the detail dialog in
  place, while a modified click can open the hash URL in a new tab.
- Missing or unreadable thumbnails fall back to a visible placeholder rather
  than breaking the grid.
- Six curated collection cards provide one-click filtering.
- An empty state offers a reset when no work matches.

Search covers titles, descriptions, tags, collection titles/slugs, visual
cluster labels, and years. The filter controls are collection, decade, tag, and
orientation. Sorting is newest, oldest, title A–Z, title Z–A, most viewed, or a
fresh random order.

## Detail dialog

The native `<dialog>` shows:

- the local high-resolution image (or the public display preview), with a
  click-to-zoom control and a fallback when the image cannot load;
- title, date, dimensions, file size, views, and license;
- the description, tags, and collection links;
- dominant palette, ink coverage, and visual-cluster assignment;
- eight nearest neighbours from the exact top-12 cosine list, each with a
  similarity score and a link to that work;
- previous/next navigation through the current filtered order, plus a link to
  the work's position on the map.

`Esc` closes the dialog; `←`/`→` step through the filtered works. Focus returns
to the card or search field that opened it.

## Visual map

The map is a canvas rendering of the local embedding layer:

- **Layouts:** t-SNE 2D, PCA 2D, and PCA 3D. The 3D view supports drag
  rotation; the 2D views pan and zoom.
- **Colour:** visual cluster, curated collection, decade, resolution tier, or
  dominant palette.
- **Size:** uniform, views, or file size.
- **Labels:** cluster labels can be toggled.
- **Selection:** click a point to inspect it; shift-drag a region to select
  multiple works; additive selection follows the usual modifier behavior.
  Selected 2D points receive a convex hull.
- **Sidebar:** selection count, selected works, and the nearest neighbours of a
  single selected work.
- **Cluster focus:** dashboard cluster cards can focus the map on a cluster;
  detail links can focus a specific work.

Gallery filters light up the map by passing the visible ids to
`window.DocxArtMap.setVisibleIds`. Map coordinates are navigation aids, not
metric distances; the embedding geometry and its limits are described in
[`ANALYSIS.md`](ANALYSIS.md).

Keyboard support on the focused canvas: arrow keys pan, `+`/`=` zoom in,
`-`/`_` zoom out, `0` or `Home` resets, `Esc` clears the selection, and `Enter`
opens a single selected work.

## Dashboard

The dashboard reads `data/analysis.js` and `data/stats.json` and presents:

- KPI cards for the archive and analysis counts;
- works per year with a cumulative line and per-year views tooltip;
- top tags, collection coverage, resolution tiers, and orientation;
- visual-cluster cards with labels and member counts;
- closest visual pairs, visual outliers, and near-duplicate review candidates;
- brightness, contrast, ink, edge, and palette summaries;
- a methods/provenance panel that states the on-device model and the
  descriptive nature of the analysis.

Tag and collection rows filter the gallery. Cluster cards focus the map. Pair
and outlier entries open the corresponding detail dialog; duplicate rows show
thumbnails, hash distance, and mean embedding similarity for human review. The
timeline redraws on resize and on the `docxart:theme` event.

If `data/analysis.js` is absent, the gallery and descriptive statistics still
work; the map and dashboard show a notice asking for `make analyze`.

## Filters and map linkage

`app.js` owns the filter state and the filtered order. Changing a filter
re-renders the gallery, updates the result count, and calls the map's
`setVisibleIds` so the embedding view matches the gallery. Resetting filters
restores the full archive. The map's selection is independent of the gallery
filter; opening a selected work preserves the current view as the return route.

## Public previews and full-resolution links

The Pages builder does not copy the 3 GB high-resolution tree. For each work it
creates `images/display/<id>.jpg` with a maximum long edge of 1440 px (JPEG
quality 82) and rewrites the viewer payload so:

- `highres.file` points to `images/display/<id>.jpg`;
- `fullres_url` is
  `https://raw.githubusercontent.com/docxology/docxology-art/main/images/highres/<id>.jpg`;
- the original width, height, tier, and metadata are retained;
- `public_preview` marks the record as a preview.

In the detail dialog, a record with `fullres_url` shows a
“Public preview — resized for the web.” note and a “Full resolution on
GitHub ↗” link. The link targets the raw
high-resolution file in the public repository, so it works only after the
repository is public and the image is present on `main`. The display image is
the fast, bounded preview; the GitHub link is the archival resolution.

Thumbnails, display previews, and high-resolution files remain subject to the
per-work CC BY-NC licenses; the public build does not relicense them. See
[`PROVENANCE.md`](PROVENANCE.md).

## Pitch-black theme

The visual system is intentionally pitch-black in both theme states: a
`#000000` page background, `#09090a`/`#111113` near-black surfaces, `#f4f4f2`
off-white text, `#949494` muted metadata, `#232326` thin borders, and one
restrained `#ff5a36` accent. There is no beige or cream light mode, and the
theme toggle is intentionally hidden while the element remains in the DOM for
compatibility with `app.js`.

The map, charts, and canvas text read CSS custom properties and redraw on the
`docxart:theme` event. Fonts are system stacks. No external fonts, scripts,
embedded images, analytics, or trackers are loaded; the full-resolution GitHub
link is an explicit outbound link, not an embedded asset.

## Accessibility

The viewer is built with accessible structure rather than an overlay:

- a skip link to `#main`;
- semantic header, navigation, main, section, and footer landmarks;
- labelled form controls and a native `<dialog>` with an accessible title;
- an `aria-live` result count and status messages;
- visible `:focus-visible` outlines and focus restoration when the dialog
  closes;
- keyboard routes for search (`/`), gallery/map/dashboard (`g`/`m`/`d`), dialog
  stepping (`←`/`→`), and map navigation;
- a canvas with an accessible name and keyboard pan/zoom/reset commands, while
  the same works remain available in the gallery and detail dialog;
- reduced-motion handling for smooth scrolling and animated affordances.

The dashboard and map supplement, rather than replace, the textual gallery and
metadata. No formal conformance level is claimed.

## Static artifact

The public site is plain files in `_site/`: HTML, CSS, JavaScript, thumbnails,
display previews, and generated data. It has no server-side code, no build
step at request time, and no external runtime dependency. `.github/workflows/pages.yml`
uploads and deploys the artifact through GitHub Pages; the size budget is
enforced by `scripts/build_pages.py`. Operational details are in
[`OPERATIONS.md`](OPERATIONS.md), and the release sequence is in
[`PUBLISHING.md`](PUBLISHING.md).
