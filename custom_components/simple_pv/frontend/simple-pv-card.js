// Battery forecast card for SimplePV. Plain web component without a build step.
// Chart: uPlot (MIT, https://github.com/leeoniya/uPlot), shipped in vendor/ and
// loaded on demand. Shown in the card picker as "SimplePV".

const TEXT = {
  en: {
    title: "Power forecast",
    battery: "Battery",
    photovoltaics: "Photovoltaics",
    pv: "PV",
    soc: "State of charge",
    batteryLegend: "Battery",
    pvLegend: "Photovoltaics",
    p10: "cautious",
    p50: "medium",
    p90: "optimistic",
    noData: "No forecast yet",
    nothing: "Nothing selected",
    notFound: "Entity not found",
    loadError: "Chart library could not be loaded",
    now: "Now",
    reserve: "Emergency reserve",
    usableSoc: "Usable state of charge",
    days: "Days ahead",
    history_days: "Days back",
    history: "Look back",
    forecast: "Look ahead",
    daysError: "Look back and look ahead are both 0: there is nothing to show.",
    measured: "measured",
    titleField: "Title",
    restore: "Restore defaults",
    show_battery: "Show battery",
    battery_color: "Colour of the battery curves",
    show_p10: "Forecast cautious (90% certainty)",
    show_p50: "Forecast medium (50% certainty)",
    show_p90: "Forecast optimistic (10% certainty)",
    soc_basis: "Curves refer to",
    basis_real: "State of charge (inverter)",
    basis_usable: "Usable state of charge (SimplePV)",
    show_reserve: "Emergency reserve",
    reserve_color: "Emergency reserve colour",
    y_min: "Y-axis minimum (%), empty = automatic",
    y_max: "Y-axis maximum (%), empty = automatic",
    show_pv: "Show PV forecast",
    pv_color: "Colour of the PV curves",
    show_pv_p10: "Forecast cautious (90% certainty)",
    show_pv_p50: "Forecast medium (50% certainty)",
    show_pv_p90: "Forecast optimistic (10% certainty)",
    yError: "The minimum must be below the maximum. The card scales the axis automatically until then.",
    pv_y_min: "Y-axis minimum (kW), empty = automatic",
    pv_y_max: "Y-axis maximum (kW), empty = automatic",
    pvYError: "PV axis: the minimum must be below the maximum. The card scales the axis automatically until then.",
  },
  de: {
    title: "Strom Prognose",
    battery: "Batterie",
    photovoltaics: "Photovoltaik",
    pv: "PV",
    soc: "Ladezustand",
    batteryLegend: "Batterie",
    pvLegend: "Photovoltaik",
    p10: "vorsichtig",
    p50: "mittel",
    p90: "optimistisch",
    noData: "Noch keine Prognose",
    nothing: "Nichts ausgewählt",
    notFound: "Entität nicht gefunden",
    loadError: "Diagramm-Bibliothek konnte nicht geladen werden",
    reserve: "Notstrom-Reserve",
    now: "Jetzt",
    usableSoc: "Nutzbarer Ladezustand",
    days: "Tage Vorschau",
    history_days: "Tage Rückschau",
    history: "Rückschau",
    forecast: "Vorschau",
    daysError: "Rückschau und Vorschau sind beide 0: Es gibt nichts anzuzeigen.",
    measured: "gemessen",
    titleField: "Titel",
    restore: "Standard wiederherstellen",
    show_battery: "Batterie anzeigen",
    battery_color: "Farbe der Batterie-Kurven",
    show_p10: "Prognose vorsichtig (90 % Sicherheit)",
    show_p50: "Prognose mittel (50 % Sicherheit)",
    show_p90: "Prognose optimistisch (10 % Sicherheit)",
    soc_basis: "Kurven beziehen sich auf",
    basis_real: "Ladezustand (Wechselrichter)",
    basis_usable: "Nutzbaren Ladezustand (SimplePV)",
    show_reserve: "Notstrom-Reserve",
    reserve_color: "Farbe Notstrom-Reserve",
    y_min: "Y-Achse Minimum (%), leer = automatisch",
    y_max: "Y-Achse Maximum (%), leer = automatisch",
    show_pv: "PV-Prognose anzeigen",
    pv_color: "Farbe der PV-Kurven",
    show_pv_p10: "Prognose vorsichtig (90 % Sicherheit)",
    show_pv_p50: "Prognose mittel (50 % Sicherheit)",
    show_pv_p90: "Prognose optimistisch (10 % Sicherheit)",
    yError: "Das Minimum muss kleiner als das Maximum sein. Bis dahin skaliert die Karte die Achse automatisch.",
    pv_y_min: "Y-Achse Minimum (kW), leer = automatisch",
    pv_y_max: "Y-Achse Maximum (kW), leer = automatisch",
    pvYError: "PV-Achse: Das Minimum muss kleiner als das Maximum sein. Bis dahin skaliert die Karte die Achse automatisch.",
  },
};

// Look back and ahead as durations in days and hours (agreed 16 Dec 2026),
// like HA's delay field: 0 days 12 hours back, 2 days 0 hours ahead
const DEFAULT_HISTORY = { days: 0, hours: 12, minutes: 0 };
const DEFAULT_FORECAST = { days: 2, hours: 0, minutes: 0 };
// Highest value the editor accepts (the forecast or the recorder may end earlier)
const MAX_DAYS = 30;
// Look back: measured values in 5-minute steps, fetched at most every 5 minutes
const HISTORY_STEP = 300e3;
const HISTORY_REFRESH = 300e3;
const NOW_COLOR = "red";
const HEIGHT = 240;
const MIN_HEIGHT = 80;
const UPLOT_JS = "/simple_pv/vendor/uPlot.iife.min.js";
const UPLOT_CSS = "/simple_pv/vendor/uPlot.min.css";

