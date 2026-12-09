(function () {
  "use strict";

  const THEME_KEY = "docxology-art.theme";
  const payload = window.DOCXOLOGY_ART;
  const hasData = Boolean(payload && Array.isArray(payload.artworks));
  const stats = (payload && payload.stats) || {};
  const collectionRecords =
    hasData && Array.isArray(payload.collections) ? payload.collections : [];
  const analysisPayload = window.DOCXOLOGY_ART_ANALYSIS;
  const analysis =
    analysisPayload &&
    analysisPayload.points &&
    typeof analysisPayload.points === "object"
      ? analysisPayload
      : null;
  const analysisClusters =
    analysis && Array.isArray(analysis.clusters) ? analysis.clusters : [];

  const byId = (id) => document.getElementById(id);
  const dom = {
    form: byId("filters"),
    search: byId("search"),
    collection: byId("collection-filter"),
    decade: byId("decade-filter"),
    tag: byId("tag-filter"),
    orientation: byId("orientation-filter"),
    sort: byId("sort"),
    reset: byId("reset-filters"),
    emptyReset: byId("empty-reset"),
    gallery: byId("gallery"),
    gallerySection: byId("gallery-section"),
    empty: byId("empty-state"),
    results: byId("results"),
    headerCount: byId("header-count"),
    collectionList: byId("collection-list"),
    collectionsSection: byId("collections"),
    warning: byId("data-warning"),
    theme: byId("theme-toggle"),
    archiveSize: byId("archive-size"),
    generatedAt: byId("generated-at"),
    licenseSummary: byId("license-summary"),
    dialog: byId("detail"),
    detailTitle: byId("detail-title"),
    detailDate: byId("detail-date"),
    detailDimensions: byId("detail-dimensions"),
    detailSize: byId("detail-size"),
    detailViews: byId("detail-views"),
    detailLicense: byId("detail-license"),
    detailDescription: byId("detail-description"),
    detailTags: byId("detail-tags"),
    detailCollections: byId("detail-collections"),
    detailSource: byId("detail-source"),
    detailImage: byId("detail-image"),
    detailImageFallback: byId("detail-image-fallback"),
    detailImageButton: byId("detail-image-button"),
    detailPosition: byId("detail-position"),
    detailPrev: byId("detail-prev"),
    detailNext: byId("detail-next"),
    detailClose: byId("detail-close"),
    detailMap: byId("detail-map"),
    detailCluster: byId("detail-cluster"),
    detailInk: byId("detail-ink"),
    detailPalette: byId("detail-palette"),
    detailSimilar: byId("detail-similar"),
    viewTabs: byId("view-tabs"),
    galleryView: byId("gallery-view"),
    mapView: byId("map-view"),
    dashboardView: byId("dashboard-view"),
    mapUnavailable: byId("map-unavailable"),
    dashboardUnavailable: byId("dashboard-unavailable"),
    mapShell: byId("map-shell"),
    analysisGenerated: byId("analysis-generated"),
  };

  const motionQuery = window.matchMedia
    ? window.matchMedia("(prefers-reduced-motion: reduce)")
    : null;
  const themeQuery = window.matchMedia
    ? window.matchMedia("(prefers-color-scheme: dark)")
    : null;

  // -------------------------------------------------------------------------
  // Formatting helpers

  function text(value) {
    return value == null ? "" : String(value);
  }

  function num(value) {
    const number = Number(value);
    return Number.isFinite(number) ? number : 0;
  }

  function formatNumber(value) {
    const number = Number(value);
    return Number.isFinite(number) ? number.toLocaleString() : text(value);
  }

  function formatPercent(value, digits) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    return `${number.toFixed(digits == null ? 0 : digits)}%`;
  }

  function formatBytes(value) {
    const bytes = Number(value);
    if (!Number.isFinite(bytes) || bytes <= 0) return "—";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let size = bytes;
    let unit = 0;
    while (size >= 1024 && unit < units.length - 1) {
      size /= 1024;
      unit += 1;
    }
    return `${unit === 0 ? size.toFixed(0) : size.toFixed(1)} ${units[unit]}`;
  }

  function formatDate(value) {
    const raw = text(value).trim();
    if (!raw) return "Date unknown";
    const match = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!match) return raw;
    const date = new Date(
      Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
    );
    if (Number.isNaN(date.getTime())) return raw;
    return date.toLocaleDateString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    });
  }

  function formatGenerated(value) {
    const raw = text(value).trim();
    if (!raw) return "unknown";
    const date = new Date(raw);
    if (Number.isNaN(date.getTime())) return raw;
    return date.toLocaleDateString(undefined, {
      year: "numeric",
      month: "long",
      day: "numeric",
      timeZone: "UTC",
    });
  }

  function normalizeSearch(value) {
    return text(value)
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  }

  function slugOf(collection) {
    if (!collection) return "";
    return typeof collection === "string" ? collection : text(collection.slug);
  }

  function orientationOf(work) {
    const highres = work.highres || {};
    const thumb = work.thumb || {};
    let width = num(highres.width);
    let height = num(highres.height);
    if (!width || !height) {
      width = num(thumb.width);
      height = num(thumb.height);
    }
    if (!width || !height) return "unknown";
    if (width > height) return "landscape";
    if (height > width) return "portrait";
    return "square";
  }

  function prefersReducedMotion() {
    return Boolean(motionQuery && motionQuery.matches);
  }

  // -------------------------------------------------------------------------
  // Data preparation

  function prepareWork(raw, index) {
    const title = text(raw.title) || "Untitled";
    const tags = Array.isArray(raw.tags) ? raw.tags.map(text).filter(Boolean) : [];
    const collections = Array.isArray(raw.collections) ? raw.collections : [];
    const date = text(raw.date) || text(raw.date_upload);
    const views = text(raw.views);
    const id = text(raw.id);
    const analysisPoint = analysis && analysis.points ? analysis.points[id] : null;
    const analysisMetrics = analysis && analysis.metrics ? analysis.metrics[id] : null;
    const cluster = analysisPoint
      ? analysisClusters.find((item) => item.id === analysisPoint.cluster) || null
      : null;
    const collectionWords = collections
      .map((collection) =>
        typeof collection === "string"
          ? collection
          : [text(collection.slug), text(collection.title)].join(" ")
      )
      .join(" ");
    return Object.assign({}, raw, {
      id,
      index,
      title,
      desc: text(raw.desc),
      tags,
      collections,
      date,
      views,
      viewsNumber: Number.parseInt(views.replace(/,/g, ""), 10) || 0,
      orientation: orientationOf(raw),
      analysisPoint,
      analysisMetrics,
      cluster,
      searchText: normalizeSearch(
        [
          title,
          text(raw.desc),
          tags.join(" "),
          collectionWords,
          cluster ? cluster.label : "",
          text(raw.year),
          text(raw.decade),
          id,
          date.slice(0, 10),
        ].join(" ")
      ),
    });
  }

  const works = hasData ? payload.artworks.map(prepareWork) : [];
  const workIndex = new Map(works.map((work) => [work.id, work]));

  const state = {
    query: "",
    collection: "",
    decade: "",
    tag: "",
    orientation: "",
    sort: "newest",
  };

  let ordered = [];
  let detailId = null;
  let detailTrigger = null;
  let detailReturnHash = null;
  let currentView = "gallery";
  let mapReady = false;
  let dashboardReady = false;

  // -------------------------------------------------------------------------
  // Theme

  function storedTheme() {
    try {
      const value = window.localStorage.getItem(THEME_KEY);
      return value === "dark" || value === "light" ? value : null;
    } catch (error) {
      return null;
    }
  }

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    const dark = theme === "dark";
    dom.theme.setAttribute("aria-pressed", String(dark));
    dom.theme.textContent = dark ? "Theme: dark" : "Theme: light";
  }

  applyTheme(
    storedTheme() || (themeQuery && themeQuery.matches ? "dark" : "light")
  );

  dom.theme.addEventListener("click", function () {
    const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    window.dispatchEvent(new CustomEvent("docxart:theme"));
    try {
      window.localStorage.setItem(THEME_KEY, next);
    } catch (error) {
      // Storage can be unavailable on file:// in some browsers.
    }
  });

  if (themeQuery) {
    const onThemeChange = function (event) {
      if (!storedTheme()) applyTheme(event.matches ? "dark" : "light");
    };
    if (themeQuery.addEventListener) themeQuery.addEventListener("change", onThemeChange);
    else if (themeQuery.addListener) themeQuery.addListener(onThemeChange);
  }

  // -------------------------------------------------------------------------
  // Filter controls

  function addOption(select, value, label) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.append(option);
  }

  function prettyDecade(label) {
    return label === "unknown" ? "Unknown" : label;
  }

  function buildFilters() {
    collectionRecords.forEach(function (collection) {
      const slug = text(collection.slug);
      if (!slug) return;
      addOption(
        dom.collection,
        slug,
        `${text(collection.title) || slug} (${formatNumber(collection.count)})`
      );
    });

    const decadeCounts = new Map();
    if (Array.isArray(stats.decades)) {
      stats.decades.forEach(function (decade) {
        if (decade && decade.label) decadeCounts.set(text(decade.label), num(decade.count));
      });
    }
    if (!decadeCounts.size) {
      works.forEach(function (work) {
        const label = text(work.decade) || "unknown";
        decadeCounts.set(label, (decadeCounts.get(label) || 0) + 1);
      });
    }
    decadeCounts.forEach(function (count, label) {
      addOption(dom.decade, label, `${prettyDecade(label)} (${formatNumber(count)})`);
    });

    const tagCounts = new Map();
    works.forEach(function (work) {
      new Set(work.tags).forEach(function (tag) {
        tagCounts.set(tag, (tagCounts.get(tag) || 0) + 1);
      });
    });
    Array.from(tagCounts.keys())
      .sort(function (a, b) {
        return (
          a.localeCompare(b, undefined, { sensitivity: "base" }) ||
          a.localeCompare(b)
        );
      })
      .forEach(function (tag) {
        addOption(dom.tag, tag, `${tag} (${formatNumber(tagCounts.get(tag))})`);
      });
  }

  function syncControls() {
    dom.search.value = state.query;
    dom.collection.value = state.collection;
    dom.decade.value = state.decade;
    dom.tag.value = state.tag;
    dom.orientation.value = state.orientation;
    dom.sort.value = state.sort;
  }

  function resetState(options) {
    state.query = "";
    state.collection = "";
    state.decade = "";
    state.tag = "";
    state.orientation = "";
    if (!options || !options.keepSort) state.sort = "newest";
  }

  // -------------------------------------------------------------------------
  // Sorting and filtering

  function compareTitle(a, b) {
    return (
      a.title.localeCompare(b.title, undefined, {
        sensitivity: "base",
        numeric: true,
      }) || a.id.localeCompare(b.id)
    );
  }

  function compareRecency(a, b, direction) {
    const left = text(a.date);
    const right = text(b.date);
    if (!left && !right) return compareTitle(a, b);
    if (!left) return 1;
    if (!right) return -1;
    return direction * left.localeCompare(right) || compareTitle(a, b);
  }

  const comparators = {
    newest: (a, b) => compareRecency(a, b, -1),
    oldest: (a, b) => compareRecency(a, b, 1),
    "title-asc": (a, b) => compareTitle(a, b),
    "title-desc": (a, b) => compareTitle(b, a),
    views: (a, b) => b.viewsNumber - a.viewsNumber || compareTitle(a, b),
  };

  function sortWorks(list, mode) {
    const copy = list.slice();
    if (mode === "random") {
      for (let index = copy.length - 1; index > 0; index -= 1) {
        const other = Math.floor(Math.random() * (index + 1));
        const swap = copy[index];
        copy[index] = copy[other];
        copy[other] = swap;
      }
      return copy;
    }
    copy.sort(comparators[mode] || comparators.newest);
    return copy;
  }

  function matchesFilters(work, terms) {
    if (state.collection && !work.collections.some((item) => slugOf(item) === state.collection)) {
      return false;
    }
    if (state.decade && (text(work.decade) || "unknown") !== state.decade) return false;
    if (state.tag && !work.tags.some((tag) => tag === state.tag)) return false;
    if (state.orientation && work.orientation !== state.orientation) return false;
    if (terms.length && !terms.every((term) => work.searchText.includes(term))) return false;
    return true;
  }

  function applyFilters() {
    const terms = normalizeSearch(state.query).split(/\s+/).filter(Boolean);
    const filtered = works.filter((work) => matchesFilters(work, terms));
    ordered = sortWorks(filtered, state.sort);
    renderGrid(ordered);
    dom.results.textContent = `${formatNumber(ordered.length)} of ${formatNumber(works.length)} works`;
    if (mapReady) {
      DocxArtMap.setVisibleIds(
        ordered.map(function (work) {
          return work.id;
        })
      );
    }
    syncDetailNavigation();
  }

  // -------------------------------------------------------------------------
  // Gallery

  function createCard(work) {
    const card = document.createElement("a");
    card.className = "art-card";
    card.href = `#/art/${encodeURIComponent(work.id)}`;
    card.dataset.artId = work.id;
    card.setAttribute(
      "aria-label",
      `${work.title}${work.date ? `, ${formatDate(work.date)}` : ""}`
    );

    const media = document.createElement("span");
    media.className = "card-media";
    const thumbFile = work.thumb && work.thumb.file ? text(work.thumb.file) : "";
    if (thumbFile) {
      const image = document.createElement("img");
      image.src = thumbFile;
      image.alt = "";
      image.loading = "lazy";
      image.decoding = "async";
      if (num(work.thumb.width) > 0) image.width = num(work.thumb.width);
      if (num(work.thumb.height) > 0) image.height = num(work.thumb.height);
      media.append(image);
    } else {
      media.classList.add("is-missing");
    }

    const body = document.createElement("span");
    body.className = "card-body";
    const title = document.createElement("span");
    title.className = "card-title";
    title.textContent = work.title;
    const meta = document.createElement("span");
    meta.className = "card-meta";
    meta.textContent = [
      work.date ? formatDate(work.date) : "",
      work.views ? `${formatNumber(work.viewsNumber)} views` : "",
    ]
      .filter(Boolean)
      .join(" · ");
    body.append(title, meta);
    card.append(media, body);
    return card;
  }

  function renderGrid(list) {
    const fragment = document.createDocumentFragment();
    list.forEach((work) => fragment.append(createCard(work)));
    dom.gallery.replaceChildren(fragment);
    dom.empty.hidden = list.length !== 0;
  }

  function scrollToGallery() {
    dom.gallerySection.scrollIntoView({
      behavior: prefersReducedMotion() ? "auto" : "smooth",
      block: "start",
    });
  }

  // -------------------------------------------------------------------------
  // Collections

  function renderCollections() {
    if (!collectionRecords.length) {
      dom.collectionsSection.hidden = true;
      return;
    }
    dom.collectionsSection.hidden = false;
    const fragment = document.createDocumentFragment();
    collectionRecords.forEach(function (collection) {
      const slug = text(collection.slug);
      if (!slug) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "collection-card";
      button.dataset.slug = slug;

      const title = document.createElement("span");
      title.className = "collection-title";
      title.textContent = text(collection.title) || slug;
      const count = document.createElement("span");
      count.className = "collection-count";
      count.textContent = `${formatNumber(collection.count)} works`;
      button.append(title, count);

      if (text(collection.intro)) {
        const intro = document.createElement("span");
        intro.className = "collection-intro";
        intro.textContent = text(collection.intro);
        button.append(intro);
      }
      fragment.append(button);
    });
    dom.collectionList.replaceChildren(fragment);
  }

  dom.collectionList.addEventListener("click", function (event) {
    const card = event.target.closest(".collection-card");
    if (!card) return;
    resetState({ keepSort: true });
    state.collection = text(card.dataset.slug);
    syncControls();
    applyFilters();
    scrollToGallery();
  });

  // -------------------------------------------------------------------------
  // Detail dialog

  function detailIndex() {
    return ordered.findIndex((work) => work.id === detailId);
  }

  function syncDetailNavigation() {
    if (!dom.dialog.open || !detailId) return;
    const index = detailIndex();
    dom.detailPrev.disabled = index <= 0;
    dom.detailNext.disabled = index < 0 || index >= ordered.length - 1;
    dom.detailPosition.textContent =
      index >= 0
        ? `${formatNumber(index + 1)} of ${formatNumber(ordered.length)}`
        : "";
  }

  function resetZoom() {
    dom.detailImageButton.classList.remove("is-zoomed");
    dom.detailImageButton.setAttribute("aria-pressed", "false");
  }

  function renderChipList(container, items, kind) {
    container.replaceChildren();
    if (!items.length) {
      const empty = document.createElement("span");
      empty.className = "muted";
      empty.textContent = "None";
      container.append(empty);
      return;
    }
    items.forEach(function (item) {
      const value = kind === "tag" ? text(item) : slugOf(item);
      const label = kind === "tag" ? text(item) : text(item.title) || value;
      if (!value) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "chip";
      button.textContent = label;
      button.addEventListener("click", function () {
        if (dom.dialog.open) closeDialog({ updateHash: true });
        resetState({ keepSort: true });
        if (kind === "tag") state.tag = value;
        else state.collection = value;
        syncControls();
        applyFilters();
        scrollToGallery();
      });
      container.append(button);
    });
  }

  function renderLicense(work) {
    dom.detailLicense.replaceChildren();
    const name = text(work.license_name) || "Unknown license";
    if (text(work.license_url)) {
      const link = document.createElement("a");
      link.href = text(work.license_url);
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = name;
      dom.detailLicense.append(link);
    } else {
      dom.detailLicense.textContent = name;
    }
  }

  // Public payloads point highres.file at a web-sized preview. Keep a link to
  // the untouched original and label the substitution in the existing dialog.
  let publicPreviewWrap = null;
  let publicPreviewLink = null;

  function renderFullResolution(work) {
    const url = text(work.fullres_url);
    if (!url) {
      if (publicPreviewWrap) publicPreviewWrap.hidden = true;
      return;
    }
    if (!publicPreviewWrap) {
      const wrap = dom.detailSource.parentElement;
      if (!wrap) return;
      publicPreviewWrap = document.createElement("span");
      publicPreviewWrap.className = "detail-public-preview";
      publicPreviewLink = document.createElement("a");
      publicPreviewLink.className = "detail-source";
      publicPreviewLink.target = "_blank";
      publicPreviewLink.rel = "noopener noreferrer";
      publicPreviewLink.textContent = "Full resolution on GitHub ↗";
      const note = document.createElement("span");
      note.className = "muted detail-preview-note";
      note.textContent = "Public preview — resized for the web.";
      publicPreviewWrap.append(publicPreviewLink, document.createTextNode(" · "), note);
      wrap.append(document.createTextNode(" "), publicPreviewWrap);
    }
    publicPreviewLink.href = url;
    publicPreviewWrap.hidden = false;
  }

  function renderPalette(work) {
    if (!dom.detailPalette) return;
    dom.detailPalette.replaceChildren();
    const metrics = work.analysisMetrics;
    if (!metrics || !Array.isArray(metrics.palette)) {
      dom.detailPalette.hidden = true;
      return;
    }
    dom.detailPalette.hidden = false;
    const label = document.createElement("span");
    label.className = "palette-label";
    label.textContent = "Dominant palette";
    dom.detailPalette.append(label);
    metrics.palette.forEach(function (color) {
      const swatch = document.createElement("span");
      swatch.className = "palette-swatch";
      swatch.style.background = text(color);
      swatch.title = text(color);
      dom.detailPalette.append(swatch);
    });
  }

  function renderSimilar(work) {
    if (!dom.detailSimilar) return;
    dom.detailSimilar.replaceChildren();
    if (!analysis) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "Run make analyze to compute visual neighbours.";
      dom.detailSimilar.append(empty);
      return;
    }
    const neighbors = (analysis.neighbors && analysis.neighbors[work.id]) || [];
    if (!neighbors.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "No embedding neighbours recorded for this work.";
      dom.detailSimilar.append(empty);
      return;
    }
    neighbors.slice(0, 8).forEach(function (neighbor) {
      const other = workIndex.get(text(neighbor.id));
      if (!other) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "similar-card";
      const image = document.createElement("img");
      image.src = (other.thumb && other.thumb.file) || "";
      image.alt = "";
      image.loading = "lazy";
      const title = document.createElement("span");
      title.className = "similar-title";
      title.textContent = other.title;
      const score = document.createElement("span");
      score.className = "similar-score";
      score.textContent = `${formatPercent(neighbor.score * 100)} similar`;
      button.append(image, title, score);
      button.addEventListener("click", function () {
        openById(other.id, {
          updateHash: true,
          preserveFilters: true,
          returnHash: detailReturnHash,
        });
      });
      dom.detailSimilar.append(button);
    });
  }

  function fillDetail(work) {
    detailId = work.id;
    resetZoom();
    dom.detailTitle.textContent = work.title;
    dom.detailDate.textContent = formatDate(work.date);

    const highres = work.highres || {};
    const thumb = work.thumb || {};
    const width = num(highres.width) || num(thumb.width);
    const height = num(highres.height) || num(thumb.height);
    dom.detailDimensions.textContent =
      width && height ? `${formatNumber(width)} × ${formatNumber(height)} px` : "Unknown";
    dom.detailSize.textContent = formatBytes(highres.bytes);
    dom.detailViews.textContent = work.views ? formatNumber(work.viewsNumber) : "Unknown";
    renderLicense(work);
    if (dom.detailCluster) {
      dom.detailCluster.textContent = work.cluster ? work.cluster.label : "—";
    }
    if (dom.detailInk) {
      dom.detailInk.textContent = work.analysisMetrics
        ? formatPercent(work.analysisMetrics.ink * 100, 1)
        : "—";
    }
    if (dom.detailMap) {
      dom.detailMap.hidden = !analysis;
      dom.detailMap.disabled = !analysis || !work.analysisPoint;
    }
    renderPalette(work);

    dom.detailDescription.textContent = work.desc || "No description recorded.";
    renderChipList(dom.detailTags, work.tags, "tag");
    renderChipList(dom.detailCollections, work.collections, "collection");
    renderSimilar(work);

    const source = text(work.flickr_url);
    if (source) {
      dom.detailSource.href = source;
      dom.detailSource.hidden = false;
    } else {
      dom.detailSource.removeAttribute("href");
      dom.detailSource.hidden = true;
    }

    renderFullResolution(work);

    const imageFile = highres.file ? text(highres.file) : "";
    dom.detailImage.hidden = false;
    dom.detailImageFallback.hidden = true;
    dom.detailImageButton.disabled = !imageFile;
    if (imageFile) {
      dom.detailImage.src = imageFile;
      dom.detailImage.alt = `High-resolution image: ${work.title}`;
    } else {
      dom.detailImage.removeAttribute("src");
      dom.detailImage.alt = "";
      dom.detailImage.hidden = true;
      dom.detailImageFallback.hidden = false;
    }

    const index = detailIndex();
    dom.detailPrev.disabled = index <= 0;
    dom.detailNext.disabled = index < 0 || index >= ordered.length - 1;
    dom.detailPosition.textContent =
      index >= 0
        ? `${formatNumber(index + 1)} of ${formatNumber(ordered.length)}`
        : "";
  }

  function ensureInResults(work) {
    if (ordered.some((item) => item.id === work.id)) return;
    resetState({ keepSort: false });
    syncControls();
    applyFilters();
  }

  function openById(id, options) {
    const work = workIndex.get(text(id));
    if (!work) {
      if (options && options.updateHash) location.replace("#/");
      return false;
    }
    const wasOpen = dom.dialog.open;
    const trigger = document.activeElement;
    const preserveFilters = Boolean(options && options.preserveFilters);
    if (!preserveFilters) ensureInResults(work);
    if (options && options.returnHash !== undefined) {
      detailReturnHash = options.returnHash || null;
    }
    fillDetail(work);
    if (!wasOpen) {
      detailTrigger = trigger instanceof HTMLElement ? trigger : null;
      dom.dialog.showModal();
      document.body.classList.add("dialog-open");
      dom.detailClose.focus();
    }
    if (options && options.updateHash) {
      const target = `#/art/${encodeURIComponent(work.id)}`;
      if (location.hash !== target) location.hash = target;
    }
    return true;
  }

  function closeDialog(options) {
    const updateHash = !options || options.updateHash !== false;
    const wasArtist = Boolean(currentArtId());
    const target = detailReturnHash || "#/";
    detailReturnHash = null;
    if (dom.dialog.open) dom.dialog.close();
    if (updateHash && wasArtist && location.hash !== target) {
      location.hash = target;
    }
  }

  function currentArtId() {
    const match = location.hash.match(/^#\/art\/([^/]+)\/?$/);
    if (!match) return null;
    try {
      return decodeURIComponent(match[1]);
    } catch (error) {
      return match[1];
    }
  }

  function parseRoute() {
    const hash = location.hash || "";
    let match = hash.match(/^#\/art\/([^/]+)\/?$/);
    if (match) {
      try {
        return { name: "art", id: decodeURIComponent(match[1]) };
      } catch (error) {
        return { name: "art", id: match[1] };
      }
    }
    match = hash.match(/^#\/map(?:\/([^/]+))?\/?$/);
    if (match) {
      let id = match[1] || null;
      if (id) {
        try {
          id = decodeURIComponent(id);
        } catch (error) {
          // keep the raw id
        }
      }
      return { name: "map", id };
    }
    if (hash === "#/dashboard" || hash === "#dashboard") {
      return { name: "dashboard", id: null };
    }
    return { name: "gallery", id: null };
  }

  function routeHash(view, id) {
    if (view === "map") return id ? `#/map/${encodeURIComponent(id)}` : "#/map";
    if (view === "dashboard") return "#/dashboard";
    return "#/";
  }

  function setView(view, options) {
    const settings = options || {};
    currentView = view;
    document.body.dataset.view = view;
    dom.galleryView.hidden = view !== "gallery";
    dom.mapView.hidden = view !== "map";
    dom.dashboardView.hidden = view !== "dashboard";
    if (dom.viewTabs) {
      dom.viewTabs.querySelectorAll(".view-tab").forEach(function (tab) {
        const active = tab.dataset.view === view;
        tab.classList.toggle("is-active", active);
        tab.setAttribute("aria-selected", String(active));
      });
    }
    if (view === "map") {
      if (mapReady) {
        DocxArtMap.setActive(true);
        requestAnimationFrame(function () {
          DocxArtMap.resize();
          if (settings.focusId) DocxArtMap.focusWork(settings.focusId);
        });
      } else if (dom.mapUnavailable) {
        dom.mapUnavailable.hidden = false;
        if (dom.mapShell) dom.mapShell.hidden = true;
      }
    } else if (mapReady) {
      DocxArtMap.setActive(false);
    }
    if (view === "dashboard") {
      if (dashboardReady) {
        DocxArtDashboard.setActive(true);
      } else if (dom.dashboardUnavailable) {
        dom.dashboardUnavailable.hidden = false;
      }
    } else if (dashboardReady) {
      DocxArtDashboard.setActive(false);
    }
    if (settings.updateHash) {
      const target = routeHash(view, settings.focusId);
      if (location.hash !== target) {
        window.history.replaceState(null, "", target);
      }
    }
  }

  function syncFromHash() {
    const route = parseRoute();
    if (route.name === "art") {
      if (!workIndex.has(route.id)) {
        closeDialog({ updateHash: false });
        window.history.replaceState(null, "", "#/");
        return;
      }
      const preserveFilters = currentView === "map" || currentView === "dashboard";
      if (!preserveFilters) setView("gallery", { updateHash: false });
      openById(route.id, {
        updateHash: false,
        preserveFilters,
        returnHash: preserveFilters
          ? currentView === "map"
            ? "#/map"
            : "#/dashboard"
          : undefined,
      });
      return;
    }
    closeDialog({ updateHash: false });
    if (route.name === "map") {
      setView("map", { updateHash: false, focusId: route.id });
      return;
    }
    if (route.name === "dashboard") {
      setView("dashboard", { updateHash: false });
      return;
    }
    setView("gallery", { updateHash: false });
  }

  function stepDetail(direction) {
    if (!dom.dialog.open || !detailId) return;
    const index = detailIndex();
    if (index < 0) return;
    const nextIndex = index + direction;
    if (nextIndex < 0 || nextIndex >= ordered.length) return;
    const next = ordered[nextIndex];
    fillDetail(next);
    location.replace(`#/art/${encodeURIComponent(next.id)}`);
  }

  dom.dialog.addEventListener("close", function () {
    document.body.classList.remove("dialog-open");
    resetZoom();
    dom.detailImage.removeAttribute("src");
    dom.detailImage.hidden = false;
    dom.detailImageFallback.hidden = true;
    detailId = null;
    const trigger = detailTrigger;
    detailTrigger = null;
    if (
      trigger &&
      trigger !== document.body &&
      trigger.isConnected &&
      typeof trigger.focus === "function"
    ) {
      trigger.focus();
    } else {
      dom.search.focus();
    }
  });

  dom.dialog.addEventListener("cancel", function (event) {
    event.preventDefault();
    closeDialog({ updateHash: true });
  });

  dom.dialog.addEventListener("click", function (event) {
    if (event.target === dom.dialog) closeDialog({ updateHash: true });
  });

  dom.detailClose.addEventListener("click", function () {
    closeDialog({ updateHash: true });
  });

  dom.detailPrev.addEventListener("click", function () {
    stepDetail(-1);
  });

  dom.detailNext.addEventListener("click", function () {
    stepDetail(1);
  });

  dom.detailImageButton.addEventListener("click", function () {
    if (!dom.detailImage.getAttribute("src")) return;
    const zoomed = dom.detailImageButton.classList.toggle("is-zoomed");
    dom.detailImageButton.setAttribute("aria-pressed", String(zoomed));
  });

  dom.detailImage.addEventListener("error", function () {
    dom.detailImage.hidden = true;
    dom.detailImageFallback.hidden = false;
    dom.detailImageButton.disabled = true;
  });

  dom.detailImage.addEventListener("load", function () {
    dom.detailImage.hidden = false;
    dom.detailImageFallback.hidden = true;
    dom.detailImageButton.disabled = false;
  });

  window.addEventListener("hashchange", syncFromHash);

  // A click opens the dialog in place; the hash keeps deep links working even
  // without JavaScript, while modified clicks keep normal browser behavior.
  dom.gallery.addEventListener("click", function (event) {
    const card = event.target.closest("a.art-card");
    if (!card) return;
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    event.preventDefault();
    openById(card.dataset.artId, { updateHash: true });
  });

  dom.gallery.addEventListener(
    "error",
    function (event) {
      if (event.target instanceof HTMLImageElement) {
        const media = event.target.closest(".card-media");
        if (media) media.classList.add("is-missing");
      }
    },
    true
  );

  // -------------------------------------------------------------------------
  // Controls

  dom.form.addEventListener("submit", function (event) {
    event.preventDefault();
  });

  dom.search.addEventListener("input", function () {
    state.query = dom.search.value;
    applyFilters();
  });

  dom.collection.addEventListener("change", function () {
    state.collection = dom.collection.value;
    applyFilters();
  });

  dom.decade.addEventListener("change", function () {
    state.decade = dom.decade.value;
    applyFilters();
  });

  dom.tag.addEventListener("change", function () {
    state.tag = dom.tag.value;
    applyFilters();
  });

  dom.orientation.addEventListener("change", function () {
    state.orientation = dom.orientation.value;
    applyFilters();
  });

  dom.sort.addEventListener("change", function () {
    state.sort = dom.sort.value;
    applyFilters();
  });

  function resetFilters() {
    resetState({ keepSort: false });
    syncControls();
    applyFilters();
    dom.search.focus();
  }

  dom.reset.addEventListener("click", resetFilters);
  dom.emptyReset.addEventListener("click", resetFilters);

  function isEditable(target) {
    if (!(target instanceof HTMLElement)) return false;
    const tag = target.tagName;
    return (
      tag === "INPUT" ||
      tag === "TEXTAREA" ||
      tag === "SELECT" ||
      target.isContentEditable
    );
  }

  document.addEventListener("keydown", function (event) {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;

    if (event.key === "/" && !isEditable(event.target)) {
      event.preventDefault();
      if (dom.dialog.open) closeDialog({ updateHash: true });
      dom.search.focus();
      dom.search.select();
      return;
    }

    if (!dom.dialog.open && !isEditable(event.target)) {
      const shortcuts = { g: "gallery", m: "map", d: "dashboard" };
      const view = shortcuts[event.key.toLowerCase()];
      if (view) {
        event.preventDefault();
        setView(view, { updateHash: true });
        window.scrollTo({
          top: 0,
          behavior: prefersReducedMotion() ? "auto" : "smooth",
        });
        return;
      }
    }

    if (dom.dialog.open && !isEditable(event.target)) {
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        stepDetail(-1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        stepDetail(1);
      }
    }
  });

  // -------------------------------------------------------------------------
  // Analysis views

  function openFromMap(id) {
    openById(id, {
      updateHash: true,
      preserveFilters: true,
      returnHash: "#/map",
    });
  }

  function openFromDashboard(id) {
    openById(id, {
      updateHash: true,
      preserveFilters: true,
      returnHash: "#/dashboard",
    });
  }

  function filterByTag(tag) {
    if (!tag) return;
    closeDialog({ updateHash: false });
    resetState({ keepSort: true });
    state.tag = text(tag);
    syncControls();
    applyFilters();
    setView("gallery", { updateHash: true });
    scrollToGallery();
  }

  function filterByCollection(slug) {
    if (!slug) return;
    closeDialog({ updateHash: false });
    resetState({ keepSort: true });
    state.collection = text(slug);
    syncControls();
    applyFilters();
    setView("gallery", { updateHash: true });
    scrollToGallery();
  }

  function showMapCluster(clusterId) {
    setView("map", { updateHash: false });
    requestAnimationFrame(function () {
      if (!mapReady) return;
      DocxArtMap.setActive(true);
      DocxArtMap.resize();
      DocxArtMap.focusCluster(clusterId);
    });
    if (location.hash !== "#/map") {
      window.history.replaceState(null, "", "#/map");
    }
  }

  function initAnalysisViews() {
    if (analysis) {
      if (dom.analysisGenerated) {
        dom.analysisGenerated.textContent = `Vision analysis: ${formatNumber(analysis.count)} embeddings · ${formatNumber(analysis.model.dimensions)}-d ${analysis.model.name} r${analysis.model.revision}`;
      }
      if (window.DocxArtMap) {
        mapReady = DocxArtMap.init({
          analysis: analysis,
          works: works,
          collections: collectionRecords,
          byId: workIndex,
          onOpen: openFromMap,
        });
      }
      if (window.DocxArtDashboard) {
        dashboardReady = DocxArtDashboard.init({
          analysis: analysis,
          works: works,
          stats: stats,
          collections: collectionRecords,
          byIdMap: workIndex,
          formatBytes: formatBytes,
          formatNumber: formatNumber,
          formatDate: formatDate,
          onOpen: openFromDashboard,
          onFilterTag: filterByTag,
          onFilterCollection: filterByCollection,
          onShowMapCluster: showMapCluster,
        });
      }
    }
    if (!mapReady) {
      if (dom.mapUnavailable) dom.mapUnavailable.hidden = false;
      if (dom.mapShell) dom.mapShell.hidden = true;
    }
    if (!dashboardReady) {
      if (dom.dashboardUnavailable) dom.dashboardUnavailable.hidden = false;
    }
  }

  if (dom.viewTabs) {
    dom.viewTabs.addEventListener("click", function (event) {
      const tab = event.target.closest(".view-tab");
      if (!tab) return;
      const view = text(tab.dataset.view);
      if (!view) return;
      if (dom.dialog.open) closeDialog({ updateHash: false });
      setView(view, { updateHash: true });
      window.scrollTo({ top: 0, behavior: prefersReducedMotion() ? "auto" : "smooth" });
    });
  }

  if (dom.detailMap) {
    dom.detailMap.addEventListener("click", function () {
      const id = detailId;
      if (!id) return;
      closeDialog({ updateHash: false });
      setView("map", { updateHash: true, focusId: id });
    });
  }

  // -------------------------------------------------------------------------
  // Boot

  if (hasData) {
    dom.headerCount.textContent = formatNumber(
      payload.count == null ? works.length : payload.count
    );
    dom.archiveSize.textContent = formatBytes(stats.totals && stats.totals.all_bytes);
    dom.generatedAt.textContent = formatGenerated(payload.generated_at);
    dom.generatedAt.dateTime = text(payload.generated_at);
    if (Array.isArray(stats.license_counts) && stats.license_counts.length) {
      dom.licenseSummary.textContent = stats.license_counts
        .map((item) => `${formatNumber(item.count)} ${text(item.name)}`)
        .join(" · ");
    }

    buildFilters();
    renderCollections();
    initAnalysisViews();
    applyFilters();
    syncFromHash();
  } else {
    dom.warning.hidden = false;
    dom.results.textContent = "Archive data unavailable";
    dom.headerCount.textContent = "0";
    dom.empty.hidden = true;
    dom.collectionsSection.hidden = true;
    [dom.search, dom.collection, dom.decade, dom.tag, dom.orientation, dom.sort].forEach(
      function (control) {
        control.disabled = true;
      }
    );
    dom.reset.disabled = true;
  }
})();
