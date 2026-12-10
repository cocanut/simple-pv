// Battery forecast card for SimplePV. Plain web component without a build step.
// Chart: uPlot (MIT, https://github.com/leeoniya/uPlot), shipped in vendor/ and
// loaded on demand. Shown in the card picker as "Battery forecast (SimplePV)".

const TEXT = {
  en: {
    title: "Battery forecast",
    p10: "Cautious (P10)",
    p50: "Expected (P50)",
    p90: "Optimistic (P90)",
    band: "Range P10 to P90",
    pv: "PV forecast",
    noData: "No forecast yet",
    notFound: "Entity not found",
    loadError: "Chart library could not be loaded",
    reserve: "Discharge limit",
    zoomHint: "Drag to zoom, double-click to reset",
    days: "Days",
    titleField: "Title",
    entityField: "Entity",
    show_p10: "Curve P10 (cautious)",
    show_p50: "Curve P50 (expected)",
    show_p90: "Curve P90 (optimistic)",
    show_band: "Range P10 to P90 as area",
    show_limit: "Discharge limit",
    show_pv: "PV forecast in kW (right axis)",
    y_min: "Y-axis minimum (%)",
    y_max: "Y-axis maximum (%)",
    yError: "The minimum must be below the maximum. The card uses 0 to 100 % until then.",
  },
  de: {
    title: "Batterieprognose",
    p10: "Vorsichtig (P10)",
    p50: "Erwartet (P50)",
    p90: "Optimistisch (P90)",
    band: "Spanne P10 bis P90",
    pv: "PV-Prognose",
    noData: "Noch keine Prognose",
    notFound: "Entität nicht gefunden",
    loadError: "Diagramm-Bibliothek konnte nicht geladen werden",
    reserve: "Entladegrenze",
    zoomHint: "Ziehen zum Zoomen, Doppelklick zum Zurücksetzen",
    days: "Tage",
    titleField: "Titel",
    entityField: "Entität",
    show_p10: "Kurve P10 (vorsichtig)",
    show_p50: "Kurve P50 (erwartet)",
    show_p90: "Kurve P90 (optimistisch)",
    show_band: "Spanne P10 bis P90 als Fläche",
    show_limit: "Entladegrenze",
    show_pv: "PV-Prognose in kW (rechte Achse)",
    y_min: "Y-Achse Minimum (%)",
    y_max: "Y-Achse Maximum (%)",
    yError: "Das Minimum muss kleiner als das Maximum sein. Bis dahin zeigt die Karte 0 bis 100 %.",
  },
};

const DEFAULT_DAYS = 2;
const MAX_DAYS = 7;
const HEIGHT = 240;
const UPLOT_JS = "/simple_pv/vendor/uPlot.iife.min.js";
const UPLOT_CSS = "/simple_pv/vendor/uPlot.min.css";

// Settings and their defaults (agreed 10 Dec 2026)
const DEFAULTS = {
  show_p10: true,
  show_p50: true,
  show_p90: true,
  show_band: true,
  show_limit: true,
  show_pv: true,
  y_min: 0,
  y_max: 100,
};

const CURVES = ["p10", "p50", "p90"];

function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