// Settings and their defaults (agreed 10 Dec 2026, defaults changed for 0.6.2
// and 0.7.1). The axis limits have no default: empty means automatic.
const DEFAULTS = {
  show_battery: true,
  battery_color: "green",
  show_p10: true,
  show_p50: true,
  show_p90: true,
  soc_basis: "usable",
  show_reserve: false,
  reserve_color: "yellow",
  show_pv: false,
  pv_color: "orange",
  show_pv_p10: false,
  show_pv_p50: true,
  show_pv_p90: false,
};
// A new card starts with these axis limits (agreed 11 Dec 2026); the PV
// maximum is the max. PV power of the integration
// (since 0.8.3 without a battery minimum: empty means the automatic minimum)
const NEW_CARD_AXES = { y_max: 100, pv_y_min: 0 };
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

// Number from the editor or YAML; empty (null, undefined, "") is null
function limit(value) {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

// Fixed axis limits [min, max]; null = automatic. Both set but min >= max:
// both automatic (the editor warns).
function fixedLimits(config, minKey, maxKey) {
  const min = limit(config[minKey]);
  const max = limit(config[maxKey]);
  return min !== null && max !== null && min >= max ? [null, null] : [min, max];
}

// Error key for an invalid configuration, or null
function validateConfig(config) {
  const bad = (minKey, maxKey) => {
    const min = limit(config[minKey]);
    const max = limit(config[maxKey]);
    return min !== null && max !== null && min >= max;
  };
  if (hoursAhead(config) === 0 && hoursBack(config) === 0) return "daysError";
  if (bad("y_min", "y_max")) return "yError";
  return bad("pv_y_min", "pv_y_max") ? "pvYError" : null;
}

// Axis range from the fixed limits and the data shown (agreed 11 Dec 2026):
// "%" in steps of 20 within 0-100 %, "kW" from 0 with a little room on top.
function axisRange(fixed, dataMin, dataMax, unit) {
  const [fixedMin, fixedMax] = fixed;
  const lo = Number.isFinite(dataMin) ? dataMin : 0;
  const hi = Number.isFinite(dataMax) ? dataMax : lo;
  let min;
  let max;
  if (unit === "%") {
    min = fixedMin ?? Math.max(Math.floor((lo - 5) / 20) * 20, 0);
    max = fixedMax ?? Math.min(Math.ceil((hi + 5) / 20) * 20, 100);
  } else {
    const step = hi > 5 ? 1 : 0.5;
    min = fixedMin ?? Math.min(Math.floor(lo / step) * step, 0);
    max = fixedMax ?? Math.max(Math.ceil((hi * 1.1) / step) * step, step);
  }
  if (max > min) return [min, max];
  // a fixed limit outside the data: keep it and open the other side
  return fixedMin !== null ? [min, min + (unit === "%" ? 10 : 1)] : [max - (unit === "%" ? 10 : 1), max];
}

// Configuration with defaults
function normalizeConfig(config) {
  const merged = { ...DEFAULTS, ...config };
  // the dashed limit line of 0.5 became the reserve area
  if (config.show_reserve === undefined && config.show_limit === false) merged.show_reserve = false;
  if (merged.soc_basis !== "usable") merged.soc_basis = "real";
  return merged;
}

// Days as a number from 0 on; empty or invalid: null
function dayCount(value) {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) && n >= 0 ? Math.min(n, MAX_DAYS) : null;
}

// A duration from HA's duration field ({ days, hours, minutes, seconds })
// in hours, at most 30 days; null if it is no duration
function durationHours(value) {
  if (!value || typeof value !== "object") return null;
  const part = (key) => {
    const n = Number(value[key] ?? 0);
    return Number.isFinite(n) && n >= 0 ? n : NaN;
  };
  const hours = part("days") * 24 + part("hours") + part("minutes") / 60 + part("seconds") / 3600;
  return Number.isFinite(hours) ? Math.min(hours, MAX_DAYS * 24) : null;
}

// Hours as a duration for the editor
function toDuration(hours) {
  const minutes = Math.round(hours * 60);
  return { days: Math.floor(minutes / 1440), hours: Math.floor((minutes % 1440) / 60), minutes: minutes % 60 };
}

// Hours ahead: "forecast" (duration, since 0.8.7) wins, then "days" (0
// allowed since 0.8.0), then the older "hours"; default 2 days
function hoursAhead(config) {
  const duration = durationHours(config.forecast);
  if (duration !== null) return duration;
  const days = dayCount(config.days);
  if (days !== null) return days * 24;
  const hours = Number(config.hours);
  return hours > 0 ? hours : durationHours(DEFAULT_FORECAST);
}

// Hours back: "history" (duration, since 0.8.7) wins, then "history_days"
// (since 0.8.0); default 12 hours
function hoursBack(config) {
  const duration = durationHours(config.history);
  if (duration !== null) return duration;
  const days = dayCount(config.history_days);
  return days !== null ? days * 24 : durationHours(DEFAULT_HISTORY);
}

// Saved from the editor: the durations replace the older day fields
function withDurations(config) {
  const result = { ...config };
  if (result.history && typeof result.history === "object") delete result.history_days;
  if (result.forecast && typeof result.forecast === "object") {
    delete result.days;
    delete result.hours;
  }
  return result;
}

