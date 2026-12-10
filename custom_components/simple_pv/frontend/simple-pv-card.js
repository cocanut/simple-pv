// Battery forecast card for SimplePV. Plain web component without a build step.
// Chart: uPlot (MIT, https://github.com/leeoniya/uPlot), shipped in vendor/ and
// loaded on demand. Shown in the card picker as "Battery forecast (SimplePV)".

const TEXT = {
  en: {
    title: "Power forecast",
    battery: "Battery",
    photovoltaics: "Photovoltaics",
    pv: "PV",
    soc: "State of charge",
    noData: "No forecast yet",
    nothing: "Nothing selected",
    notFound: "Entity not found",
    loadError: "Chart library could not be loaded",
    reserve: "Emergency reserve",
    usableSoc: "Usable state of charge",
    days: "Days",
    titleField: "Title",
    show_battery: "Show battery",
    battery_color: "Colour of the battery curves",
    show_p10: "Forecast P10 (cautious)",
    show_p50: "Forecast P50 (expected)",
    show_p90: "Forecast P90 (optimistic)",
    soc_basis: "Curves refer to",
    basis_real: "State of charge (inverter)",
    basis_usable: "Usable state of charge (SimplePV)",
    show_reserve: "Area discharge limit to emergency discharge limit",
    reserve_color: "Colour of the area",
    y_min: "Y-axis minimum (%)",
    y_max: "Y-axis maximum (%)",
    show_pv: "Show PV forecast",
    pv_color: "Colour of the PV curves",
    show_pv_p10: "Forecast P10 (cautious)",
    show_pv_p50: "Forecast P50 (expected)",
    show_pv_p90: "Forecast P90 (optimistic)",
    yError: "The minimum must be below the maximum. The card uses 0 to 100 % until then.",
    pv_y_min: "Y-axis minimum (kW)",
    pv_y_max: "Y-axis maximum (kW), empty = max. PV power",
    pvYError: "PV axis: the minimum must be below the maximum. The card uses 0 kW to the max. PV power until then.",
  },
  de: {
    title: "Strom Prognose",
    battery: "Batterie",
    photovoltaics: "Photovoltaik",
    pv: "PV",
    soc: "Ladezustand",
    noData: "Noch keine Prognose",
    nothing: "Nichts ausgewählt",
    notFound: "Entität nicht gefunden",
    loadError: "Diagramm-Bibliothek konnte nicht geladen werden",
    reserve: "Notstrom-Reserve",
    usableSoc: "Nutzbarer Ladezustand",
    days: "Tage",
    titleField: "Titel",
    show_battery: "Batterie anzeigen",
    battery_color: "Farbe der Batterie-Kurven",
    show_p10: "Prognose P10 (vorsichtig)",
    show_p50: "Prognose P50 (erwartet)",
    show_p90: "Prognose P90 (optimistisch)",
    soc_basis: "Kurven beziehen sich auf",
    basis_real: "Ladezustand (Wechselrichter)",
    basis_usable: "Nutzbaren Ladezustand (SimplePV)",
    show_reserve: "Fläche Entladegrenze bis Notstrom-Entladegrenze",
    reserve_color: "Farbe der Fläche",
    y_min: "Y-Achse Minimum (%)",
    y_max: "Y-Achse Maximum (%)",
    show_pv: "PV-Prognose anzeigen",
    pv_color: "Farbe der PV-Kurven",
    show_pv_p10: "Prognose P10 (vorsichtig)",
    show_pv_p50: "Prognose P50 (erwartet)",
    show_pv_p90: "Prognose P90 (optimistisch)",
    yError: "Das Minimum muss kleiner als das Maximum sein. Bis dahin zeigt die Karte 0 bis 100 %.",
    pv_y_min: "Y-Achse Minimum (kW)",
    pv_y_max: "Y-Achse Maximum (kW), leer = Max. PV-Leistung",
    pvYError: "PV-Achse: Das Minimum muss kleiner als das Maximum sein. Bis dahin zeigt die Karte 0 kW bis zur Max. PV-Leistung.",
  },
};