// Colour with transparency, for #rrggbb and rgb() values
function alpha(color, a) {
  if (/^#[0-9a-f]{6}$/i.test(color)) return color + Math.round(a * 255).toString(16).padStart(2, "0");
  const rgb = color.match(/^rgba?\(([^,]+),([^,]+),([^,)]+)/);
  return rgb ? `rgba(${rgb[1]},${rgb[2]},${rgb[3]},${a})` : color;
}

function textFor(language) {
  return TEXT[(language || "en").split("-")[0]] || TEXT.en;
}

// ----------------------------------------------------------------- pure logic

// Error key for an invalid configuration, or null
function validateConfig(config) {
  const min = Number(config.y_min ?? DEFAULTS.y_min);
  const max = Number(config.y_max ?? DEFAULTS.y_max);
  return min >= max ? "yError" : null;
}

// Configuration with defaults; an invalid y-range falls back to 0-100 %
function normalizeConfig(config) {
  const merged = { ...DEFAULTS, ...config };
  merged.y_min = Math.min(Math.max(Number(merged.y_min) || 0, 0), 99);
  merged.y_max = Math.min(Math.max(Number(merged.y_max) || 100, 1), 100);
  if (validateConfig(merged)) {
    merged.y_min = DEFAULTS.y_min;
    merged.y_max = DEFAULTS.y_max;
  }
  return merged;
}

// Hours ahead: "days" wins, the older "hours" option still works
function hoursAhead(config) {
  const days = Number(config.days);
  if (days > 0) return Math.min(days, MAX_DAYS) * 24;
  const hours = Number(config.hours);
  return hours > 0 ? hours : DEFAULT_DAYS * 24;
}

// Points from now to now + the chosen time; a shorter forecast ends earlier
function visiblePoints(forecast, config, now = Date.now()) {
  const end = now + hoursAhead(config) * 3600e3;
  return (forecast || []).map((p) => ({ ...p, ts: Date.parse(p.time) })).filter((p) => p.ts <= end);
}

// Which curves the forecast provides
function availability(points) {
  const has = (key) => points.length > 0 && points.every((p) => typeof p[key] === "number");
  const avail = { p10: has("p10"), p50: has("p50"), p90: has("p90"), pv: has("pv_p50") };
  avail.band = avail.p10 && avail.p90;
  return avail;
}

// Visual editor fields; switches only for what the forecast provides
function editorSchema(avail) {
  const toggle = (name) => ({ name, selector: { boolean: {} } });
  const percent = (name, min, max) => ({
    name,
    selector: { number: { min, max, step: 1, mode: "box", unit_of_measurement: "%" } },
  });
  return [
    { name: "days", selector: { number: { min: 1, max: MAX_DAYS, step: 1, mode: "slider" } } },
    { name: "title", selector: { text: {} } },
    { name: "entity", selector: { entity: { filter: { integration: "simple_pv", domain: "sensor" } } } },
    ...CURVES.filter((q) => avail[q]).map((q) => toggle(`show_${q}`)),
    ...(avail.band ? [toggle("show_band")] : []),
    toggle("show_limit"),
    ...(avail.pv ? [toggle("show_pv")] : []),
    percent("y_min", 0, 99),
    percent("y_max", 1, 100),
  ];
}

// Data columns and series for uPlot. Lines of curves switched off are not
// drawn; P10 and P90 stay as invisible series if only the area is shown.
function chartSeries(points, config, avail) {
  const cfg = normalizeConfig(config);
  const series = [];
  const band = avail.band && cfg.show_band;
  for (const q of CURVES) {
    if (!avail[q]) continue;
    const line = cfg[`show_${q}`];
    if (line || (band && q !== "p50")) series.push({ key: q, scale: "%", line });
  }
  if (avail.pv && cfg.show_pv) series.push({ key: "pv_p50", scale: "kW", line: true });
  const data = [points.map((p) => p.ts / 1000), ...series.map((s) => points.map((p) => p[s.key]))];
  const index = (key) => series.findIndex((s) => s.key === key) + 1;
  return {
    data,
    series,
    band: band ? [index("p90"), index("p10")] : null,
    yRange: [cfg.y_min, cfg.y_max],
    limit: cfg.show_limit,
  };
}

// Y-axis labels from the minimum to the maximum (both labelled)
function percentSplits(min, max) {
  const step = [5, 10, 20, 25, 50].find((s) => (max - min) / s <= 5) ?? 50;
  const splits = [];
  for (let v = min; v < max; v += step) splits.push(v);
  if (max - splits[splits.length - 1] < step / 2 && splits.length > 1) splits.pop();
  splits.push(max);
  return splits;
}

// ------------------------------------------------------------------ uPlot

let uplotPromise;
function loadUplot() {
  if (window.uPlot) return Promise.resolve(window.uPlot);
  if (!uplotPromise) {
    uplotPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = UPLOT_JS;
      script.onload = () => resolve(window.uPlot);
      script.onerror = () => {
        uplotPromise = undefined;
        reject(new Error("uPlot"));
      };
      document.head.appendChild(script);
    });
  }
  return uplotPromise;
}