// Forecast points from now to now + the chosen time; a shorter forecast ends
// earlier. The first point is the running 30-minute slot.
function visiblePoints(forecast, config, now = Date.now()) {
  const end = now + hoursAhead(config) * 3600e3;
  if (hoursAhead(config) === 0) return [];
  return (forecast || []).map((p) => ({ ...p, ts: Date.parse(p.time) })).filter((p) => p.ts <= end);
}

// State changes of an entity from the history API (compressed or full
// format) as [ms, number], invalid states left out
function historySamples(states, factor = 1) {
  return (states || [])
    .map((x) => [
      (x.lu ?? x.lc ?? Date.parse(x.last_updated ?? x.last_changed) / 1000) * 1000,
      Number.parseFloat(x.s ?? x.state) * factor,
    ])
    .filter(([ts, v]) => Number.isFinite(ts) && Number.isFinite(v));
}

// Measured values in steps (the value valid at each step) from now - back
// to now; the step before the first change has no value
function resample(samples, from, to, step = HISTORY_STEP) {
  const out = [];
  let i = -1;
  for (let ts = Math.ceil(from / step) * step; ts <= to; ts += step) {
    while (i + 1 < samples.length && samples[i + 1][0] <= ts) i += 1;
    out.push([ts, i >= 0 ? samples[i][1] : null]);
  }
  return out;
}

// Centred moving mean over `radius` steps on each side (3 = 30 minutes in
// 5-minute steps), so the measured curves are smooth like the 30-minute
// forecast (agreed 13 Dec 2026); a gap stays a gap
const SMOOTH_RADIUS = 3;
// The window shrinks symmetrically towards both ends, so the first and the
// last value are the measured ones and the curve does not lag behind at
// now (agreed 16 Dec 2026)
function smoothSteps(steps, radius = SMOOTH_RADIUS) {
  return steps.map(([ts, v], i) => {
    if (v === null) return [ts, null];
    const r = Math.min(radius, i, steps.length - 1 - i);
    let sum = 0;
    let n = 0;
    for (let j = i - r; j <= i + r; j += 1) {
      if (steps[j][1] === null) continue;
      sum += steps[j][1];
      n += 1;
    }
    return [ts, sum / n];
  });
}

// Look back points: { ts, h_soc, h_pv } in 5-minute steps before now, and
// one point at now itself. `live` holds the current states [ms, value] of
// the sensors: they are added to the history (which is fetched only every
// five minutes) and give the point at now, where the forecast starts too
// (agreed 16 Dec 2026).
// New data for an existing chart. Without zoom the time axis follows the
// data, e.g. when the history arrives after the first draw. setData draws
// itself; an extra redraw() right after it kept the old time range.
function refreshChart(u, data, zoomed) {
  if (zoomed) {
    u.setData(data, false);
    return;
  }
  u.setData(data, true);
  const xs = data[0];
  if (xs.length) u.setScale("x", { min: xs[0], max: xs[xs.length - 1] });
}

function historyPoints(soc, pv, config, now = Date.now(), live = {}) {
  const back = hoursBack(config) * 3600e3;
  if (!back) return [];
  const from = now - back;
  const steps = (samples, current) => {
    const all = [...(samples || [])];
    if (current && !(all.length && all[all.length - 1][0] > current[0])) all.push(current);
    const grid = resample(all, from, now).filter(([ts]) => ts < now);
    const last = grid.length ? grid[grid.length - 1][1] : null;
    grid.push([now, current ? current[1] : last]);
    return smoothSteps(grid);
  };
  const socs = steps(soc, live.soc);
  const pvs = new Map(steps(pv, live.pv));
  return socs
    .map(([ts, v]) => ({ ts, h_soc: v, h_pv: pvs.get(ts) ?? null }))
    .filter((p) => p.h_soc !== null || p.h_pv !== null);
}

// Current state of a sensor as [ms, value]; null if it has no number
function liveSample(state, factor = 1) {
  const value = Number.parseFloat(state?.state) * factor;
  const ts = Date.parse(state?.last_changed ?? state?.last_updated);
  return Number.isFinite(value) && Number.isFinite(ts) ? [ts, value] : null;
}

// Forecast from now on: the point at now gets the current state of charge
// for all battery curves (and the measured PV power for the PV curves, if
// there is one), so measured and forecast curves meet there; the forecast
// values otherwise come from the last forecast point at or before now. The
// forecast may be calculated a little before now (every minute).
function anchoredForecast(points, now, live = {}) {
  const before = points.filter((p) => p.ts <= now);
  const after = points.filter((p) => p.ts > now);
  const base = before.length ? before[before.length - 1] : null;
  if (!base) return after;
  const anchor = { ...base, ts: now };
  for (const q of QUANTILES) {
    if (live.soc && typeof anchor[q] === "number") anchor[q] = live.soc[1];
    if (live.pv && typeof anchor[`pv_${q}`] === "number") anchor[`pv_${q}`] = live.pv[1];
  }
  return [anchor, ...after];
}