const DEFAULT_DAYS = 2;
const MAX_DAYS = 7;
const HEIGHT = 240;
const UPLOT_JS = "/simple_pv/vendor/uPlot.iife.min.js";
const UPLOT_CSS = "/simple_pv/vendor/uPlot.min.css";

// Settings and their defaults (agreed 10 Dec 2026). Colours empty = theme.
const DEFAULTS = {
  show_battery: true,
  battery_color: null,
  show_p10: true,
  show_p50: true,
  show_p90: true,
  soc_basis: "real",
  show_reserve: true,
  reserve_color: null,
  y_min: 0,
  y_max: 100,
  show_pv: true,
  pv_color: null,
  show_pv_p10: true,
  show_pv_p50: true,
  show_pv_p90: true,
  pv_y_min: 0,
  // empty: the max. PV power of the integration
  pv_y_max: null,
};
const DEFAULT_PV_MAX = 10;

// HA's colour list with its default values: used when the theme does not
// answer (yet). Without it, "lime" would be drawn as the CSS colour lime.
const THEME_COLORS = {
  primary: "#03a9f4",
  accent: "#ff9800",
  red: "#f44336",
  pink: "#e91e63",
  purple: "#926bc7",
  "deep-purple": "#6e41ab",
  indigo: "#3f51b5",
  blue: "#2196f3",
  "light-blue": "#03a9f4",
  cyan: "#00bcd4",
  teal: "#009688",
  green: "#4caf50",
  "light-green": "#8bc34a",
  lime: "#cddc39",
  yellow: "#ffeb3b",
  amber: "#ffc107",
  orange: "#ff9800",
  "deep-orange": "#ff6f22",
  brown: "#795548",
  "light-grey": "#bdbdbd",
  grey: "#9e9e9e",
  "dark-grey": "#606060",
  "blue-grey": "#607d8b",
  black: "#000000",
  white: "#ffffff",
};
const RESERVE_COLOR = "yellow";

const QUANTILES = ["p10", "p50", "p90"];
// Battery curves: keys "p10".."p90" (%); PV curves: "pv_p10".."pv_p90" (kW)
const SECTIONS = {
  battery: { master: "show_battery", color: "battery_color", key: (q) => q, toggle: (q) => `show_${q}`, scale: "%" },
  pv: { master: "show_pv", color: "pv_color", key: (q) => `pv_${q}`, toggle: (q) => `show_pv_${q}`, scale: "kW" },
};

function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