class SimplePvForecastCard extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._lastKey = undefined;
    this._destroyChart();
  }

  set hass(hass) {
    this._hass = hass;
    const entityId = this._entityId();
    const state = entityId ? hass.states[entityId] : undefined;
    const limitId = this._config.reserve_entity || this._findEntity(hass, "number", "battery_min_soc");
    const limit = limitId ? hass.states[limitId] : undefined;
    const key = `${state?.last_updated}|${limit?.state}|${hass.language}`;
    if (key === this._lastKey) return;
    this._lastKey = key;
    this._state = state;
    this._limit = limit ? Number(limit.state) : undefined;
    this._render();
  }

  disconnectedCallback() {
    this._destroyChart();
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: 5, min_rows: 4 };
  }

  static getStubConfig(hass) {
    const card = new SimplePvForecastCard();
    return { entity: card._findEntity(hass, "sensor", "soc_forecast") || "", days: DEFAULT_DAYS };
  }

  static getConfigElement() {
    return document.createElement("simple-pv-forecast-card-editor");
  }

  _text() {
    return textFor(this._hass?.language);
  }

  _entityId() {
    return this._config.entity || this._findEntity(this._hass, "sensor", "soc_forecast");
  }

  _findEntity(hass, domain, key) {
    if (!hass?.entities) return undefined;
    const found = Object.values(hass.entities).find(
      (e) => e.platform === "simple_pv" && e.translation_key === key && e.entity_id.startsWith(`${domain}.`),
    );
    return found?.entity_id;
  }

  _shell() {
    if (this.shadowRoot) return;
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <link rel="stylesheet" href="${UPLOT_CSS}">
      <style>
        ha-card { padding-bottom: 8px; overflow: hidden; }
        .card-header { margin: 0; padding: 16px 16px 4px; font-size: 1.2em; font-weight: 500; }
        .chart { position: relative; padding: 0 8px; min-height: ${HEIGHT}px; }
        .msg { padding: 16px; color: var(--secondary-text-color); }
        .legend { display: flex; gap: 16px; flex-wrap: wrap; padding: 4px 16px 0; color: var(--secondary-text-color); font-size: 12px; }
        .legend span::before { content: ""; display: inline-block; width: 14px; height: 0; margin-right: 6px; vertical-align: middle; border-top: var(--w, 2px) var(--s, solid) var(--c); }
        .legend .area::before { height: 8px; border: none; background: var(--c); opacity: 0.25; }
        .hint { padding: 2px 16px 0; color: var(--secondary-text-color); font-size: 11px; opacity: 0.8; }
        .tooltip { position: absolute; z-index: 2; pointer-events: none; display: none; padding: 6px 8px; border-radius: 6px;
          background: var(--card-background-color, #fff); color: var(--primary-text-color); font-size: 12px; line-height: 1.5;
          box-shadow: 0 1px 6px rgba(0, 0, 0, 0.25); white-space: nowrap; }
        .tooltip b { font-weight: 500; }
        .u-select { background: var(--primary-color, #03a9f4); opacity: 0.15; }
      </style>
      <ha-card><div class="header"></div><div class="chart"></div><div class="legend"></div><div class="hint"></div></ha-card>`;
  }

  async _render() {
    this._shell();
    const t = this._text();
    const root = this.shadowRoot;
    const title = this._config.title ?? t.title;
    root.querySelector(".header").innerHTML = title ? `<h1 class="card-header">${esc(title)}</h1>` : "";
    const chartEl = root.querySelector(".chart");
    const legendEl = root.querySelector(".legend");
    const hintEl = root.querySelector(".hint");
    const message = (text) => {
      this._destroyChart();
      chartEl.innerHTML = `<div class="msg">${esc(text)}</div>`;
      legendEl.innerHTML = "";
      hintEl.textContent = "";
    };
    if (!this._state) return message(t.notFound);
    const points = visiblePoints(this._state.attributes.forecast, this._config);
    if (points.length < 2) return message(t.noData);
    let uPlot;
    try {
      uPlot = await loadUplot();
    } catch {
      return message(t.loadError);
    }
    const avail = availability(points);
    const spec = chartSeries(points, this._config, avail);
    legendEl.innerHTML = this._legend(spec, t);
    hintEl.textContent = t.zoomHint;

    const shape = JSON.stringify([spec.series, spec.band, spec.yRange, spec.limit, this._hass.language]);
    if (this._chart && shape === this._shape) {
      // Same series: keep the zoom while the user looks at a part
      this._chart.setData(spec.data, !this._zoomed);
      this._chart.redraw();
      return;
    }
    this._destroyChart();
    chartEl.innerHTML = "";
    this._shape = shape;
    this._chart = new uPlot(this._options(spec, t), spec.data, chartEl);
    this._observeSize(chartEl);
  }

  _colors() {
    const css = getComputedStyle(this);
    const v = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
    return {
      soc: v("--info-color", "#039be5"),
      pv: v("--warning-color", "#ffa600"),
      limit: v("--error-color", "#db4437"),
      text: v("--secondary-text-color", "#727272"),
      grid: v("--divider-color", "rgba(0,0,0,0.12)"),
    };
  }

  _legend(spec, t) {
    const c = this._colors();
    const items = [];
    for (const s of spec.series) {
      if (!s.line) continue;
      const pv = s.key === "pv_p50";
      const width = s.key === "p50" ? "2.5px" : pv ? "2px" : "1.5px";
      const label = pv ? `${t.pv} (kW)` : t[s.key];
      items.push(`<span style="--c:${pv ? c.pv : c.soc};--w:${width};--s:${pv ? "dashed" : "solid"}">${esc(label)}</span>`);
    }
    if (spec.band) items.push(`<span class="area" style="--c:${c.soc}">${esc(t.band)}</span>`);
    if (spec.limit && this._limit !== undefined && !Number.isNaN(this._limit)) {
      items.push(`<span style="--c:${c.limit};--w:1px;--s:dashed">${esc(t.reserve)}</span>`);
    }
    return items.join("");
  }

  _options(spec, t) {
    const c = this._colors();
    const lang = this._hass?.locale?.language || this._hass?.language || "en";
    const fmtDay = new Intl.DateTimeFormat(lang, { weekday: "short" });
    const fmtTime = new Intl.DateTimeFormat(lang, { hour: "2-digit", minute: "2-digit" });
    const fmtFull = new Intl.DateTimeFormat(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" });
    const number = new Intl.NumberFormat(lang, { maximumFractionDigits: 1 });
    const hasPv = spec.series.some((s) => s.key === "pv_p50");
    const width = Math.max(this.shadowRoot.querySelector(".chart").clientWidth - 16, 200);

    const series = [
      { value: (u, v) => (v == null ? "" : fmtFull.format(new Date(v * 1000))) },
      ...spec.series.map((s) => {
        const pv = s.key === "pv_p50";
        return {
          label: pv ? t.pv : t[s.key],
          scale: s.scale,
          stroke: s.line ? (pv ? c.pv : c.soc) : "transparent",
          width: s.line ? (s.key === "p50" ? 2.5 : pv ? 2 : 1.5) : 0,
          dash: pv ? [6, 4] : undefined,
          points: { show: false },
          spanGaps: true,
          fill: pv ? alpha(c.pv, 0.12) : undefined,
        };
      }),
    ];

    const axes = [
      {
        stroke: c.text,
        grid: { stroke: c.grid, width: 1 },
        ticks: { stroke: c.grid },
        values: (u, splits) =>
          splits.map((v) => {
            const d = new Date(v * 1000);
            return d.getHours() === 0 && d.getMinutes() === 0 ? fmtDay.format(d) : fmtTime.format(d);
          }),
      },
      {
        scale: "%",
        stroke: c.text,
        grid: { stroke: c.grid, width: 1 },
        ticks: { stroke: c.grid },
        splits: () => percentSplits(spec.yRange[0], spec.yRange[1]),
        values: (u, splits) => splits.map((v) => `${v} %`),
        size: 48,
      },
    ];
    if (hasPv) {
      axes.push({
        scale: "kW",
        side: 1,
        stroke: c.pv,
        grid: { show: false },
        ticks: { stroke: c.grid },
        values: (u, splits) => splits.map((v) => `${number.format(v)} kW`),
        size: 56,
      });
    }

    const card = this;
    return {
      width,
      height: HEIGHT,
      legend: { show: false },
      cursor: { drag: { x: true, y: false, setScale: true }, points: { size: 7 } },
      select: { show: true },
      scales: {
        x: { time: true },
        "%": { range: () => spec.yRange },
        kW: { range: (u, min, max) => [0, Math.max(1, Math.ceil((max || 0) * 1.1))] },
      },
      series,
      bands: spec.band ? [{ series: spec.band, fill: alpha(c.soc, 0.18) }] : [],
      axes,
      hooks: {
        draw: [(u) => card._drawExtras(u, spec, c)],
        setCursor: [(u) => card._tooltip(u, spec, t, fmtFull, number)],
        setScale: [
          (u, key) => {
            if (key !== "x") return;
            const xs = u.data[0];
            card._zoomed = u.scales.x.min > xs[0] || u.scales.x.max < xs[xs.length - 1];
          },
        ],
      },
    };
  }

  // Midnight lines and the discharge limit
  _drawExtras(u, spec, c) {
    const { ctx, bbox } = u;
    ctx.save();
    ctx.beginPath();
    ctx.rect(bbox.left, bbox.top, bbox.width, bbox.height);
    ctx.clip();
    ctx.lineWidth = devicePixelRatio;
    ctx.strokeStyle = c.text;
    ctx.globalAlpha = 0.5;
    const min = u.scales.x.min * 1000;
    const midnight = new Date(min);
    midnight.setHours(24, 0, 0, 0);
    for (let d = midnight.getTime(); d < u.scales.x.max * 1000; d += 864e5) {
      const x = Math.round(u.valToPos(d / 1000, "x", true));
      ctx.beginPath();
      ctx.moveTo(x, bbox.top);
      ctx.lineTo(x, bbox.top + bbox.height);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    if (spec.limit && this._limit !== undefined && !Number.isNaN(this._limit)) {
      const y = Math.round(u.valToPos(this._limit, "%", true));
      ctx.strokeStyle = c.limit;
      ctx.setLineDash([4 * devicePixelRatio, 4 * devicePixelRatio]);
      ctx.beginPath();
      ctx.moveTo(bbox.left, y);
      ctx.lineTo(bbox.left + bbox.width, y);
      ctx.stroke();
    }
    ctx.restore();
  }

  _tooltip(u, spec, t, fmtFull, number) {
    let tip = u.over.querySelector(".tooltip");
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "tooltip";
      u.over.appendChild(tip);
    }
    const idx = u.cursor.idx;
    if (idx == null) {
      tip.style.display = "none";
      return;
    }
    const rows = [`<b>${esc(fmtFull.format(new Date(u.data[0][idx] * 1000)))}</b>`];
    spec.series.forEach((s, i) => {
      const value = u.data[i + 1][idx];
      if (value == null || (!s.line && !spec.band)) return;
      const pv = s.key === "pv_p50";
      const label = pv ? t.pv : t[s.key];
      rows.push(`${esc(label)}: ${esc(number.format(value))} ${pv ? "kW" : "%"}`);
    });
    tip.innerHTML = rows.join("<br>");
    tip.style.display = "block";
    const left = u.cursor.left;
    const flip = left > u.over.clientWidth / 2;
    tip.style.left = flip ? "" : `${left + 12}px`;
    tip.style.right = flip ? `${u.over.clientWidth - left + 12}px` : "";
    tip.style.top = "4px";
  }

  _observeSize(el) {
    if (this._resize || typeof ResizeObserver === "undefined") return;
    this._resize = new ResizeObserver(() => {
      if (this._chart) this._chart.setSize({ width: Math.max(el.clientWidth - 16, 200), height: HEIGHT });
    });
    this._resize.observe(el);
  }

  _destroyChart() {
    this._resize?.disconnect();
    this._resize = undefined;
    this._chart?.destroy();
    this._chart = undefined;
    this._shape = undefined;
    this._zoomed = false;
  }
}

// Visual editor: switches only for the curves the forecast provides
class SimplePvForecastCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    const t = textFor(this._hass.language);
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => {
        this._config = ev.detail.value;
        this.dispatchEvent(
          new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }),
        );
        this._render();
      });
      this._error = document.createElement("ha-alert");
      this._error.alertType = "warning";
      this.append(this._form, this._error);
    }
    const card = new SimplePvForecastCard();
    const entityId = this._config.entity || card._findEntity(this._hass, "sensor", "soc_forecast");
    const forecast = this._hass.states[entityId]?.attributes?.forecast || [];
    this._form.hass = this._hass;
    this._form.data = { days: DEFAULT_DAYS, ...DEFAULTS, ...this._config };
    this._form.schema = editorSchema(availability(forecast));
    this._form.computeLabel = (field) =>
      ({ days: t.days, title: t.titleField, entity: t.entityField })[field.name] ?? t[field.name] ?? field.name;
    const error = validateConfig(this._config);
    this._error.textContent = error ? t[error] : "";
    this._error.style.display = error ? "" : "none";
  }
}

SimplePvForecastCard.logic = {
  DEFAULTS,
  normalizeConfig,
  validateConfig,
  hoursAhead,
  visiblePoints,
  availability,
  editorSchema,
  chartSeries,
  alpha,
  percentSplits,
};

if (!customElements.get("simple-pv-forecast-card")) {
  customElements.define("simple-pv-forecast-card", SimplePvForecastCard);
  customElements.define("simple-pv-forecast-card-editor", SimplePvForecastCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "simple-pv-forecast-card",
    name: "Battery forecast (SimplePV)",
    description: "State-of-charge forecast with P10 to P90 range and PV forecast",
    preview: true,
  });
}
