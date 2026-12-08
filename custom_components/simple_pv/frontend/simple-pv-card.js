// Battery forecast card for Simple PV. Plain web component, no build step and
// no third-party chart library. Shown in the card picker as "Battery forecast".

const TEXT = {
  en: {
    title: "Battery forecast",
    cautious: "Cautious (P10)",
    expected: "Expected (P50)",
    optimistic: "Optimistic (P90)",
    range: "Range cautious (P10) to optimistic (P90)",
    now: "now",
    noData: "No forecast yet",
    notFound: "Entity not found",
    reserve: "Discharge limit",
    days: "Days",
    titleField: "Title",
    entityField: "Entity",
  },
  de: {
    title: "Batterieprognose",
    cautious: "Vorsichtig (P10)",
    expected: "Erwartet (P50)",
    optimistic: "Optimistisch (P90)",
    range: "Spanne vorsichtig (P10) bis optimistisch (P90)",
    now: "jetzt",
    noData: "Noch keine Prognose",
    notFound: "Entität nicht gefunden",
    reserve: "Entladegrenze",
    days: "Tage",
    titleField: "Titel",
    entityField: "Entität",
  },
};

// Days shown by default; the forecast rarely reaches beyond 7 days (Solcast)
const DEFAULT_DAYS = 2;
const MAX_DAYS = 7;

const W = 600;
const H = 220;
const PAD = { left: 36, right: 12, top: 12, bottom: 28 };

function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