// Colour with transparency, for #rrggbb and rgb() values
function alpha(color, a) {
  if (/^#[0-9a-f]{6}$/i.test(color)) return color + Math.round(a * 255).toString(16).padStart(2, "0");
  const rgb = color.match(/^rgba?\(([^,]+),([^,]+),([^,)]+)/);
  return rgb ? `rgba(${rgb[1]},${rgb[2]},${rgb[3]},${a})` : color;
}

// Colour from the editor (a theme colour name such as "green"), YAML (any CSS
// colour) or older versions ([r, g, b]), else the fallback. `resolve` turns a
// theme colour name into a CSS colour the canvas can draw.
function colorOf(value, fallback, resolve) {
  if (Array.isArray(value) && value.length === 3) return `rgb(${value.join(", ")})`;
  if (typeof value !== "string" || !value) return fallback;
  return resolve?.(value) || THEME_COLORS[value] || value;
}

// State of charge without the part below the discharge limit (as the sensor
// "Usable state of charge")
function usableSoc(soc, empty) {
  if (typeof soc !== "number" || !(empty < 100)) return soc;
  return Math.min(Math.max(((soc - empty) / (100 - empty)) * 100, 0), 100);
}

function textFor(language) {
  return TEXT[(language || "en").split("-")[0]] || TEXT.en;
}

// ----------------------------------------------------------------- pure logic

// Error key for an invalid configuration, or null
function validateConfig(config, pvMax) {
  const min = Number(config.y_min ?? DEFAULTS.y_min);
  const max = Number(config.y_max ?? DEFAULTS.y_max);
  if (min >= max) return "yError";
  return pvRangeError(config, pvMax) ? "pvYError" : null;
}

// kW axis: minimum (default 0) to maximum (default: max. PV power)
function pvLimits(config, pvMax) {
  const top = Number(pvMax) > 0 ? Number(pvMax) : DEFAULT_PV_MAX;
  const max = config.pv_y_max === null || config.pv_y_max === undefined || config.pv_y_max === "" ? top : Number(config.pv_y_max);
  return [Math.max(Number(config.pv_y_min) || 0, 0), max, top];
}

function pvRangeError(config, pvMax) {
  const [min, max] = pvLimits(config, pvMax);
  return !(max > min);
}

// kW axis range; an invalid range falls back to 0 to the max. PV power
function pvRange(config, pvMax) {
  const [min, max, top] = pvLimits(config, pvMax);
  return max > min ? [min, max] : [0, top];
}

// Configuration with defaults; an invalid y-range falls back to 0-100 %
function normalizeConfig(config) {
  const merged = { ...DEFAULTS, ...config };
  // the dashed limit line of 0.5 became the reserve area
  if (config.show_reserve === undefined && config.show_limit === false) merged.show_reserve = false;
  if (merged.soc_basis !== "usable") merged.soc_basis = "real";
  merged.y_min = Math.min(Math.max(Number(merged.y_min) || 0, 0), 99);
  merged.y_max = Math.min(Math.max(Number(merged.y_max) || 100, 1), 100);
  if (validateConfig({ y_min: merged.y_min, y_max: merged.y_max })) {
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

// Which curves the forecast provides, per section
function availability(points) {
  const has = (key) => points.length > 0 && points.every((p) => typeof p[key] === "number");
  const avail = {};
  for (const [name, section] of Object.entries(SECTIONS)) {
    avail[name] = Object.fromEntries(QUANTILES.map((q) => [q, has(section.key(q))]));
  }
  return avail;
}

// Visual editor: title, days, then one section each for battery and PV with
// a main switch, a colour and switches only for the curves that exist
function editorSchema(avail, t = TEXT.en) {
  const toggle = (name) => ({ name, selector: { boolean: {} } });
  // HA's own colour list (as in the tile card): works with mouse and touch
  const color = (name) => ({ name, selector: { ui_color: {} } });
  const kw = (name) => ({
    name,
    selector: { number: { min: 0, max: 200, step: 0.1, mode: "box", unit_of_measurement: "kW" } },
  });
  const percent = (name, min, max) => ({
    name,
    selector: { number: { min, max, step: 1, mode: "box", unit_of_measurement: "%" } },
  });
  const curves = (section) => QUANTILES.filter((q) => avail[section][q]).map((q) => toggle(SECTIONS[section].toggle(q)));
  return [
    { name: "title", selector: { text: {} } },
    { name: "days", selector: { number: { min: 1, max: MAX_DAYS, step: 1, mode: "slider" } } },
    {
      name: "battery_section",
      type: "expandable",
      flatten: true,
      expanded: true,
      title: t.battery,
      schema: [
        toggle("show_battery"),
        color("battery_color"),
        {
          name: "soc_basis",
          selector: {
            select: {
              mode: "dropdown",
              options: [
                { value: "real", label: t.basis_real },
                { value: "usable", label: t.basis_usable },
              ],
            },
          },
        },
        ...curves("battery"),
        toggle("show_reserve"),
        color("reserve_color"),
        percent("y_min", 0, 99),
        percent("y_max", 1, 100),
      ],
    },
    {
      name: "pv_section",
      type: "expandable",
      flatten: true,
      expanded: true,
      title: t.photovoltaics,
      schema: [toggle("show_pv"), color("pv_color"), ...curves("pv"), kw("pv_y_min"), kw("pv_y_max")],
    },
  ];
}

// All curves are thin solid lines (agreed 10 Dec 2026)
const LINE_WIDTH = 1.5;

// Curves of one section that are switched on and available, low to high
function enabledCurves(cfg, avail, section) {
  const s = SECTIONS[section];
  if (!cfg[s.master]) return [];
  return QUANTILES.filter((q) => avail[section][q] && cfg[s.toggle(q)]);
}

// Area between curves: none for one curve, between both for two, P10 to P90
// for three (agreed 10 Dec 2026)
function bandFor(curves) {
  if (curves.length < 2) return null;
  return [curves[curves.length - 1], curves[0]];
}

// Area between discharge limit and emergency discharge limit, in the chosen
// basis (real: e.g. 10 to 19 %, usable: 0 to 10 %); null if there is none
function reserveArea(cfg, limits) {
  const { empty, reserve } = limits;
  if (!cfg.show_battery || !cfg.show_reserve) return null;
  if (typeof empty !== "number" || typeof reserve !== "number" || !(reserve > empty)) return null;
  return cfg.soc_basis === "usable" ? [0, usableSoc(reserve, empty)] : [empty, reserve];
}

// Data columns, series and areas for uPlot. `limits` holds the discharge
// limit (empty) and the emergency discharge limit (reserve) in %.
function chartSeries(points, config, avail, colors = {}, limits = {}) {
  const cfg = normalizeConfig(config);
  const usable = cfg.soc_basis === "usable" && typeof limits.empty === "number";
  const series = [];
  const bands = [];
  for (const section of Object.keys(SECTIONS)) {
    const s = SECTIONS[section];
    const curves = enabledCurves(cfg, avail, section);
    const color = colorOf(cfg[s.color], colors[section], colors.resolve);
    for (const q of curves) {
      series.push({ key: s.key(q), section, quantile: q, scale: s.scale, color, width: LINE_WIDTH });
    }
    const band = bandFor(curves);
    if (band) bands.push({ section, keys: band.map(s.key), color });
  }
  const value = (p, s) => (s.section === "battery" && usable ? usableSoc(p[s.key], limits.empty) : p[s.key]);
  const data = [points.map((p) => p.ts / 1000), ...series.map((s) => points.map((p) => value(p, s)))];
  const area = reserveArea(cfg, limits);
  const index = (key) => series.findIndex((s) => s.key === key) + 1;
  const battery = series.some((s) => s.section === "battery");
  return {
    data,
    series,
    bands: bands.map((b) => ({ ...b, series: b.keys.map(index) })),
    yRange: [cfg.y_min, cfg.y_max],
    reserve: area && {
      range: area,
      color: colorOf(cfg.reserve_color, colorOf(RESERVE_COLOR), colors.resolve),
    },
    usable,
    batteryColor: colorOf(cfg.battery_color, colors.battery, colors.resolve),
    battery,
    pv: series.some((s) => s.section === "pv"),
    pvSide: battery ? "right" : "left",
    pvRange: pvRange(cfg, limits.pvMax),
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
    // theme colours are read again on each update (a theme can load late)
    const key = `${state?.last_updated}|${hass.language}|${hass.themes?.theme}|${hass.themes?.darkMode}`;
    if (key === this._lastKey) return;
    this._lastKey = key;
    this._state = state;
    this._render();
  }

  disconnectedCallback() {
    this._destroyChart();
  }

  getCardSize() {
    return 6;
  }

  // No fixed rows: the card takes the height it needs, so the card below
  // does not overlap it (agreed 10 Dec 2026)
  getGridOptions() {
    return { columns: 12, min_columns: 6 };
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
        .chart { position: relative; padding: 0 8px; min-height: ${HEIGHT}px; }
        .msg { padding: 16px; color: var(--secondary-text-color); }
        .legend { display: flex; gap: 16px; flex-wrap: wrap; padding: 4px 16px 0; color: var(--secondary-text-color); font-size: 12px; }
        .legend span::before { content: ""; display: inline-block; width: 14px; height: 0; margin-right: 6px; vertical-align: middle; border-top: var(--w, 2px) var(--s, solid) var(--c); }
        .legend .area::before { height: 8px; border: none; background: var(--c); opacity: 0.25; }
        .tooltip { position: absolute; z-index: 2; pointer-events: none; display: none; padding: 6px 8px; border-radius: 6px;
          background: var(--card-background-color, #fff); color: var(--primary-text-color); font-size: 12px; line-height: 1.5;
          box-shadow: 0 1px 6px rgba(0, 0, 0, 0.25); white-space: nowrap; }
        .tooltip b { font-weight: 500; }
        .u-select { background: var(--primary-color, #03a9f4); opacity: 0.15; }
      </style>
      <ha-card><div class="chart"></div><div class="legend"></div></ha-card>`;
  }

  async _render() {
    this._shell();
    const t = this._text();
    const root = this.shadowRoot;
    // HA's own card header: same font and size as the other cards
    const title = this._config.title ?? t.title;
    root.querySelector("ha-card").header = title || undefined;
    const chartEl = root.querySelector(".chart");
    const legendEl = root.querySelector(".legend");
    const message = (text) => {
      this._destroyChart();
      chartEl.innerHTML = `<div class="msg">${esc(text)}</div>`;
      legendEl.innerHTML = "";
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
    const c = this._colors();
    const attrs = this._state.attributes;
    const spec = chartSeries(
      points,
      this._config,
      availability(points),
      { battery: c.battery, pv: c.pv, resolve: c.resolve },
      { empty: attrs.empty_soc, reserve: attrs.reserve_soc, pvMax: attrs.pv_max_power },
    );
    if (!spec.series.length) return message(t.nothing);
    legendEl.innerHTML = this._legend(spec, t, c);

    const shape = JSON.stringify([spec.series, spec.bands, spec.yRange, spec.pvRange, spec.reserve, spec.usable, this._hass.language]);
    if (this._chart && shape === this._shape) {
      // Same series: keep the zoom while the user looks at a part
      this._chart.setData(spec.data, !this._zoomed);
      this._chart.redraw();
      return;
    }
    this._destroyChart();
    chartEl.innerHTML = "";
    this._shape = shape;
    this._chart = new uPlot(this._options(spec, t, c), spec.data, chartEl);
    this._observeSize(chartEl);
  }

  _colors() {
    const css = getComputedStyle(this);
    const v = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
    return {
      battery: v("--info-color", "#039be5"),
      pv: v("--warning-color", "#ffa600"),
      text: v("--secondary-text-color", "#727272"),
      grid: v("--divider-color", "rgba(0,0,0,0.12)"),
      // theme colour names from the editor, e.g. "green" -> --green-color
      resolve: (name) => (/^[a-z][a-z-]*$/.test(name) ? v(`--${name}-color`, THEME_COLORS[name]) : undefined),
    };
  }

  // One entry per section (its curves listed), plus the reserve area
  _legend(spec, t, c) {
    const items = [];
    for (const [section, label, unit] of [
      ["battery", spec.usable ? t.usableSoc : t.soc, "%"],
      ["pv", t.pv, "kW"],
    ]) {
      const curves = spec.series.filter((s) => s.section === section);
      if (!curves.length) continue;
      const names = curves.map((s) => s.quantile.toUpperCase()).join(" · ");
      items.push(`<span style="--c:${curves[0].color};--w:${LINE_WIDTH}px;--s:solid">${esc(`${label} ${names} (${unit})`)}</span>`);
    }
    if (spec.reserve) items.push(`<span class="area" style="--c:${spec.reserve.color}">${esc(t.reserve)}</span>`);
    return items.join("");
  }

  _options(spec, t, c) {
    const lang = this._hass?.locale?.language || this._hass?.language || "en";
    const fmtDay = new Intl.DateTimeFormat(lang, { weekday: "short" });
    const fmtTime = new Intl.DateTimeFormat(lang, { hour: "2-digit", minute: "2-digit" });
    const fmtFull = new Intl.DateTimeFormat(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" });
    const number = new Intl.NumberFormat(lang, { maximumFractionDigits: 1 });
    const width = Math.max(this.shadowRoot.querySelector(".chart").clientWidth - 16, 200);

    const series = [
      { value: (u, v) => (v == null ? "" : fmtFull.format(new Date(v * 1000))) },
      ...spec.series.map((s) => ({
        label: `${s.section === "pv" ? t.pv : spec.usable ? t.usableSoc : t.soc} ${s.quantile.toUpperCase()}`,
        scale: s.scale,
        stroke: s.color,
        width: s.width,
        points: { show: false },
        spanGaps: true,
      })),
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
    ];
    if (spec.battery) {
      axes.push({
        scale: "%",
        stroke: spec.batteryColor,
        grid: { stroke: c.grid, width: 1 },
        ticks: { stroke: c.grid },
        splits: () => percentSplits(spec.yRange[0], spec.yRange[1]),
        values: (u, splits) => splits.map((v) => `${v} %`),
        size: 48,
      });
    }
    if (spec.pv) {
      const pvColor = spec.series.find((s) => s.section === "pv").color;
      axes.push({
        scale: "kW",
        side: spec.pvSide === "right" ? 1 : 3,
        stroke: pvColor,
        grid: { show: !spec.battery, stroke: c.grid, width: 1 },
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
        kW: { range: () => spec.pvRange },
      },
      series,
      bands: spec.bands.map((b) => ({ series: b.series, fill: alpha(b.color, b.section === "pv" ? 0.14 : 0.18) })),
      axes,
      hooks: {
        drawClear: [(u) => card._drawReserve(u, spec)],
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

  // Reserve area (under the curves) and midnight lines
  _drawReserve(u, spec) {
    if (!spec.reserve) return;
    const { ctx, bbox } = u;
    const [from, to] = spec.reserve.range;
    const top = u.valToPos(to, "%", true);
    const bottom = u.valToPos(from, "%", true);
    ctx.save();
    ctx.beginPath();
    ctx.rect(bbox.left, bbox.top, bbox.width, bbox.height);
    ctx.clip();
    ctx.fillStyle = alpha(spec.reserve.color, 0.3);
    ctx.fillRect(bbox.left, top, bbox.width, bottom - top);
    ctx.restore();
  }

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
      if (value == null) return;
      const pv = s.section === "pv";
      const label = `${pv ? t.pv : spec.usable ? t.usableSoc : t.soc} ${s.quantile.toUpperCase()}`;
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
    const attrs = this._hass.states[entityId]?.attributes || {};
    const forecast = attrs.forecast || [];
    this._form.hass = this._hass;
    this._form.data = { days: DEFAULT_DAYS, ...DEFAULTS, ...this._config };
    this._form.schema = editorSchema(availability(forecast), t);
    this._form.computeLabel = (field) =>
      ({ days: t.days, title: t.titleField })[field.name] ?? t[field.name] ?? field.title ?? field.name;
    const error = validateConfig(this._config, attrs.pv_max_power);
    this._error.textContent = error ? t[error] : "";
    this._error.style.display = error ? "" : "none";
  }
}

SimplePvForecastCard.logic = {
  DEFAULTS,
  normalizeConfig,
  validateConfig,
  pvRange,
  hoursAhead,
  visiblePoints,
  availability,
  editorSchema,
  chartSeries,
  enabledCurves,
  bandFor,
  colorOf,
  usableSoc,
  THEME_COLORS,
  TEXT,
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
