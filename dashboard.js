(function () {
  "use strict";

  let config = null;
  let analysis = null;
  let timelineCanvas = null;
  let timelineWrap = null;
  let timelineTip = null;
  let timelineData = [];
  let timelineActive = false;
  let timelineFrame = 0;

  function byId(id) {
    return document.getElementById(id);
  }

  function formatNumber(value) {
    return config ? config.formatNumber(value) : String(value);
  }

  function formatBytes(value) {
    return config ? config.formatBytes(value) : String(value);
  }

  function make(tag, className, textValue) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (textValue != null) element.textContent = textValue;
    return element;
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
    };
  }

  function thumbFor(work) {
    return (work && work.thumb && work.thumb.file) || "";
  }

  function workById(id) {
    return config.byIdMap.get(String(id)) || null;
  }

  function renderKpis() {
    const container = byId("dashboard-kpis");
    if (!container) return;
    const aggregates = analysis.aggregates || {};
    const tiers = aggregates.tiers || {};
    const total = analysis.count || config.works.length;
    const fourK = tiers["X-Large 4K"] || 0;
    const duplicates = (analysis.duplicates && analysis.duplicates.groups) || [];
    const metrics = aggregates.metrics_summary || {};
    const years = config.stats.years || {};
    const cards = [
      {
        label: "Works",
        value: formatNumber(total),
        detail: `${formatNumber(config.stats.image_count || total)} high-res files`,
      },
      {
        label: "Archive",
        value: formatBytes((config.stats.totals || {}).all_bytes),
        detail: `${formatBytes((config.stats.totals || {}).highres_bytes)} high-res`,
      },
      {
        label: "4K share",
        value: `${Math.round((fourK / Math.max(total, 1)) * 100)}%`,
        detail: `${formatNumber(fourK)} of ${formatNumber(total)} works`,
      },
      {
        label: "Visual clusters",
        value: formatNumber((analysis.clusters || []).length),
        detail: `k-means on ${analysis.model.dimensions}-d embeddings`,
      },
      {
        label: "Duplicate review",
        value: formatNumber(duplicates.length),
        detail: duplicates.length ? "hash + embedding agreement" : "none detected",
      },
      {
        label: "Date span",
        value:
          years.min && years.max ? `${years.min}–${years.max}` : "unknown",
        detail: `${formatNumber((aggregates.timeline || []).length)} calendar years`,
      },
      {
        label: "Median file",
        value: `${Number(metrics.median_mb || 0).toFixed(1)} MB`,
        detail: `${Number(metrics.total_mb || 0).toFixed(0)} MB archived`,
      },
      {
        label: "Ink coverage",
        value: `${Math.round(Number(metrics.ink || 0) * 100)}%`,
        detail: `avg brightness ${Math.round(Number(metrics.brightness || 0) * 100)}%`,
      },
    ];
    container.replaceChildren();
    cards.forEach(function (card) {
      const element = make("article", "kpi");
      element.append(
        make("span", "kpi-label", card.label),
        make("strong", "kpi-value", card.value),
        make("span", "kpi-detail", card.detail)
      );
      container.append(element);
    });
  }

  function barList(container, rows, options) {
    if (!container) return;
    const settings = options || {};
    const max = Math.max(
      1,
      ...rows.map(function (row) {
        return Number(row.count) || 0;
      })
    );
    const total = rows.reduce(function (sum, row) {
      return sum + (Number(row.count) || 0);
    }, 0);
    container.replaceChildren();
    rows.forEach(function (row) {
      const element = document.createElement(settings.onClick ? "button" : "div");
      element.className = "bar-row";
      if (settings.onClick) {
        element.type = "button";
        element.addEventListener("click", function () {
          settings.onClick(row);
        });
      }
      const label = make("span", "bar-label", row.label);
      const value = make(
        "span",
        "bar-value",
        `${formatNumber(row.count)}${total ? ` · ${Math.round((row.count / total) * 100)}%` : ""}`
      );
      const track = make("span", "bar-track");
      const fill = make("span", "bar-fill");
      fill.style.width = `${Math.max(2, (Number(row.count) / max) * 100)}%`;
      if (row.color) fill.style.background = row.color;
      track.append(fill);
      element.append(label, value, track);
      container.append(element);
    });
  }

  function renderBars() {
    const aggregates = analysis.aggregates || {};
    barList(
      byId("chart-tags"),
      (aggregates.tag_counts || []).slice(0, 14).map(function (item) {
        return { label: item.tag, count: item.count };
      }),
      {
        onClick: function (row) {
          config.onFilterTag(row.label);
        },
      }
    );
    const collectionCounts = aggregates.collections || {};
    barList(
      byId("chart-collections"),
      (config.collections || [])
        .map(function (collection) {
          return {
            label: collection.title || collection.slug,
            count: collectionCounts[collection.slug] || collection.count || 0,
          };
        })
        .sort(function (a, b) {
          return b.count - a.count;
        }),
      {
        onClick: function (row) {
          const collection = (config.collections || []).find(function (item) {
            return (item.title || item.slug) === row.label;
          });
          if (collection) config.onFilterCollection(collection.slug);
        },
      }
    );
    const tierColors = {
      "X-Large 4K": "#3d7a8c",
      "X-Large 3K": "#4d7c4a",
      "Large 2048": "#8a6a2f",
      "Large 1600": "#b06b2c",
      Large: "#a33b5c",
      "Medium 640": "#7a4f8c",
      Original: "#6a4c93",
    };
    barList(
      byId("chart-tiers"),
      Object.entries(aggregates.tiers || {})
        .map(function ([label, count]) {
          return { label, count, color: tierColors[label] };
        })
        .sort(function (a, b) {
          return b.count - a.count;
        })
    );
  }

  function renderOrientation() {
    const container = byId("chart-orientation");
    if (!container) return;
    const counts = (analysis.aggregates || {}).orientation || {};
    const labels = {
      landscape: "Landscape",
      portrait: "Portrait",
      square: "Square",
      unknown: "Unknown",
    };
    const colors = {
      landscape: "#3d7a8c",
      portrait: "#c65f3a",
      square: "#8a6a2f",
      unknown: "#7a7065",
    };
    const rows = Object.entries(counts).filter(function (entry) {
      return entry[1] > 0;
    });
    const total = rows.reduce(function (sum, entry) {
      return sum + entry[1];
    }, 0);
    let current = 0;
    const stops = rows.map(function ([key, count]) {
      const start = (current / Math.max(total, 1)) * 360;
      current += count;
      const end = (current / Math.max(total, 1)) * 360;
      return `${colors[key] || "#777"} ${start}deg ${end}deg`;
    });
    container.replaceChildren();
    const donut = make("div", "donut");
    donut.style.background = `conic-gradient(${stops.join(", ")})`;
    donut.append(make("span", "donut-center", formatNumber(total)));
    const legend = make("div", "donut-legend");
    rows.forEach(function ([key, count]) {
      const row = make("div", "donut-row");
      const swatch = make("span", "legend-swatch");
      swatch.style.background = colors[key] || "#777";
      row.append(
        swatch,
        make("span", "", labels[key] || key),
        make(
          "span",
          "donut-value",
          `${formatNumber(count)} · ${Math.round((count / Math.max(total, 1)) * 100)}%`
        )
      );
      legend.append(row);
    });
    container.append(donut, legend);
  }

  function renderClusters() {
    const container = byId("cluster-grid");
    if (!container) return;
    const points = analysis.points || {};
    container.replaceChildren();
    (analysis.clusters || []).forEach(function (cluster) {
      const members = config.works.filter(function (work) {
        const point = points[work.id];
        return point && point.cluster === cluster.id;
      });
      const metrics = analysis.metrics || {};
      const preview = members
        .slice()
        .sort(function (left, right) {
          const leftMetric = metrics[left.id] || {};
          const rightMetric = metrics[right.id] || {};
          return (
            Number(rightMetric.ink || 0) - Number(leftMetric.ink || 0) ||
            Number(rightMetric.contrast || 0) - Number(leftMetric.contrast || 0)
          );
        })
        .slice(0, 3);
      const card = document.createElement("button");
      card.type = "button";
      card.className = "cluster-card";
      card.style.setProperty("--cluster-color", cluster.color);
      card.addEventListener("click", function () {
        config.onShowMapCluster(cluster.id);
      });
      const previewRow = make("span", "cluster-thumbs");
      preview.forEach(function (work) {
        const image = document.createElement("img");
        image.src = thumbFor(work);
        image.alt = "";
        image.decoding = "async";
        previewRow.append(image);
      });
      const body = make("span", "cluster-body");
      body.append(
        make("span", "cluster-label", cluster.label),
        make(
          "span",
          "cluster-meta",
          `${formatNumber(cluster.size)} works · ${cluster.collection ? cluster.collection.title : "mixed collection"}`
        )
      );
      if (cluster.tags && cluster.tags.length) {
        const tags = make("span", "cluster-tags", cluster.tags.slice(0, 3).join(" · "));
        body.append(tags);
      }
      card.append(previewRow, body);
      container.append(card);
    });
  }

  function miniWork(work, scoreLabel) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "rank-row";
    const image = document.createElement("img");
    image.src = thumbFor(work);
    image.alt = "";
    image.loading = "lazy";
    const body = make("span", "rank-body");
    body.append(make("strong", "", work.title));
    body.append(
      make(
        "span",
        "muted",
        [work.year || "", work.highres && work.highres.tier ? work.highres.tier : ""]
          .filter(Boolean)
          .join(" · ")
      )
    );
    if (scoreLabel) {
      const score = make("span", "rank-score", scoreLabel);
      button.append(image, body, score);
    } else {
      button.append(image, body);
    }
    button.addEventListener("click", function () {
      config.onOpen(work.id);
    });
    return button;
  }

  function renderPairs() {
    const container = byId("pair-list");
    if (!container) return;
    container.replaceChildren();
    (analysis.closest_pairs || []).slice(0, 12).forEach(function (pair) {
      const left = workById(pair.a);
      const right = workById(pair.b);
      if (!left || !right) return;
      const row = document.createElement("button");
      row.type = "button";
      row.className = "pair-row";
      const thumbs = make("span", "pair-thumbs");
      [left, right].forEach(function (work) {
        const image = document.createElement("img");
        image.src = thumbFor(work);
        image.alt = "";
        image.loading = "lazy";
        thumbs.append(image);
      });
      const body = make("span", "pair-body");
      body.append(
        make("strong", "", `${left.title} ↔ ${right.title}`),
        make("span", "muted", `${Math.round(pair.score * 100)}% cosine similarity`)
      );
      row.append(thumbs, body);
      row.addEventListener("click", function () {
        config.onOpen(left.id);
      });
      container.append(row);
    });
  }

  function renderOutliers() {
    const container = byId("outlier-list");
    if (!container) return;
    container.replaceChildren();
    (analysis.outliers || []).slice(0, 8).forEach(function (id) {
      const work = workById(id);
      if (work) container.append(miniWork(work));
    });
  }

  function renderDuplicates() {
    const container = byId("duplicate-list");
    if (!container) return;
    container.replaceChildren();
    const groups = (analysis.duplicates && analysis.duplicates.groups) || [];
    if (!groups.length) {
      container.append(make("p", "muted", "No average-hash groups passed the embedding similarity floor."));
      return;
    }
    groups.slice(0, 8).forEach(function (group) {
      const element = document.createElement("div");
      element.className = "duplicate-row";
      const thumbs = make("span", "duplicate-thumbs");
      group.ids.slice(0, 5).forEach(function (id) {
        const work = workById(id);
        if (!work) return;
        const image = document.createElement("img");
        image.src = thumbFor(work);
        image.alt = work.title;
        image.loading = "lazy";
        image.title = work.title;
        thumbs.append(image);
      });
      const body = make("span", "duplicate-body");
      body.append(
        make(
          "strong",
          "",
          `${group.size} works · hash distance ${group.distance}`
        ),
        make(
          "span",
          "muted",
          `mean embedding similarity ${Math.round((group.score || 0) * 100)}% · review only`
        )
      );
      element.append(thumbs, body);
      container.append(element);
    });
  }

  function renderMetrics() {
    const container = byId("chart-metrics");
    if (!container) return;
    const aggregates = analysis.aggregates || {};
    const summary = aggregates.metrics_summary || {};
    container.replaceChildren();
    const summaryRow = make("div", "metric-summary");
    summaryRow.append(
      make("span", "", "Brightness"),
      make("strong", "", `${Math.round(Number(summary.brightness || 0) * 100)}%`),
      make("span", "", "Ink"),
      make("strong", "", `${Math.round(Number(summary.ink || 0) * 100)}%`)
    );
    container.append(summaryRow);
    const histograms = [
      { label: "Brightness", values: aggregates.brightness_hist || [] },
      { label: "Ink coverage", values: aggregates.ink_hist || [] },
    ];
    histograms.forEach(function (histogram) {
      const row = make("div", "mini-hist");
      row.append(make("span", "mini-hist-label", histogram.label));
      const bars = make("span", "mini-hist-bars");
      const max = Math.max(1, ...histogram.values.map((item) => item.count));
      histogram.values.forEach(function (item) {
        const bar = make("span", "mini-hist-bar");
        bar.style.height = `${Math.max(4, (item.count / max) * 100)}%`;
        bar.title = `${item.from.toFixed(2)}–${item.to.toFixed(2)}: ${formatNumber(item.count)}`;
        bars.append(bar);
      });
      row.append(bars);
      container.append(row);
    });
    const sizeRow = make("p", "muted metric-foot");
    const sizeValues = aggregates.size_hist || [];
    const median = summary.median_mb || 0;
    sizeRow.textContent = `${sizeValues.length} size bins · median ${Number(median).toFixed(1)} MB · ${Number(summary.total_mb || 0).toFixed(0)} MB total`;
    container.append(sizeRow);
  }

  function drawTimeline() {
    if (!timelineCanvas || !timelineActive || !timelineData.length) return;
    const rect = timelineWrap.getBoundingClientRect();
    if (rect.width < 10) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = rect.width;
    const height = timelineCanvas.clientHeight || 260;
    timelineCanvas.width = Math.round(width * dpr);
    timelineCanvas.height = Math.round(height * dpr);
    timelineCanvas.style.width = `${width}px`;
    timelineCanvas.style.height = `${height}px`;
    const ctx = timelineCanvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const colors = theme();
    ctx.clearRect(0, 0, width, height);
    const pad = { left: 42, right: 52, top: 18, bottom: 30 };
    const plotW = Math.max(10, width - pad.left - pad.right);
    const plotH = Math.max(10, height - pad.top - pad.bottom);
    const maxCount = Math.max(...timelineData.map((item) => item.count), 1);
    const maxCum = Math.max(...timelineData.map((item) => item.cumulative), 1);
    const step = plotW / timelineData.length;
    const barWidth = Math.max(3, Math.min(22, step * 0.58));

    ctx.font = "11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
    ctx.textBaseline = "middle";
    for (let tick = 0; tick <= 4; tick += 1) {
      const y = pad.top + (plotH / 4) * tick;
      ctx.strokeStyle = colors.line;
      ctx.globalAlpha = 0.4;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(width - pad.right, y);
      ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.fillStyle = colors.muted;
      ctx.textAlign = "right";
      const value = Math.round((maxCount / 4) * (4 - tick));
      ctx.fillText(formatNumber(value), pad.left - 8, y);
    }
    timelineData.forEach(function (item, index) {
      const x = pad.left + step * (index + 0.5);
      const barHeight = (item.count / maxCount) * plotH;
      ctx.fillStyle = colors.accent;
      ctx.globalAlpha = 0.72;
      ctx.fillRect(x - barWidth / 2, pad.top + plotH - barHeight, barWidth, barHeight);
      ctx.globalAlpha = 1;
    });
    ctx.strokeStyle = colors.text;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    timelineData.forEach(function (item, index) {
      const x = pad.left + step * (index + 0.5);
      const y = pad.top + plotH - (item.cumulative / maxCum) * plotH;
      if (index === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.fillStyle = colors.muted;
    ctx.textAlign = "center";
    const labelEvery = timelineData.length > 15 ? 2 : 1;
    timelineData.forEach(function (item, index) {
      if (index % labelEvery !== 0 && index !== timelineData.length - 1) return;
      const x = pad.left + step * (index + 0.5);
      ctx.fillText(String(item.year), x, height - 10);
    });
    ctx.textAlign = "left";
    ctx.fillStyle = colors.muted;
    ctx.fillText("works", pad.left, 10);
    ctx.textAlign = "right";
    ctx.fillText("cumulative", width - pad.right, 10);
    timelineCanvas.dataset.hover = "";
    timelineCanvas.onpointermove = function (event) {
      const bounds = timelineCanvas.getBoundingClientRect();
      const x = event.clientX - bounds.left;
      const index = Math.max(
        0,
        Math.min(timelineData.length - 1, Math.floor((x - pad.left) / step))
      );
      const item = timelineData[index];
      if (!item || !timelineTip) return;
      timelineTip.hidden = false;
      timelineTip.textContent = `${item.year}: ${formatNumber(item.count)} works · ${formatNumber(item.cumulative)} cumulative · ${formatNumber(item.views)} views`;
      timelineTip.style.left = `${Math.min(width - 260, Math.max(8, x - 120))}px`;
      timelineTip.style.top = "8px";
    };
    timelineCanvas.onpointerleave = function () {
      if (timelineTip) timelineTip.hidden = true;
    };
  }

  function scheduleTimeline() {
    if (timelineFrame) return;
    timelineFrame = requestAnimationFrame(function () {
      timelineFrame = 0;
      drawTimeline();
    });
  }

  function renderTimeline() {
    timelineWrap = document.querySelector(".chart-wrap");
    timelineCanvas = byId("chart-timeline");
    if (!timelineWrap || !timelineCanvas) return;
    timelineTip = make("div", "chart-tooltip");
    timelineTip.hidden = true;
    timelineWrap.append(timelineTip);
    timelineData = (analysis.aggregates && analysis.aggregates.timeline) || [];
    const summary = byId("timeline-summary");
    if (summary && timelineData.length) {
      const peak = timelineData.reduce(function (best, item) {
        return item.count > best.count ? item : best;
      }, timelineData[0]);
      summary.textContent = `${timelineData[0].year}–${timelineData[timelineData.length - 1].year} · ${formatNumber(analysis.count)} works · peak ${peak.year} (${formatNumber(peak.count)})`;
    }
    const legend = byId("timeline-legend");
    if (legend) {
      legend.replaceChildren();
      const bar = make("span", "chart-key");
      bar.append(make("span", "chart-swatch is-bar"), make("span", "", "Works per year"));
      const line = make("span", "chart-key");
      line.append(make("span", "chart-swatch is-line"), make("span", "", "Cumulative"));
      legend.append(bar, line);
    }
    if (window.ResizeObserver) {
      new ResizeObserver(scheduleTimeline).observe(timelineWrap);
    }
    window.addEventListener("resize", scheduleTimeline);
    window.addEventListener("docxart:theme", scheduleTimeline);
  }

  function init(options) {
    config = options;
    analysis = options.analysis;
    if (!analysis || !analysis.points) return false;
    const generated = byId("dashboard-generated");
    if (generated) {
      generated.textContent = `Analysis generated ${config.formatDate(analysis.generated_at)} · ${analysis.model.name} r${analysis.model.revision}`;
    }
    const footer = byId("analysis-generated");
    if (footer) {
      footer.textContent = `Vision analysis: ${analysis.count} embeddings · ${analysis.model.dimensions}-d ${analysis.model.name} r${analysis.model.revision}`;
    }
    renderKpis();
    renderBars();
    renderOrientation();
    renderClusters();
    renderPairs();
    renderOutliers();
    renderDuplicates();
    renderMetrics();
    renderTimeline();
    return true;
  }

  function setActive(active) {
    timelineActive = active;
    if (active) {
      requestAnimationFrame(drawTimeline);
    }
  }

  window.DocxArtDashboard = {
    init: init,
    setActive: setActive,
    resize: scheduleTimeline,
  };
})();