class SimplePvForecastCard extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._lastKey = undefined;
  }

  // Hours ahead: "days" wins, the older "hours" option still works
  _hoursAhead() {
    const days = Number(this._config.days);
    if (days > 0) return Math.min(days, MAX_DAYS) * 24;
    const hours = Number(this._config.hours);
    return hours > 0 ? hours : DEFAULT_DAYS * 24;
  }

  // Forecast points from now to now + the chosen time. A shorter forecast
  // simply ends at its last point.
  _visiblePoints(forecast, now = Date.now()) {
    const end = now + this._hoursAhead() * 3600e3;
    return (forecast || []).map((p) => ({ ...p, ts: Date.parse(p.time) })).filter((p) => p.ts <= end);
  }

  set hass(hass) {
    this._hass = hass;
    const entityId = this._entityId();
    const state = entityId ? hass.states[entityId] : undefined;
    const reserveId = this._config.reserve_entity || this._findEntity(hass, "number", "battery_min_soc");
    const reserve = reserveId ? hass.states[reserveId] : undefined;
    const key = `${state?.last_updated}|${reserve?.state}|${hass.language}`;
    if (key === this._lastKey) return;
    this._lastKey = key;
    this._render(state, reserve ? Number(reserve.state) : undefined);
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: 4, min_rows: 3 };
  }

  static getStubConfig(hass) {
    const card = new SimplePvForecastCard();
    return { entity: card._findEntity(hass, "sensor", "soc_forecast") || "", days: DEFAULT_DAYS };
  }

  // Visual editor (Home Assistant builds the form from this schema)
  static getConfigForm() {
    return {
      schema: [
        { name: "days", selector: { number: { min: 1, max: MAX_DAYS, step: 1, mode: "slider" } } },
        { name: "title", selector: { text: {} } },
        { name: "entity", selector: { entity: { filter: { integration: "simple_pv", domain: "sensor" } } } },
      ],
      computeLabel: (field, hass) => {
        const lang = (hass?.language || "en").split("-")[0];
        const t = TEXT[lang] || TEXT.en;
        return { days: t.days, title: t.titleField, entity: t.entityField }[field.name];
      },
    };
  }

  _text() {
    const lang = (this._hass?.language || "en").split("-")[0];
    return TEXT[lang] || TEXT.en;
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

  _render(state, minSoc) {
    const t = this._text();
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const title = this._config.title ?? t.title;
    const header = title ? `<h1 class="card-header">${esc(title)}</h1>` : "";
    let body;
    if (!state) {
      body = `<div class="msg">${esc(t.notFound)}</div>`;
    } else {
      const shown = this._visiblePoints(state.attributes.forecast);
      body = shown.length < 2 ? `<div class="msg">${esc(t.noData)}</div>` : this._chart(shown, minSoc, t);
    }
    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding-bottom: 8px; }
        .card-header { margin: 0; padding: 16px 16px 4px; font-size: 1.2em; font-weight: 500; }
        svg { display: block; width: 100%; height: auto; }
        .grid { stroke: var(--divider-color); stroke-width: 1; }
        .axis { fill: var(--secondary-text-color); font-size: 11px; }
        .band { fill: var(--info-color, #039be5); fill-opacity: 0.18; }
        .p50 { fill: none; stroke: var(--info-color, #039be5); stroke-width: 2.5; }
        .edge-solid { fill: none; stroke: var(--info-color, #039be5); stroke-width: 1.5; }
        .reserve { stroke: var(--error-color, #db4437); stroke-width: 1; stroke-dasharray: 4 4; }
        .day { stroke: var(--secondary-text-color); stroke-opacity: 0.5; stroke-width: 1; }
        .dot { fill: var(--info-color, #039be5); stroke: var(--card-background-color, #fff); stroke-width: 2; }
        .legend { display: flex; gap: 16px; flex-wrap: wrap; padding: 0 16px; color: var(--secondary-text-color); font-size: 12px; }
        .legend span::before { content: ""; display: inline-block; width: 14px; height: 0; margin-right: 6px; vertical-align: middle; border-top: 2.5px solid var(--info-color, #039be5); }
        .legend .r::before { height: 8px; border: none; background: var(--info-color, #039be5); opacity: 0.25; }
        .legend .e::before { border-top: 1px dashed var(--error-color, #db4437); }
        .msg { padding: 16px; color: var(--secondary-text-color); }
      </style>
      <ha-card>${header}${body}</ha-card>`;
  }

  _chart(points, minSoc, t) {
    const lang = this._hass?.locale?.language || this._hass?.language || "en";
    const x0 = points[0].ts;
    const x1 = points[points.length - 1].ts;
    const iw = W - PAD.left - PAD.right;
    const ih = H - PAD.top - PAD.bottom;
    const X = (ts) => PAD.left + ((ts - x0) / (x1 - x0)) * iw;
    const Y = (v) => PAD.top + (1 - Math.min(Math.max(v, 0), 100) / 100) * ih;
    const line = (key) => points.map((p, i) => `${i ? "L" : "M"}${X(p.ts).toFixed(1)} ${Y(p[key]).toFixed(1)}`).join("");
    const has = (key) => points.every((p) => typeof p[key] === "number");
    const band = has("p10") && has("p90");
    const median = has("p50");
    const lower = points
      .slice()
      .reverse()
      .map((p) => `L${X(p.ts).toFixed(1)} ${Y(p.p10).toFixed(1)}`)
      .join("");

    let grid = "";
    for (const v of [0, 25, 50, 75, 100]) {
      grid += `<line class="grid" x1="${PAD.left}" x2="${W - PAD.right}" y1="${Y(v)}" y2="${Y(v)}"/>`;
      grid += `<text class="axis" x="${PAD.left - 6}" y="${Y(v) + 4}" text-anchor="end">${v}%</text>`;
    }

    let days = "";
    const midnight = new Date(x0);
    midnight.setHours(24, 0, 0, 0);
    for (let d = midnight.getTime(); d < x1; d += 864e5) {
      days += `<line class="day" x1="${X(d)}" x2="${X(d)}" y1="${PAD.top}" y2="${H - PAD.bottom}"/>`;
    }
    let ticks = "";
    const tick = new Date(x0);
    tick.setMinutes(0, 0, 0);
    tick.setHours(Math.ceil((tick.getHours() + 1) / 6) * 6);
    const fmtDay = new Intl.DateTimeFormat(lang, { weekday: "short" });
    const fmtHour = new Intl.DateTimeFormat(lang, { hour: "numeric" });
    for (let ts = tick.getTime(); ts <= x1; ts += 6 * 3600e3) {
      const date = new Date(ts);
      const label = date.getHours() === 0 ? fmtDay.format(date) : fmtHour.format(date);
      ticks += `<text class="axis" x="${X(ts)}" y="${H - 8}" text-anchor="middle">${esc(label)}</text>`;
    }

    const reserve =
      minSoc !== undefined && !Number.isNaN(minSoc)
        ? `<line class="reserve" x1="${PAD.left}" x2="${W - PAD.right}" y1="${Y(minSoc)}" y2="${Y(minSoc)}"/>`
        : "";
    const first = points[0];
    const firstValue = median ? first.p50 : band ? (first.p10 + first.p90) / 2 : undefined;
    const legend = `
      <div class="legend">
        ${median ? `<span>${esc(t.expected)}</span>` : ""}
        ${band ? `<span class="r">${esc(t.range)}</span>` : ""}
        ${reserve ? `<span class="e">${esc(t.reserve)}</span>` : ""}
      </div>`;
    return `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t.title)}">
        ${grid}${days}${reserve}
        ${band ? `<path class="band" d="${line("p90")}${lower}Z"/>` : ""}
        ${band ? `<path class="edge-solid" d="${line("p10")}"/><path class="edge-solid" d="${line("p90")}"/>` : ""}
        ${median ? `<path class="p50" d="${line("p50")}"/>` : ""}
        ${firstValue !== undefined ? `<circle class="dot" cx="${X(first.ts)}" cy="${Y(firstValue)}" r="4"/>` : ""}
        ${ticks}
      </svg>${legend}`;
  }
}

if (!customElements.get("simple-pv-forecast-card")) {
  customElements.define("simple-pv-forecast-card", SimplePvForecastCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "simple-pv-forecast-card",
    name: "Battery forecast (SimplePV)",
    description: "State-of-charge forecast with P10 to P90 range",
    preview: true,
  });
}