// W, kW or MW to kW
function kwFactor(unit) {
  return { W: 0.001, kW: 1, MW: 1000 }[unit] ?? 0.001;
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

// What the editor shows: defaults, the saved settings, the durations also
// for cards that still have the older day fields
function editorData(config) {
  return {
    ...DEFAULTS,
    ...config,
    history: config.history ?? toDuration(hoursBack(config)),
    forecast: config.forecast ?? toDuration(hoursAhead(config)),
  };
}

// Visual editor: title, look back, look ahead, then one section each for battery and PV with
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
    { name: "history", selector: { duration: { enable_day: true } } },
    { name: "forecast", selector: { duration: { enable_day: true } } },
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

// Legend: battery, PV and the reserve (if there is one), always (agreed 16
// Dec 2026). `all` is the chart with every section on, `shown` the chart as
// drawn now; what is not drawn is greyed out.
function legendItems(all, t, shown = all) {
  const items = [];
  for (const [section, label] of [
    ["battery", `${t.batteryLegend} (%)`],
    ["pv", `${t.pvLegend} (kW)`],
  ]) {
    const first = all.series.find((s) => s.section === section && !s.fillOnly);
    if (!first) continue;
    const hidden = !shown.series.some((s) => s.section === section);
    // the battery is drawn as areas since 0.8.3
    items.push({ key: section, label, color: first.color, area: section === "battery", hidden });
  }
  if (all.reserve) {
    items.push({ key: "reserve", label: t.reserve, color: all.reserve.color, area: true, hidden: !shown.reserve });
  }
  return items;
}

// A tap on a legend entry switches its section the other way than the card
// settings, only for this view: the saved settings stay as they are (agreed
// 11 and 16 Dec 2026). `toggled` holds the keys tapped an odd number of times.
const LEGEND_SWITCH = { battery: "show_battery", pv: "show_pv", reserve: "show_reserve" };
function legendConfig(config, toggled) {
  const result = normalizeConfig(config);
  for (const key of toggled) if (LEGEND_SWITCH[key]) result[LEGEND_SWITCH[key]] = !result[LEGEND_SWITCH[key]];
  return result;
}

// Every section on: what the legend can offer
function allSections(config) {
  return { ...normalizeConfig(config), show_battery: true, show_pv: true, show_reserve: true };
}

// "Standard wiederherstellen": the settings of a new card; title, entity and
// HA's own keys (layout, visibility) stay (agreed 16 Dec 2026)
const KEPT_KEYS = ["type", "entity", "title", "grid_options", "layout_options", "view_layout", "visibility"];
function restoredConfig(config, pvMax) {
  const kept = Object.fromEntries(KEPT_KEYS.filter((k) => k in config).map((k) => [k, config[k]]));
  return {
    ...kept,
    history: { ...DEFAULT_HISTORY },
    forecast: { ...DEFAULT_FORECAST },
    ...DEFAULTS,
    ...NEW_CARD_AXES,
    pv_y_max: pvMax > 0 ? pvMax : DEFAULT_PV_MAX,
  };
}

// Thin lines; P10 solid, P50 dashed, P90 dotted (agreed 11 Dec 2026), for PV;
// the battery has areas only since 0.8.3
const LINE_WIDTH = 1.5;
// dash lengths in px: variant C, chosen 11 Dec 2026
const DASH = { p10: undefined, p50: [10, 8], p90: [1.5, 7] };

// Name of a curve in the tooltip, e.g. "Batterie, vorsichtig" (agreed 11 Dec 2026)
function curveLabel(s, t) {
  return `${s.section === "pv" ? t.pvLegend : t.batteryLegend}, ${t[s.quantile]}`;
}

// Curves of one section that are switched on and available, low to high
function enabledCurves(cfg, avail, section) {
  const s = SECTIONS[section];
  if (!cfg[s.master]) return [];
  return QUANTILES.filter((q) => avail[section][q] && cfg[s.toggle(q)]);
}

// Battery as a fan of areas without lines (agreed 16 Dec 2026): each area
// reaches down to the next lower curve that is on, the lowest down to the
// reserve or the axis, so each band has exactly its opacity. Opacity:
// optimistic 10 %, medium 50 %, cautious 90 %, measured opaque.
const AREA_OPACITY = { p90: 0.1, p50: 0.5, p10: 0.9, measured: 1 };

// Area between discharge limit and emergency discharge limit, in the chosen
// basis (real: e.g. 10 to 19 %, usable: 0 to 10 %); null if there is none
function reserveArea(cfg, limits) {
  if (!cfg.show_battery || !cfg.show_reserve) return null;
  return reserveRange(cfg, limits);
}

// The emergency reserve in the chosen basis, shown or not
function reserveRange(cfg, limits) {
  const { empty, reserve } = limits;
  if (typeof empty !== "number" || typeof reserve !== "number" || !(reserve > empty)) return null;
  return cfg.soc_basis === "usable" ? [0, usableSoc(reserve, empty)] : [empty, reserve];
}

// Battery axis minimum without a fixed value (agreed 16 Dec 2026): 0 %, or
// the top of the emergency reserve while the reserve is hidden; back to 0 %
// as soon as a battery curve shown goes below that top.
function autoMinimum(cfg, range, lowest) {
  if (!range || cfg.show_reserve) return 0;
  return Number.isFinite(lowest) && lowest < range[1] - 0.05 ? 0 : range[1];
}

// Data columns and series for uPlot. `points` are the forecast points,
// `history` the measured look back points before now. `limits` holds the
// discharge limit (empty) and the emergency discharge limit (reserve) in %.
// Order: battery areas, then the lines (measured solid, forecasts styled).
function chartSeries(points, config, avail, colors = {}, limits = {}, history = [], now = undefined) {
  const cfg = normalizeConfig(config);
  const usable = cfg.soc_basis === "usable" && typeof limits.empty === "number";
  const reserve = reserveArea(cfg, limits);
  // the battery area stops at the top of the emergency reserve, also while
  // the reserve area is hidden (agreed 11 Dec 2026)
  const range = reserveRange(cfg, limits);
  const floor = range ? range[1] : null;
  const lines = [];
  const areas = [];
  for (const section of Object.keys(SECTIONS)) {
    const s = SECTIONS[section];
    if (!cfg[s.master]) continue;
    const color = colorOf(cfg[s.color], colors[section], colors.resolve);
    const measuredKey = section === "battery" ? "h_soc" : "h_pv";
    const battery = section === "battery";
    // battery values without a line: for the tooltip and the cursor point
    const line = (key, quantile) => ({
      key, section, quantile, scale: s.scale, color, width: battery ? 0 : LINE_WIDTH, smooth: true,
      ...(battery ? { noLine: true } : {}),
    });
    const area = (key, quantile, below) => ({
      key, section, quantile, scale: s.scale, color, fillOnly: true, floor, smooth: true,
      opacity: AREA_OPACITY[quantile], below,
    });
    if (history.some((p) => typeof p[measuredKey] === "number")) {
      lines.push(line(measuredKey, "measured"));
      if (battery) areas.push(area(measuredKey, "measured", null));
    }
    let lower = null;
    for (const q of enabledCurves(cfg, avail, section)) {
      // smooth curves, monotone so no overshoot (agreed 13 Dec 2026)
      const entry = line(s.key(q), q);
      if (!battery && DASH[q]) entry.dash = DASH[q];
      if (battery) {
        areas.push(area(s.key(q), q, lower));
        lower = s.key(q);
      }
      lines.push(entry);
    }
  }
  // PV lines in front of the battery areas (agreed 16 Dec 2026; behind them
  // from 0.8.2, while the battery still had lines)
  const pvLines = lines.filter((x) => x.section === "pv");
  const series = [...areas, ...lines.filter((x) => x.section !== "pv"), ...pvLines];
  // look back, then forecast; a point at the same time (now) is one point
  const last = history[history.length - 1];
  const rest = points.filter((p) => !last || p.ts >= last.ts);
  const all =
    last && rest.length && rest[0].ts === last.ts
      ? [...history.slice(0, -1), { ...rest[0], ...last }, ...rest.slice(1)]
      : [...history, ...rest];
  const value = (p, x) => {
    let v = p[x.key];
    if (typeof v !== "number") return null;
    if (x.section === "battery" && usable) v = usableSoc(v, limits.empty);
    return x.fillOnly && x.floor !== null ? Math.max(v, x.floor) : v;
  };
  const data = [all.map((p) => p.ts / 1000), ...series.map((x) => all.map((p) => value(p, x)))];
  const battery = lines.some((x) => x.section === "battery");
  const yRange = fixedLimits(cfg, "y_min", "y_max");
  if (yRange[0] === null) {
    const lowest = Math.min(
      ...series.flatMap((x, i) => (x.section === "battery" && !x.fillOnly ? data[i + 1].filter((v) => v !== null) : [])),
    );
    yRange[0] = autoMinimum(cfg, range, lowest);
  }
  return {
    data,
    series,
    yRange,
    reserve: reserve && {
      range: reserve,
      color: colorOf(cfg.reserve_color, colorOf(RESERVE_COLOR), colors.resolve),
    },
    usable,
    batteryColor: colorOf(cfg.battery_color, colors.battery, colors.resolve),
    battery,
    pv: lines.some((x) => x.section === "pv"),
    pvSide: battery ? "right" : "left",
    pvRange: fixedLimits(cfg, "pv_y_min", "pv_y_max"),
    now: history.length && hoursAhead(cfg) > 0 ? now / 1000 : null,
    nowColor: colorOf(NOW_COLOR, THEME_COLORS.red, colors.resolve),
  };
}

// Y-axis labels from the minimum to the maximum (both labelled)
function percentSplits(min, max) {
  const step = [5, 10, 20, 25, 50].find((s) => (max - min) / s <= 5) ?? 50;
  const splits = [];
  for (let v = min; v < max; v += step) splits.push(v);
  if (max - splits[splits.length - 1] <= step / 2 && splits.length > 1) splits.pop();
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
    if (this._hass) this.hass = this._hass;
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

  // Dashboards detach and attach cards again (view or tab change, edit
  // mode). The chart is gone then, so draw it again on return; before 0.7.1
  // the card stayed empty until the forecast changed or the page reloaded.
  connectedCallback() {
    if (this._hass && this._config && !this._chart) {
      this._lastKey = undefined;
      this.hass = this._hass;
    }
  }

  disconnectedCallback() {
    this._destroyChart();
    this._lastKey = undefined;
  }

  getCardSize() {
    return 6;
  }

  // Rows "auto" by default: the card takes the height it needs, so the card
  // below does not overlap it (agreed 10 Dec 2026). Rows chosen in the
  // Layout tab: the chart fills the card (agreed 13 Dec 2026)
  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto", min_rows: 3 };
  }

  // A number of rows from the Layout tab: the card has a fixed height
  _fixedHeight() {
    return typeof this._config?.grid_options?.rows === "number";
  }

  _chartHeight(el) {
    return this._fixedHeight() ? Math.max(el.clientHeight, MIN_HEIGHT) : HEIGHT;
  }

  // A new card: title and axis limits filled in, so they can be cleared
  static getStubConfig(hass) {
    const card = new SimplePvForecastCard();
    const entity = card._findEntity(hass, "sensor", "soc_forecast") || "";
    const pvMax = Number(hass?.states?.[entity]?.attributes?.pv_max_power);
    return {
      entity,
      title: textFor(hass?.language).title,
      history: { ...DEFAULT_HISTORY },
      forecast: { ...DEFAULT_FORECAST },
      ...NEW_CARD_AXES,
      pv_y_max: pvMax > 0 ? pvMax : DEFAULT_PV_MAX,
    };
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
        ha-card.fixed { height: 100%; box-sizing: border-box; display: flex; flex-direction: column; }
        ha-card.fixed .chart { flex: 1 1 0; min-height: 0; overflow: hidden; }
        .msg { padding: 16px; color: var(--secondary-text-color); }
        .legend { display: flex; gap: 16px; flex-wrap: wrap; padding: 4px 16px 0; color: var(--secondary-text-color); font-size: 12px; }
        .legend button { all: unset; cursor: pointer; border-radius: 4px; padding: 2px 4px; margin: -2px -4px; }
        .legend button:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); }
        /* hidden: text and symbol grey, not struck through (agreed 16 Dec 2026) */
        .legend button.off { color: var(--disabled-text-color, #bdbdbd); }
        .legend button.off::before { border-top-color: var(--disabled-text-color, #bdbdbd); }
        .legend button.off.area::before { background: var(--disabled-text-color, #bdbdbd); }
        .legend button::before { content: ""; display: inline-block; width: 14px; height: 0; margin-right: 6px; vertical-align: middle; border-top: var(--w, 2px) var(--s, solid) var(--c); }
        .legend .area::before { height: 8px; border: none; background: var(--c); opacity: 0.25; }
        .tooltip { position: absolute; z-index: 2; pointer-events: none; display: none; padding: 6px 8px; border-radius: 6px;
          background: var(--card-background-color, #fff); color: var(--primary-text-color); font-size: 12px; line-height: 1.5;
          box-shadow: 0 1px 6px rgba(0, 0, 0, 0.25); white-space: nowrap; }
        .tooltip b { font-weight: 500; }
        .u-select { background: var(--primary-color, #03a9f4); opacity: 0.15; }
      </style>
      <ha-card><div class="chart"></div><div class="legend"></div></ha-card>`;
    this.shadowRoot.querySelector(".legend").addEventListener("click", (ev) => {
      const key = ev.target.closest?.("button[data-key]")?.dataset.key;
      if (key) this._toggleLegend(key);
    });
  }

  async _render() {
    this._shell();
    // a newer update wins over one that still waits for uPlot
    const token = (this._renderToken = (this._renderToken || 0) + 1);
    const t = this._text();
    const root = this.shadowRoot;
    // HA's own card header; an empty title shows none (agreed 11 Dec 2026)
    const title = typeof this._config.title === "string" ? this._config.title.trim() : "";
    const haCard = root.querySelector("ha-card");
    haCard.header = title || undefined;
    haCard.classList?.toggle("fixed", this._fixedHeight());
    const chartEl = root.querySelector(".chart");
    const legendEl = root.querySelector(".legend");
    const message = (text) => {
      this._destroyChart();
      chartEl.innerHTML = `<div class="msg">${esc(text)}</div>`;
      legendEl.innerHTML = "";
    };
    if (!this._state) return message(t.notFound);
    const now = Date.now();
    const live = this._live(this._state.attributes);
    const points = anchoredForecast(visiblePoints(this._state.attributes.forecast, this._config, now), now, live);
    const measured = this._history(this._state.attributes);
    const history = historyPoints(measured.soc, measured.pv, this._config, now, live);
    if (points.length < 2 && history.length < 2) return message(t.noData);
    let uPlot;
    try {
      uPlot = await loadUplot();
    } catch {
      return message(t.loadError);
    }
    if (token !== this._renderToken || !this._state) return;
    const c = this._colors();
    const attrs = this._state.attributes;
    const build = (config) =>
      chartSeries(
        points,
        config,
        availability(points),
        { battery: c.battery, pv: c.pv, resolve: c.resolve },
        { empty: attrs.empty_soc, reserve: attrs.reserve_soc, pvMax: attrs.pv_max_power },
        history,
        now,
      );
    const all = build(allSections(this._config));
    if (!all.series.length) return message(t.nothing);
    const spec = build(legendConfig(this._config, this._toggled));
    legendEl.innerHTML = this._legend(all, spec, t);

    const shape = JSON.stringify([spec.series, spec.yRange, spec.pvRange, spec.reserve, spec.usable, this._hass.language]);
    // the chart hooks read the newest spec: "now" moves with every update
    this._spec = spec;
    if (this._chart && shape === this._shape) {
      refreshChart(this._chart, spec.data, this._zoomed);
      return;
    }
    this._destroyChart();
    chartEl.innerHTML = "";
    this._shape = shape;
    this._uPlot = uPlot;
    this._chart = new uPlot(this._options(spec, t, c), spec.data, chartEl);
    this._observeSize(chartEl);
  }

  // Measured values for the look back from HA's history, cached for five
  // minutes. Returns what is there now; draws again once the answer arrives.
  _history(attrs) {
    const empty = { soc: [], pv: [] };
    const back = hoursBack(this._config) * 3600e3;
    const soc = attrs.soc_entity;
    const pv = attrs.pv_power_entity;
    if (!back || !soc || typeof this._hass?.callWS !== "function") return empty;
    const key = `${soc}|${pv}|${back}`;
    const cached = this._measured?.key === key ? this._measured : undefined;
    const now = Date.now();
    if ((cached && now - cached.at < HISTORY_REFRESH) || this._measuring) return cached || empty;
    this._measuring = true;
    this._hass
      .callWS({
        type: "history/history_during_period",
        start_time: new Date(now - back - HISTORY_STEP).toISOString(),
        entity_ids: [soc, pv].filter(Boolean),
        minimal_response: true,
        no_attributes: true,
        significant_changes_only: false,
      })
      .then((result) => {
        const unit = this._hass.states[pv]?.attributes?.unit_of_measurement;
        this._measured = {
          key,
          at: Date.now(),
          soc: historySamples(result?.[soc]),
          pv: pv ? historySamples(result?.[pv], kwFactor(unit)) : [],
        };
      })
      .catch(() => {
        this._measured = { key, at: Date.now(), ...empty };
      })
      .finally(() => {
        this._measuring = false;
        if (this.isConnected !== false) this._render();
      });
    return cached || empty;
  }

  // Current states of the state of charge and the PV power sensor
  _live(attrs) {
    const states = this._hass?.states || {};
    const pv = states[attrs.pv_power_entity];
    return {
      soc: liveSample(states[attrs.soc_entity]),
      pv: pv ? liveSample(pv, kwFactor(pv.attributes?.unit_of_measurement)) : null,
    };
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

  // "Batterie (%)" and "Photovoltaik (kW)" without P10/P50/P90: the line
  // style and the tooltip tell the curves apart (agreed 11 Dec 2026)
  // Each entry is a button that hides or shows its curves (agreed 11 Dec 2026)
  _legend(all, shown, t) {
    return legendItems(all, t, shown)
      .map((item) => {
        const style = item.area ? `--c:${item.color}` : `--c:${item.color};--w:${LINE_WIDTH}px;--s:solid`;
        const cls = [item.area ? "area" : "", item.hidden ? "off" : ""].filter(Boolean).join(" ");
        return `<button type="button" data-key="${item.key}" class="${cls}" style="${style}" aria-pressed="${!item.hidden}">${esc(item.label)}</button>`;
      })
      .join("");
  }

  get _toggled() {
    if (!this.__toggled) this.__toggled = new Set();
    return this.__toggled;
  }

  // Click on a legend entry: switch its curves off or on again
  _toggleLegend(key) {
    if (!LEGEND_SWITCH[key]) return;
    const toggled = this._toggled;
    if (toggled.has(key)) toggled.delete(key);
    else toggled.add(key);
    this._render();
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
      ...spec.series.map((s) =>
        s.fillOnly
          ? {
              // area under a battery curve, down to the reserve or the axis
              label: "",
              scale: s.scale,
              stroke: "transparent",
              width: 0,
              // a band (down to the next curve) gets its fill from `bands`
              ...(s.below ? {} : { fill: alpha(s.color, s.opacity ?? 0.18), fillTo: (u) => s.floor ?? u.scales[s.scale].min }),
              ...(s.smooth && this._uPlot ? { paths: this._uPlot.paths.spline() } : {}),
              points: { show: false },
            }
          : {
              label: curveLabel(s, t),
              scale: s.scale,
              stroke: s.noLine ? "transparent" : s.color,
              width: s.width,
              ...(s.dash ? { dash: s.dash, cap: "round" } : {}),
              ...(s.smooth && this._uPlot ? { paths: this._uPlot.paths.spline() } : {}),
              points: { show: false },
              spanGaps: true,
            },
      ),
    ];

    const axes = [
      {
        stroke: c.text,
        // no grid lines, only the ticks (agreed 16 Dec 2026)
        grid: { show: false },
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
        grid: { show: false },
        ticks: { stroke: c.grid },
        splits: (u) => percentSplits(u.scales["%"].min, u.scales["%"].max),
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
        grid: { show: false },
        ticks: { stroke: c.grid },
        values: (u, splits) => splits.map((v) => `${number.format(v)} kW`),
        size: 56,
      });
    }

    const card = this;
    return {
      width,
      height: this._chartHeight(this.shadowRoot.querySelector(".chart")),
      legend: { show: false },
      cursor: {
        drag: { x: true, y: false, setScale: true },
        points: {
          size: (u, i) => (spec.series[i - 1]?.fillOnly ? 0 : 7),
          stroke: (u, i) => spec.series[i - 1]?.color,
          fill: (u, i) => spec.series[i - 1]?.color,
        },
      },
      select: { show: true },
      scales: {
        x: { time: true },
        "%": { range: (u, min, max) => axisRange(spec.yRange, min, max, "%") },
        kW: { range: (u, min, max) => axisRange(spec.pvRange, min, max, "kW") },
      },
      series,
      bands: spec.series.flatMap((s, i) => {
        if (!s.fillOnly || !s.below) return [];
        const low = spec.series.findIndex((x) => x.fillOnly && x.key === s.below);
        return low < 0 ? [] : [{ series: [i + 1, low + 1], fill: alpha(s.color, s.opacity) }];
      }),
      axes,
      hooks: {
        // card._spec, not the spec of the first draw: the "now" line stood
        // still while the page stayed open (fixed in 0.8.9)
        drawClear: [(u) => card._drawReserve(u, card._spec ?? spec)],
        draw: [(u) => card._drawExtras(u, card._spec ?? spec, c, t)],
        setCursor: [(u) => card._tooltip(u, card._spec ?? spec, t, fmtFull, number)],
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

  _drawExtras(u, spec, c, t) {
    const { ctx, bbox } = u;
    ctx.save();
    ctx.beginPath();
    ctx.rect(bbox.left, bbox.top, bbox.width, bbox.height);
    ctx.clip();
    ctx.lineWidth = devicePixelRatio;
    // days: thin grey lines (agreed 16 Dec 2026)
    ctx.strokeStyle = c.text;
    ctx.globalAlpha = 0.35;
    // solid, also after a dashed PV line
    ctx.setLineDash([]);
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
    // now: red, dashed like the 50 % curve (agreed 11 Dec 2026)
    if (spec.now !== null) {
      const x = Math.round(u.valToPos(spec.now, "x", true));
      ctx.globalAlpha = 1;
      ctx.strokeStyle = spec.nowColor;
      ctx.lineWidth = LINE_WIDTH * devicePixelRatio;
      ctx.setLineDash(DASH.p50.map((d) => d * devicePixelRatio));
      ctx.beginPath();
      ctx.moveTo(x, bbox.top);
      ctx.lineTo(x, bbox.top + bbox.height);
      ctx.stroke();
      // labelled "Jetzt" at the top, right of the line (agreed 12 Dec 2026)
      const dpr = devicePixelRatio;
      ctx.font = `${12 * dpr}px ${getComputedStyle(this).fontFamily || "sans-serif"}`;
      ctx.fillStyle = spec.nowColor;
      ctx.textBaseline = "top";
      ctx.textAlign = "left";
      ctx.fillText(t.now, x + 4 * dpr, bbox.top + 4 * dpr);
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
    // battery first in the tooltip, although PV is drawn first
    for (const section of ["battery", "pv"]) {
      spec.series.forEach((s, i) => {
        const value = u.data[i + 1][idx];
        if (value == null || s.fillOnly || s.section !== section) return;
        const label = curveLabel(s, t);
        rows.push(`${esc(label)}: ${esc(number.format(value))} ${section === "pv" ? "kW" : "%"}`);
      });
    }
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
      if (!this._chart) return;
      const size = { width: Math.max(el.clientWidth - 16, 200), height: this._chartHeight(el) };
      if (size.width !== this._chart.width || size.height !== this._chart.height) this._chart.setSize(size);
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
        this._config = withDurations(ev.detail.value);
        this.dispatchEvent(
          new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }),
        );
        this._render();
      });
      this._error = document.createElement("ha-alert");
      this._error.alertType = "warning";
      // at the very bottom: back to the settings of a new card (agreed 16 Dec 2026)
      this._restore = document.createElement("ha-button");
      this._restore.style.marginTop = "16px";
      this._restore.addEventListener("click", () => this._restoreDefaults());
      this.append(this._form, this._error, this._restore);
    }
    this._restore.textContent = t.restore;
    const card = new SimplePvForecastCard();
    const entityId = this._config.entity || card._findEntity(this._hass, "sensor", "soc_forecast");
    const attrs = this._hass.states[entityId]?.attributes || {};
    const forecast = attrs.forecast || [];
    this._form.hass = this._hass;
    this._form.data = editorData(this._config);
    this._form.schema = editorSchema(availability(forecast), t);
    this._form.computeLabel = (field) =>
      ({ title: t.titleField })[field.name] ?? t[field.name] ?? field.title ?? field.name;
    this._pvMax = Number(attrs.pv_max_power);
    const error = validateConfig(this._config);
    this._error.textContent = error ? t[error] : "";
    this._error.style.display = error ? "" : "none";
  }
}

SimplePvForecastCardEditor.prototype._restoreDefaults = function () {
  this._config = restoredConfig(this._config, this._pvMax);
  this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
  this._render();
};

SimplePvForecastCard.logic = {
  refreshChart,
  DEFAULTS,
  normalizeConfig,
  validateConfig,
  fixedLimits,
  axisRange,
  NEW_CARD_AXES,
  hoursAhead,
  hoursBack,
  durationHours,
  toDuration,
  withDurations,
  editorData,
  DEFAULT_HISTORY,
  DEFAULT_FORECAST,
  historySamples,
  resample,
  smoothSteps,
  liveSample,
  anchoredForecast,
  historyPoints,
  kwFactor,
  visiblePoints,
  availability,
  editorSchema,
  chartSeries,
  enabledCurves,
  AREA_OPACITY,
  autoMinimum,
  restoredConfig,
  allSections,
  DASH,
  curveLabel,
  legendItems,
  legendConfig,
  colorOf,
  usableSoc,
  THEME_COLORS,
  TEXT,
  alpha,
  percentSplits,
  cardInfo,
};

// Card picker entry (agreed 22 Dec 2026): the name is the product name, the
// description follows the language. HA asks once while loading, before the
// card knows hass, so read the language HA set on the page.
function cardInfo(language) {
  const de = String(language || "").toLowerCase().startsWith("de");
  return {
    name: "SimplePV",
    description: de ? "Ladezustand- und PV-Prognose" : "State of charge and PV forecast",
  };
}

function pageLanguage() {
  try {
    const stored = globalThis.localStorage?.getItem("selectedLanguage");
    if (stored) return JSON.parse(stored);
  } catch {
    // no storage or no JSON: fall back to the page
  }
  return globalThis.document?.documentElement?.lang || globalThis.navigator?.language || "en";
}

if (!customElements.get("simple-pv-forecast-card")) {
  customElements.define("simple-pv-forecast-card", SimplePvForecastCard);
  customElements.define("simple-pv-forecast-card-editor", SimplePvForecastCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "simple-pv-forecast-card",
    ...cardInfo(pageLanguage()),
    preview: true,
  });
}
