(function () {
  "use strict";

  const COLORS = [
    "#c65f3a",
    "#3d7a8c",
    "#8a6a2f",
    "#6a4c93",
    "#4d7c4a",
    "#a33b5c",
    "#2f6f9f",
    "#b06b2c",
    "#5b6b23",
    "#8c4a2f",
    "#3f7f74",
    "#7a4f8c",
  ];

  const state = {
    layout: "tsne",
    color: "cluster",
    size: "uniform",
    labels: true,
    zoom: 1,
    panX: 0,
    panY: 0,
    rotX: -0.28,
    rotY: 0.55,
    autoRotate: false,
    hover: null,
    selected: new Set(),
    visible: null,
    active: false,
    brush: null,
    drag: null,
    screen: [],
    frame: 0,
    lastTs: 0,
  };

  let config = null;
  let canvas = null;
  let ctx = null;
  let width = 0;
  let height = 0;
  let dpr = 1;
  let maxViews = 1;
  let maxBytes = 1;
  let collectionTitles = new Map();
  let clusterById = new Map();
  let tierByWork = new Map();
  let decadeByWork = new Map();
  let decadeValues = [];
  let tierValues = [];
  let tooltipPoint = { x: 0, y: 0 };

  function byId(id) {
    return document.getElementById(id);
  }

  function hasAnalysis() {
    return Boolean(
      config &&
        config.analysis &&
        config.analysis.points &&
        Object.keys(config.analysis.points).length
    );
  }

  function theme() {
    const style = getComputedStyle(document.documentElement);
    const read = (name, fallback) =>
      (style.getPropertyValue(name) || fallback).trim() || fallback;
    return {
      text: read("--text", "#1c1915"),
      muted: read("--muted", "#655d51"),
      line: read("--line", "#d5cab8"),
      surface: read("--surface", "#fffdf8"),
      accent: read("--accent", "#a3441d"),
      bg: read("--bg", "#f4efe5"),
    };
  }

  function hashIndex(value, modulo) {
    let hash = 2166136261;
    const text = String(value || "");
    for (let index = 0; index < text.length; index += 1) {
      hash ^= text.charCodeAt(index);
      hash = Math.imul(hash, 16777619);
    }
    return Math.abs(hash) % modulo;
  }

  function percent(value) {
    return `${Math.round(value * 100)}%`;
  }

  function formatNumber(value) {
    const number = Number(value);
    return Number.isFinite(number) ? number.toLocaleString() : "—";
  }

  function workById(id) {
    return config.byId.get(String(id)) || null;
  }

  function pointOf(work) {
    return config.analysis.points[work.id] || null;
  }

  function clusterOf(work) {
    const point = pointOf(work);
    return point ? clusterById.get(point.cluster) : null;
  }

  function paletteAccent(palette) {
    if (!Array.isArray(palette) || !palette.length) return null;
    let best = palette[0];
    let bestScore = -1;
    palette.forEach(function (hex) {
      const match = /^#?([0-9a-f]{6})$/i.exec(String(hex));
      if (!match) return;
      const value = parseInt(match[1], 16);
      const r = (value >> 16) & 255;
      const g = (value >> 8) & 255;
      const b = value & 255;
      const max = Math.max(r, g, b);
      const min = Math.min(r, g, b);
      const saturation = (max - min) / 255;
      const luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
      const score = saturation * 0.7 + (1 - Math.abs(luminance - 0.48)) * 0.3;
      if (score > bestScore) {
        bestScore = score;
        best = `#${match[1]}`;
      }
    });
    return best;
  }

  function colorOf(work) {
    if (state.color === "collection") {
      const slug = work.collections && work.collections[0] ? work.collections[0].slug : "";
      return slug ? COLORS[hashIndex(slug, COLORS.length)] : null;
    }
    if (state.color === "decade") {
      const label = work.decade || "unknown";
      const index = decadeValues.indexOf(label);
      return COLORS[(index >= 0 ? index : 0) % COLORS.length];
    }
    if (state.color === "tier") {
      const label = tierByWork.get(work.id) || "Unknown";
      const index = tierValues.indexOf(label);
      return COLORS[(index >= 0 ? index : 0) % COLORS.length];
    }
    if (state.color === "palette") {
      const metrics = config.analysis.metrics[work.id];
      return metrics ? paletteAccent(metrics.palette) : null;
    }
    const cluster = clusterOf(work);
    return cluster ? cluster.color : null;
  }

  function radiusOf(work) {
    if (state.size === "views") {
      return 2.6 + 3.4 * Math.sqrt(Math.max(0, work.viewsNumber || 0) / maxViews);
    }
    if (state.size === "bytes") {
      const bytes = Number((work.highres && work.highres.bytes) || 0);
      return 2.6 + 3.4 * Math.sqrt(Math.max(0, bytes) / maxBytes);
    }
    return 4.1;
  }

  function scaleBase() {
    return Math.min(width, height) * 0.43;
  }

  function project(point) {
    const base = scaleBase();
    if (state.layout === "3d") {
      const x = point.x;
      const y = point.y;
      const z = point.z;
      const cosY = Math.cos(state.rotY);
      const sinY = Math.sin(state.rotY);
      const cosX = Math.cos(state.rotX);
      const sinX = Math.sin(state.rotX);
      const x1 = x * cosY + z * sinY;
      const z1 = -x * sinY + z * cosY;
      const y1 = y * cosX - z1 * sinX;
      const z2 = y * sinX + z1 * cosX;
      const fov = 2.35;
      const perspective = fov / Math.max(0.6, fov - z2);
      return {
        x: width / 2 + x1 * base * state.zoom * perspective + state.panX,
        y: height / 2 - y1 * base * state.zoom * perspective + state.panY,
        depth: z2,
        perspective: perspective,
      };
    }
    const x = state.layout === "pca" ? point.px : point.x;
    const y = state.layout === "pca" ? point.py : point.y;
    return {
      x: width / 2 + x * base * state.zoom + state.panX,
      y: height / 2 - y * base * state.zoom + state.panY,
      depth: 0,
      perspective: 1,
    };
  }

  function resize() {
    if (!canvas || !state.active) return;
    const rect = canvas.parentElement.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = rect.width;
    height = rect.height;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  function drawBackground(colors) {
    ctx.clearRect(0, 0, width, height);
    ctx.save();
    ctx.strokeStyle = colors.line;
    ctx.globalAlpha = 0.35;
    ctx.lineWidth = 1;
    const step = 56;
    for (let x = (state.panX % step); x < width; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, height);
      ctx.stroke();
    }
    for (let y = (state.panY % step); y < height; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
      ctx.stroke();
    }
    ctx.restore();
  }

  function draw() {
    if (!canvas || !ctx || !hasAnalysis() || !state.active) return;
    const colors = theme();
    drawBackground(colors);
    const entries = [];
    const visible = state.visible;
    config.works.forEach(function (work) {
      const point = pointOf(work);
      if (!point) return;
      const screen = project(point);
      const isVisible = !visible || visible.has(work.id);
      const selected = state.selected.has(work.id);
      const hovered = state.hover === work.id;
      entries.push({
        work,
        point,
        screen,
        isVisible,
        selected,
        hovered,
        radius: radiusOf(work) * screen.perspective,
      });
    });
    entries.sort(function (left, right) {
      return left.screen.depth - right.screen.depth;
    });
    state.screen = entries;

    const denseSelection = state.selected.size > 40;
    let neighborIds = new Set();
    if (state.selected.size === 1) {
      const selectedId = Array.from(state.selected)[0];
      const neighbors = (config.analysis.neighbors[selectedId] || []).slice(0, 8);
      neighborIds = new Set(neighbors.map((neighbor) => neighbor.id));
      drawNeighborLines(selectedId, neighborIds, colors);
    }
    if (state.layout !== "3d") drawSelectionHull(entries);

    entries.forEach(function (entry) {
      if (!entry.isVisible && !entry.selected) return;
      const baseColor = colorOf(entry.work);
      const color = baseColor || colors.muted;
      const alpha = entry.selected ? 1 : entry.isVisible ? 0.82 : 0.09;
      const radius =
        entry.radius +
        (entry.selected ? (denseSelection ? 0.8 : 2.4) : 0) +
        (entry.hovered ? 2.6 : 0);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.arc(entry.screen.x, entry.screen.y, Math.max(1.2, radius), 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      if (entry.hovered) {
        ctx.globalAlpha = 1;
        ctx.lineWidth = 2.4;
        ctx.strokeStyle = colors.accent;
        ctx.stroke();
      } else if (entry.selected && !denseSelection) {
        ctx.globalAlpha = 1;
        ctx.lineWidth = 1.8;
        ctx.strokeStyle = colors.text;
        ctx.stroke();
      } else if (neighborIds.has(entry.work.id)) {
        ctx.globalAlpha = 0.9;
        ctx.lineWidth = 1.4;
        ctx.strokeStyle = colors.accent;
        ctx.stroke();
      } else if (state.color === "palette") {
        ctx.globalAlpha = Math.min(0.8, alpha + 0.15);
        ctx.lineWidth = 0.7;
        ctx.strokeStyle = colors.text;
        ctx.stroke();
      }
      ctx.restore();
    });

    if (state.labels && state.layout !== "3d" && state.selected.size <= 1) {
      drawLabels(colors);
    }

    if (state.brush) {
      const left = Math.min(state.brush.x0, state.brush.x1);
      const top = Math.min(state.brush.y0, state.brush.y1);
      const w = Math.abs(state.brush.x1 - state.brush.x0);
      const h = Math.abs(state.brush.y1 - state.brush.y0);
      ctx.save();
      ctx.fillStyle = colors.accent;
      ctx.globalAlpha = 0.09;
      ctx.fillRect(left, top, w, h);
      ctx.globalAlpha = 0.9;
      ctx.setLineDash([5, 4]);
      ctx.strokeStyle = colors.accent;
      ctx.lineWidth = 1.4;
      ctx.strokeRect(left, top, w, h);
      ctx.restore();
    }
    updateStatus();
  }

  function convexHull(points) {
    if (points.length < 4) return points;
    const sorted = points
      .slice()
      .sort(function (left, right) {
        return left[0] - right[0] || left[1] - right[1];
      });
    const cross = function (origin, a, b) {
      return (
        (a[0] - origin[0]) * (b[1] - origin[1]) -
        (a[1] - origin[1]) * (b[0] - origin[0])
      );
    };
    const lower = [];
    sorted.forEach(function (point) {
      while (
        lower.length >= 2 &&
        cross(lower[lower.length - 2], lower[lower.length - 1], point) <= 0
      ) {
        lower.pop();
      }
      lower.push(point);
    });
    const upper = [];
    sorted
      .slice()
      .reverse()
      .forEach(function (point) {
        while (
          upper.length >= 2 &&
          cross(upper[upper.length - 2], upper[upper.length - 1], point) <= 0
        ) {
          upper.pop();
        }
        upper.push(point);
      });
    lower.pop();
    upper.pop();
    return lower.concat(upper);
  }

  function drawSelectionHull(entries) {
    if (state.selected.size < 4) return;
    const selected = entries.filter(function (entry) {
      return entry.selected && entry.isVisible;
    });
    if (selected.length < 4) return;
    const clusterIds = new Set(
      selected.map(function (entry) {
        return entry.point.cluster;
      })
    );
    if (clusterIds.size !== 1) return;
    const hull = convexHull(
      selected.map(function (entry) {
        return [entry.screen.x, entry.screen.y];
      })
    );
    if (hull.length < 3) return;
    const cluster = clusterById.get(selected[0].point.cluster);
    ctx.save();
    ctx.beginPath();
    hull.forEach(function (point, index) {
      if (index === 0) ctx.moveTo(point[0], point[1]);
      else ctx.lineTo(point[0], point[1]);
    });
    ctx.closePath();
    ctx.fillStyle = (cluster && cluster.color) || "#777777";
    ctx.globalAlpha = 0.1;
    ctx.fill();
    ctx.globalAlpha = 0.36;
    ctx.strokeStyle = (cluster && cluster.color) || "#777777";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.restore();
  }

  function drawNeighborLines(selectedId, neighborIds, colors) {
    const byWork = new Map();
    state.screen.forEach(function (entry) {
      byWork.set(entry.work.id, entry);
    });
    const selected = byWork.get(selectedId);
    if (!selected) return;
    ctx.save();
    ctx.strokeStyle = colors.accent;
    ctx.globalAlpha = 0.28;
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 4]);
    neighborIds.forEach(function (id) {
      const other = byWork.get(id);
      if (!other) return;
      ctx.beginPath();
      ctx.moveTo(selected.screen.x, selected.screen.y);
      ctx.lineTo(other.screen.x, other.screen.y);
      ctx.stroke();
    });
    ctx.restore();
  }

  function drawLabels(colors) {
    const clusters = config.analysis.clusters || [];
    const boxes = [];
    clusters.forEach(function (cluster) {
      const point =
        state.layout === "pca"
          ? { x: cluster.pca_center[0], y: cluster.pca_center[1] }
          : { x: cluster.center[0], y: cluster.center[1] };
      const screen = project(point);
      const label = String(cluster.label || `Cluster ${cluster.id + 1}`).slice(0, 28);
      ctx.save();
      ctx.font = "600 10.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
      const metrics = ctx.measureText(label);
      const boxWidth = metrics.width + 12;
      const boxHeight = 18;
      let left = screen.x - boxWidth / 2;
      let top = screen.y - boxHeight - 7;
      left = Math.max(4, Math.min(width - boxWidth - 4, left));
      top = Math.max(4, Math.min(height - boxHeight - 4, top));
      let collision = true;
      let attempts = 0;
      while (collision && attempts < 8) {
        collision = boxes.some(function (box) {
          return (
            left < box.left + box.width &&
            left + boxWidth > box.left &&
            top < box.top + box.height &&
            top + boxHeight > box.top
          );
        });
        if (collision) {
          top += boxHeight + 3;
          if (top + boxHeight > height - 4) {
            top = 4;
            left += boxWidth + 4;
          }
          attempts += 1;
        }
      }
      boxes.push({ left, top, width: boxWidth, height: boxHeight });
      ctx.globalAlpha = 0.82;
      ctx.fillStyle = colors.surface;
      ctx.fillRect(left, top, boxWidth, boxHeight);
      ctx.globalAlpha = 0.95;
      ctx.fillStyle = cluster.color || colors.accent;
      ctx.fillRect(left, top, 3, boxHeight);
      ctx.fillStyle = colors.text;
      ctx.textBaseline = "middle";
      ctx.fillText(label, left + 8, top + boxHeight / 2 + 0.5);
      ctx.restore();
    });
  }

  function nearestAt(x, y) {
    let best = null;
    let bestDistance = Infinity;
    for (let index = state.screen.length - 1; index >= 0; index -= 1) {
      const entry = state.screen[index];
      if (!entry.isVisible && !entry.selected) continue;
      const distance = Math.hypot(entry.screen.x - x, entry.screen.y - y);
      if (distance <= Math.max(9, entry.radius + 5) && distance < bestDistance) {
        best = entry;
        bestDistance = distance;
      }
    }
    return best;
  }

  function selectWork(id, additive) {
    const key = String(id);
    if (additive) {
      if (state.selected.has(key)) state.selected.delete(key);
      else state.selected.add(key);
    } else {
      state.selected.clear();
      state.selected.add(key);
    }
    renderSidebar();
    draw();
  }

  function selectIds(ids, additive) {
    if (!additive) state.selected.clear();
    ids.forEach(function (id) {
      if (config.byId.has(String(id))) state.selected.add(String(id));
    });
    renderSidebar();
    draw();
  }

  function clearSelection() {
    state.selected.clear();
    renderSidebar();
    draw();
  }

  function selectCluster(clusterId) {
    const ids = config.works
      .filter(function (work) {
        const point = pointOf(work);
        return point && point.cluster === clusterId;
      })
      .map(function (work) {
        return work.id;
      });
    selectIds(ids, false);
    fitToIds(ids);
  }

  function fitToIds(ids) {
    if (state.layout === "3d") {
      state.zoom = 1;
      state.panX = 0;
      state.panY = 0;
      draw();
      return;
    }
    const points = ids
      .map(function (id) {
        return config.analysis.points[id];
      })
      .filter(Boolean)
      .map(function (point) {
        return state.layout === "pca"
          ? { x: point.px, y: point.py }
          : { x: point.x, y: point.y };
      });
    if (!points.length) return;
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    points.forEach(function (point) {
      minX = Math.min(minX, point.x);
      maxX = Math.max(maxX, point.x);
      minY = Math.min(minY, point.y);
      maxY = Math.max(maxY, point.y);
    });
    const centerX = (minX + maxX) / 2;
    const centerY = (minY + maxY) / 2;
    const span = Math.max(maxX - minX, maxY - minY, 0.2);
    state.zoom = Math.max(0.5, Math.min(5, 1.45 / span));
    state.panX = -centerX * scaleBase() * state.zoom;
    state.panY = centerY * scaleBase() * state.zoom;
    draw();
  }

  function fitAll() {
    const ids = config.works.map(function (work) {
      return work.id;
    });
    if (state.layout === "3d") {
      resetView();
      return;
    }
    const visibleIds = state.visible
      ? ids.filter(function (id) {
          return state.visible.has(id);
        })
      : ids;
    fitToIds(visibleIds.length ? visibleIds : ids);
  }

  function resetView() {
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    state.rotX = -0.28;
    state.rotY = 0.55;
    draw();
  }

  function focusWork(id) {
    const work = workById(id);
    if (!work) return;
    selectWork(work.id, false);
    const point = pointOf(work);
    if (!point || state.layout === "3d") {
      draw();
      return;
    }
    const x = state.layout === "pca" ? point.px : point.x;
    const y = state.layout === "pca" ? point.py : point.y;
    state.zoom = Math.max(state.zoom, 1.35);
    state.panX = -x * scaleBase() * state.zoom;
    state.panY = y * scaleBase() * state.zoom;
    draw();
  }

  function focusCluster(id) {
    selectCluster(Number(id));
  }

  function setVisibleIds(ids) {
    state.visible = ids ? new Set(ids.map(String)) : null;
    draw();
  }

  function updateStatus() {
    if (!config) return;
    const total = config.works.length;
    const visibleCount = state.visible
      ? config.works.filter(function (work) {
          return state.visible.has(work.id);
        }).length
      : total;
    const status = byId("map-status");
    if (status) {
      const layoutLabel =
        state.layout === "pca" ? "PCA 2D" : state.layout === "3d" ? "PCA 3D" : "t-SNE 2D";
      status.textContent = `${formatNumber(visibleCount)} visible · ${formatNumber(total)} works · ${layoutLabel} · cosine neighbors`;
    }
    const count = byId("map-selection-count");
    if (count) count.textContent = String(state.selected.size);
  }

  function showTooltip(entry, event) {
    const tooltip = byId("map-tooltip");
    if (!tooltip) return;
    if (!entry) {
      tooltip.hidden = true;
      return;
    }
    const work = entry.work;
    const cluster = clusterOf(work);
    tooltip.replaceChildren();
    const image = document.createElement("img");
    image.src = (work.thumb && work.thumb.file) || "";
    image.alt = "";
    image.loading = "lazy";
    const body = document.createElement("div");
    body.className = "map-tooltip-body";
    const title = document.createElement("strong");
    title.textContent = work.title;
    const meta = document.createElement("span");
    meta.textContent = [
      work.year || "undated",
      cluster ? cluster.label : "unclustered",
      work.highres && work.highres.tier ? work.highres.tier : "",
    ]
      .filter(Boolean)
      .join(" · ");
    const detail = document.createElement("span");
    detail.className = "muted";
    detail.textContent = [
      work.viewsNumber ? `${formatNumber(work.viewsNumber)} views` : "",
      work.highres && work.highres.width
        ? `${formatNumber(work.highres.width)} × ${formatNumber(work.highres.height)}`
        : "",
    ]
      .filter(Boolean)
      .join(" · ");
    body.append(title, meta, detail);
    tooltip.append(image, body);
    const stage = canvas.parentElement.getBoundingClientRect();
    tooltip.hidden = false;
    const widthLimit = 280;
    let left = event.clientX - stage.left + 16;
    let top = event.clientY - stage.top + 16;
    if (left + widthLimit > stage.width) left = Math.max(8, left - widthLimit - 28);
    if (top + 110 > stage.height) top = Math.max(8, stage.height - 116);
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  }

  function renderSidebar() {
    const list = byId("map-selection-list");
    const hint = byId("map-selection-hint");
    const neighborsSection = byId("map-neighbors");
    const neighborsList = byId("map-neighbor-list");
    if (!list) return;
    const selected = Array.from(state.selected)
      .map(workById)
      .filter(Boolean);
    list.replaceChildren();
    if (hint) {
      hint.textContent = selected.length
        ? "Open a work, or inspect the nearest neighbours in the same embedding."
        : "Click a point to see the work and its nearest neighbours. Shift-drag to select a region.";
    }
    if (!selected.length) {
      if (neighborsSection) neighborsSection.hidden = true;
      return;
    }
    const shown = selected.slice(0, 12);
    shown.forEach(function (work) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "map-pick";
      const image = document.createElement("img");
      image.src = (work.thumb && work.thumb.file) || "";
      image.alt = "";
      image.loading = "lazy";
      const body = document.createElement("span");
      const title = document.createElement("strong");
      title.textContent = work.title;
      const meta = document.createElement("span");
      const cluster = clusterOf(work);
      meta.textContent = [work.year || "", cluster ? cluster.label : ""]
        .filter(Boolean)
        .join(" · ");
      body.append(title, meta);
      button.append(image, body);
      button.addEventListener("click", function () {
        config.onOpen(work.id, { fromMap: true });
      });
      list.append(button);
    });
    if (selected.length > shown.length) {
      const more = document.createElement("p");
      more.className = "muted";
      more.textContent = `+${formatNumber(selected.length - shown.length)} more selected`;
      list.append(more);
    }

    if (neighborsSection && neighborsList) {
      if (selected.length !== 1) {
        neighborsSection.hidden = true;
      } else {
        const work = selected[0];
        const neighbors = (config.analysis.neighbors[work.id] || []).slice(0, 8);
        neighborsSection.hidden = neighbors.length === 0;
        neighborsList.replaceChildren();
        neighbors.forEach(function (neighbor) {
          const other = workById(neighbor.id);
          if (!other) return;
          const button = document.createElement("button");
          button.type = "button";
          button.className = "map-neighbor";
          const image = document.createElement("img");
          image.src = (other.thumb && other.thumb.file) || "";
          image.alt = "";
          image.loading = "lazy";
          const body = document.createElement("span");
          const title = document.createElement("strong");
          title.textContent = other.title;
          const score = document.createElement("span");
          score.className = "map-score";
          score.textContent = percent(neighbor.score);
          body.append(title, score);
          button.append(image, body);
          button.addEventListener("click", function () {
            config.onOpen(other.id, { fromMap: true });
          });
          neighborsList.append(button);
        });
      }
    }
    updateStatus();
  }

  function renderLegend() {
    const legend = byId("map-legend");
    if (!legend) return;
    legend.replaceChildren();
    const rows = [];
    if (state.color === "cluster") {
      (config.analysis.clusters || []).forEach(function (cluster) {
        rows.push({
          color: cluster.color,
          label: cluster.label,
          count: cluster.size,
          action: function () {
            focusCluster(cluster.id);
          },
        });
      });
    } else if (state.color === "collection") {
      (config.collections || []).forEach(function (collection) {
        const slug = collection.slug;
        rows.push({
          color: COLORS[hashIndex(slug, COLORS.length)],
          label: collection.title || slug,
          count: collection.count,
        });
      });
      const uncollected = config.works.filter(function (work) {
        return !work.collections || work.collections.length === 0;
      }).length;
      if (uncollected) {
        rows.push({
          color: theme().muted,
          label: "Uncollected",
          count: uncollected,
        });
      }
    } else if (state.color === "decade") {
      decadeValues.forEach(function (label) {
        const index = decadeValues.indexOf(label);
        rows.push({
          color: COLORS[index % COLORS.length],
          label,
          count: config.works.filter(function (work) {
            return (work.decade || "unknown") === label;
          }).length,
        });
      });
    } else if (state.color === "tier") {
      tierValues.forEach(function (label) {
        const index = tierValues.indexOf(label);
        rows.push({
          color: COLORS[index % COLORS.length],
          label,
          count: config.works.filter(function (work) {
            return (tierByWork.get(work.id) || "Unknown") === label;
          }).length,
        });
      });
    } else {
      rows.push({
        color: "linear-gradient(90deg, #c65f3a, #3d7a8c, #8a6a2f, #6a4c93)",
        label: "Each point uses the work's dominant palette colour",
        count: null,
      });
    }
    rows.slice(0, 14).forEach(function (row) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "legend-row";
      if (!row.action) button.classList.add("is-static");
      const swatch = document.createElement("span");
      swatch.className = "legend-swatch";
      swatch.style.background = row.color;
      const label = document.createElement("span");
      label.textContent = row.label;
      const count = document.createElement("span");
      count.className = "legend-count";
      count.textContent = row.count == null ? "" : formatNumber(row.count);
      button.append(swatch, label, count);
      if (row.action) button.addEventListener("click", row.action);
      legend.append(button);
    });
  }

  function setLayout(layout) {
    state.layout = layout;
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    const auto = byId("map-auto");
    if (auto) auto.hidden = layout !== "3d";
    if (layout !== "3d") {
      state.autoRotate = false;
      if (auto) auto.setAttribute("aria-pressed", "false");
    }
    draw();
  }

  function schedule() {
    if (state.frame) return;
    state.frame = requestAnimationFrame(function () {
      state.frame = 0;
      draw();
    });
  }

  function autoTick(timestamp) {
    if (!state.active) return;
    if (state.layout === "3d" && state.autoRotate) {
      const delta = state.lastTs ? Math.min(64, timestamp - state.lastTs) : 16;
      state.lastTs = timestamp;
      state.rotY += delta * 0.00016;
      draw();
      requestAnimationFrame(autoTick);
    } else {
      state.lastTs = 0;
    }
  }

  function toggleAutoRotate() {
    if (state.layout !== "3d") return;
    state.autoRotate = !state.autoRotate;
    const button = byId("map-auto");
    if (button) button.setAttribute("aria-pressed", String(state.autoRotate));
    if (state.autoRotate) requestAnimationFrame(autoTick);
  }

  function pointerPosition(event) {
    const rect = canvas.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }

  function onPointerDown(event) {
    if (event.button !== 0 && event.button !== 2) return;
    const point = pointerPosition(event);
    const brush = event.shiftKey || event.button === 2;
    const rotate = state.layout === "3d" && !brush;
    state.drag = {
      x: point.x,
      y: point.y,
      startX: point.x,
      startY: point.y,
      moved: false,
      mode: brush ? "brush" : rotate ? "rotate" : "pan",
    };
    if (brush) {
      state.brush = { x0: point.x, y0: point.y, x1: point.x, y1: point.y };
    }
    try {
      canvas.setPointerCapture(event.pointerId);
    } catch (error) {
      // Synthetic or older pointer implementations may not support capture.
    }
    canvas.focus();
    event.preventDefault();
  }

  function onPointerMove(event) {
    const point = pointerPosition(event);
    if (state.drag) {
      const drag = state.drag;
      const dx = point.x - drag.x;
      const dy = point.y - drag.y;
      if (Math.abs(point.x - drag.startX) + Math.abs(point.y - drag.startY) > 3) {
        drag.moved = true;
      }
      if (drag.mode === "pan") {
        state.panX += dx;
        state.panY += dy;
        drag.x = point.x;
        drag.y = point.y;
        showTooltip(null, event);
        draw();
      } else if (drag.mode === "rotate") {
        state.rotY += dx * 0.008;
        state.rotX = Math.max(-1.2, Math.min(1.2, state.rotX + dy * 0.006));
        drag.x = point.x;
        drag.y = point.y;
        draw();
      } else if (drag.mode === "brush" && state.brush) {
        state.brush.x1 = point.x;
        state.brush.y1 = point.y;
        showTooltip(null, event);
        draw();
      }
      return;
    }
    const entry = nearestAt(point.x, point.y);
    if (entry) {
      if (state.hover !== entry.work.id) {
        state.hover = entry.work.id;
        draw();
      }
      showTooltip(entry, event);
      canvas.style.cursor = "pointer";
    } else {
      if (state.hover) {
        state.hover = null;
        draw();
      }
      showTooltip(null, event);
      canvas.style.cursor = state.layout === "3d" ? "grab" : "crosshair";
    }
  }

  function onPointerUp(event) {
    if (!state.drag) return;
    const drag = state.drag;
    state.drag = null;
    const point = pointerPosition(event);
    if (drag.mode === "brush" && state.brush) {
      const left = Math.min(state.brush.x0, state.brush.x1);
      const right = Math.max(state.brush.x0, state.brush.x1);
      const top = Math.min(state.brush.y0, state.brush.y1);
      const bottom = Math.max(state.brush.y0, state.brush.y1);
      state.brush = null;
      if (right - left > 4 || bottom - top > 4) {
        const ids = state.screen
          .filter(function (entry) {
            return (
              entry.isVisible &&
              entry.screen.x >= left &&
              entry.screen.x <= right &&
              entry.screen.y >= top &&
              entry.screen.y <= bottom
            );
          })
          .map(function (entry) {
            return entry.work.id;
          });
        selectIds(ids, event.shiftKey && drag.moved ? true : false);
      } else {
        draw();
      }
      return;
    }
    if (!drag.moved && drag.mode !== "rotate") {
      const entry = nearestAt(point.x, point.y);
      if (entry) {
        selectWork(entry.work.id, event.shiftKey || event.metaKey);
      } else if (!event.shiftKey) {
        clearSelection();
      }
    } else if (!drag.moved && drag.mode === "rotate") {
      const entry = nearestAt(point.x, point.y);
      if (entry) selectWork(entry.work.id, event.shiftKey || event.metaKey);
    }
    draw();
  }

  function onWheel(event) {
    event.preventDefault();
    const point = pointerPosition(event);
    const beforeX = (point.x - width / 2 - state.panX) / state.zoom;
    const beforeY = (point.y - height / 2 - state.panY) / state.zoom;
    const factor = Math.exp(-event.deltaY * 0.0014);
    state.zoom = Math.max(0.35, Math.min(8, state.zoom * factor));
    state.panX = point.x - width / 2 - beforeX * state.zoom;
    state.panY = point.y - height / 2 - beforeY * state.zoom;
    showTooltip(null, event);
    draw();
  }

  function onKeyDown(event) {
    if (!state.active) return;
    const step = 28;
    if (event.key === "ArrowLeft") {
      state.panX += step;
      event.preventDefault();
    } else if (event.key === "ArrowRight") {
      state.panX -= step;
      event.preventDefault();
    } else if (event.key === "ArrowUp") {
      state.panY += step;
      event.preventDefault();
    } else if (event.key === "ArrowDown") {
      state.panY -= step;
      event.preventDefault();
    } else if (event.key === "+" || event.key === "=") {
      state.zoom = Math.min(8, state.zoom * 1.15);
      event.preventDefault();
    } else if (event.key === "-" || event.key === "_") {
      state.zoom = Math.max(0.35, state.zoom / 1.15);
      event.preventDefault();
    } else if (event.key === "0" || event.key === "Home") {
      resetView();
      event.preventDefault();
    } else if (event.key === "Escape") {
      clearSelection();
      event.preventDefault();
    } else if (event.key === "Enter" && state.selected.size === 1) {
      const id = Array.from(state.selected)[0];
      config.onOpen(id, { fromMap: true });
      event.preventDefault();
    } else {
      return;
    }
    draw();
  }

  function setActive(active) {
    state.active = active;
    if (active) {
      requestAnimationFrame(function () {
        resize();
        renderLegend();
        renderSidebar();
        draw();
      });
    } else {
      state.autoRotate = false;
      state.lastTs = 0;
      const button = byId("map-auto");
      if (button) button.setAttribute("aria-pressed", "false");
    }
  }

  function init(options) {
    config = options;
    canvas = byId("embedding-map");
    if (!canvas || !hasAnalysis()) return false;
    ctx = canvas.getContext("2d");
    canvas.setAttribute(
      "aria-label",
      `Interactive visual embedding map of ${config.works.length} artworks. Use arrow keys to pan, plus and minus to zoom, zero to reset, Escape to clear the selection.`
    );
    maxViews = Math.max(
      1,
      ...config.works.map(function (work) {
        return work.viewsNumber || 0;
      })
    );
    maxBytes = Math.max(
      1,
      ...config.works.map(function (work) {
        return Number((work.highres && work.highres.bytes) || 0);
      })
    );
    (config.collections || []).forEach(function (collection) {
      collectionTitles.set(collection.slug, collection.title || collection.slug);
    });
    (config.analysis.clusters || []).forEach(function (cluster) {
      clusterById.set(cluster.id, cluster);
    });
    config.works.forEach(function (work) {
      const point = pointOf(work);
      if (!point) return;
      tierByWork.set(work.id, (work.highres && work.highres.tier) || "Unknown");
      decadeByWork.set(work.id, work.decade || "unknown");
    });
    decadeValues = Array.from(new Set(decadeByWork.values())).sort();
    tierValues = Array.from(new Set(tierByWork.values())).sort(function (a, b) {
      const countA = config.works.filter(function (work) {
        return (tierByWork.get(work.id) || "Unknown") === a;
      }).length;
      const countB = config.works.filter(function (work) {
        return (tierByWork.get(work.id) || "Unknown") === b;
      }).length;
      return countB - countA || a.localeCompare(b);
    });

    const layout = byId("map-layout");
    const color = byId("map-color");
    const size = byId("map-size");
    const labels = byId("map-labels");
    if (layout) layout.addEventListener("change", () => setLayout(layout.value));
    if (color) {
      color.addEventListener("change", function () {
        state.color = color.value;
        renderLegend();
        draw();
      });
    }
    if (size) {
      size.addEventListener("change", function () {
        state.size = size.value;
        draw();
      });
    }
    if (labels) {
      labels.addEventListener("change", function () {
        state.labels = labels.checked;
        draw();
      });
    }
    const bind = (id, handler) => {
      const element = byId(id);
      if (element) element.addEventListener("click", handler);
    };
    bind("map-reset", resetView);
    bind("map-fit", fitAll);
    bind("map-clear", clearSelection);
    bind("map-select-visible", function () {
      const ids = state.visible
        ? Array.from(state.visible)
        : config.works.map(function (work) {
            return work.id;
          });
      selectIds(ids, false);
    });
    bind("map-auto", toggleAutoRotate);
    canvas.addEventListener("pointerdown", onPointerDown);
    canvas.addEventListener("pointermove", onPointerMove);
    canvas.addEventListener("pointerup", onPointerUp);
    canvas.addEventListener("pointercancel", onPointerUp);
    canvas.addEventListener("pointerleave", function () {
      if (!state.drag) {
        state.hover = null;
        showTooltip(null, { clientX: 0, clientY: 0 });
        draw();
      }
    });
    canvas.addEventListener("wheel", onWheel, { passive: false });
    canvas.addEventListener("keydown", onKeyDown);
    canvas.addEventListener("dblclick", resetView);
    canvas.addEventListener("contextmenu", function (event) {
      event.preventDefault();
    });
    window.addEventListener("resize", schedule);
    if (window.ResizeObserver) {
      new ResizeObserver(schedule).observe(canvas.parentElement);
    }
    window.addEventListener("docxart:theme", function () {
      renderLegend();
      draw();
    });
    renderLegend();
    renderSidebar();
    return true;
  }

  window.DocxArtMap = {
    init: init,
    resize: resize,
    setActive: setActive,
    setVisibleIds: setVisibleIds,
    focusWork: focusWork,
    focusCluster: focusCluster,
    clearSelection: clearSelection,
    selectIds: selectIds,
  };
})();
