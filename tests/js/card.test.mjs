// Tests for the battery forecast card (agreed 8 and 10 Dec 2026).
// Run: node --test tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SOURCE = new URL("../../custom_components/simple_pv/frontend/simple-pv-card.js", import.meta.url);

function loadCard() {
  const registry = new Map();
  const context = {
    HTMLElement: class {},
    customElements: { get: (n) => registry.get(n), define: (n, c) => registry.set(n, c) },
    window: {},
    Intl,
    Date,
    Number,
    Math,
    String,
    JSON,
  };
  vm.runInNewContext(readFileSync(SOURCE, "utf8"), context);
  return registry.get("simple-pv-forecast-card");
}

const Card = loadCard();
const L = Card.logic;
const NOW = Date.parse("2026-12-08T22:00:00+01:00");

// 7 days of 30-minute points from now; Solcast-like (all curves) or P50 only
function week({ quantiles = true } = {}) {
  return Array.from({ length: 7 * 48 }, (_, i) => ({
    time: new Date(NOW + i * 1800e3).toISOString(),
    p50: 50,
    pv_p50: 2,
    ...(quantiles ? { p10: 40, p90: 60, pv_p10: 1, pv_p90: 3 } : {}),
  }));
}
const SOLCAST = week();
const FORECAST_SOLAR = week({ quantiles: false });

// Values from the card context are plain data again after a JSON round trip
const plain = (value) => JSON.parse(JSON.stringify(value));
const fields = (schema) => plain(schema.map((f) => f.name));
const visible = (config, forecast = SOLCAST) => L.visiblePoints(forecast, config, NOW);

// ---------------------------------------------------------- days (8 Dec)

test("Days: three days show exactly now to now + 72 h", () => {
  const shown = visible({ days: 3 });
  assert.equal(shown[0].ts, NOW);
  assert.equal(shown.at(-1).ts, NOW + 72 * 3600e3);
  assert.equal(shown.length, 3 * 48 + 1);
});

test("Days: default is two days (since 0.8.4), the old hours option still works", () => {
  assert.equal(L.hoursAhead({}), 48);
  assert.equal(L.hoursAhead({ hours: 30 }), 30);
  assert.equal(L.hoursAhead({ hours: 30, days: 4 }), 96);
  // since 0.8.0: 0 is allowed, the editor accepts up to 30 days
  assert.equal(L.hoursAhead({ days: 40 }), 30 * 24);
  assert.equal(L.hoursAhead({ days: 0 }), 0);
});

test("Days: a shorter forecast ends at its last point without errors", () => {
  const twoDays = SOLCAST.slice(0, 2 * 48);
  const shown = visible({ days: 7 }, twoDays);
  assert.equal(shown.length, twoDays.length);
  assert.equal(shown.at(-1).time, twoDays.at(-1).time);
  assert.equal(L.visiblePoints(undefined, { days: 7 }, NOW).length, 0);
});

// ------------------------------------- editor and curves (10 Dec, round 2)

const SOLCAST_AVAIL = () => L.availability(visible({}));
const MEDIAN_AVAIL = () => L.availability(visible({}, FORECAST_SOLAR));
const section = (schema, name) => schema.find((f) => f.name === name);
const LIMITS = { empty: 10, reserve: 19 };
// Tests before 0.6.2 assume every curve on, the real state of charge and
// theme colours; the defaults of 0.6.2 are tested on their own below
// (since 0.8.3 also PV and the reserve on, both off by default now)
const ALL = {
  show_pv: true, show_reserve: true, reserve_color: "teal",
  show_p90: true, show_pv_p10: true, show_pv_p90: true, soc_basis: "real", battery_color: null, pv_color: null,
};
// The lines only, battery first as in the tooltip; the battery areas
// (fill-only series) and the drawing order are tested on their own
const bySection = (x) => (x.section === "pv" ? 1 : 0);
const lines = (s) => {
  const kept = s.series
    .map((x, i) => [x, s.data?.[i + 1]])
    .filter(([x]) => !x.fillOnly)
    .sort(([a], [b]) => bySection(a) - bySection(b));
  return { ...s, series: kept.map(([x]) => x), data: s.data && [s.data[0], ...kept.map(([, d]) => d)] };
};
const spec = (config, avail = SOLCAST_AVAIL(), colors = { battery: "#039be5", pv: "#ffa600" }, limits = LIMITS) =>
  lines(plain(L.chartSeries(visible({}), { ...ALL, ...config }, avail, colors, limits)));
const keys = (s) => s.series.map((x) => x.key);

test("Test 1: editor order title, days, battery, photovoltaics; no entity picker", () => {
  const schema = L.editorSchema(SOLCAST_AVAIL());
  // since 0.8.0 look back comes before look ahead (durations since 0.8.7)
  assert.deepEqual(fields(schema), ["title", "history", "forecast", "battery_section", "pv_section"]);
  assert.deepEqual(fields(section(schema, "battery_section").schema), [
    "show_battery", "battery_color", "soc_basis", "show_p10", "show_p50", "show_p90", "show_reserve", "reserve_color",
    "y_min", "y_max",
  ]);
  assert.deepEqual(fields(section(schema, "pv_section").schema), [
    "show_pv", "pv_color", "show_pv_p10", "show_pv_p50", "show_pv_p90", "pv_y_min", "pv_y_max",
  ]);
  assert.ok(section(schema, "battery_section").flatten);
  assert.ok(section(schema, "forecast").selector.duration);
});

test("Test 1: a new card is titled 'Strom Prognose' in German (changed for 0.6.0)", () => {
  assert.equal(Card.getStubConfig({ language: "de", entities: {}, states: {} }).title, "Strom Prognose");
});

test("Test 2: a section's main switch hides all its curves (and the reserve area)", () => {
  const noBattery = spec({ show_battery: false });
  assert.deepEqual(keys(noBattery), ["pv_p10", "pv_p50", "pv_p90"]);
  assert.equal(noBattery.reserve, null);
  const noPv = spec({ show_pv: false });
  assert.deepEqual(keys(noPv), ["p10", "p50", "p90"]);
  assert.deepEqual(noPv.reserve.range, [10, 19]);
});

test("Test 3: one colour per section, also for its area", () => {
  const s = spec({ battery_color: [10, 20, 30], pv_color: [200, 100, 0] });
  for (const x of s.series) assert.equal(x.color, x.section === "pv" ? "rgb(200, 100, 0)" : "rgb(10, 20, 30)");
  const full = plain(L.chartSeries(visible({}), { ...ALL, battery_color: [10, 20, 30] }, SOLCAST_AVAIL(), {}, LIMITS));
  assert.ok(full.series.filter((x) => x.fillOnly).every((x) => x.color === "rgb(10, 20, 30)"));
  // no colour chosen: the theme colour
  assert.equal(spec({}).series[0].color, "#039be5");
  assert.equal(L.alpha("rgb(10, 20, 30)", 0.2), "rgba(10, 20, 30,0.2)");
});

test("Test 4: switches for P10/P90 only when the forecast provides them, all on by default", () => {
  const schema = L.editorSchema(MEDIAN_AVAIL());
  assert.deepEqual(fields(section(schema, "battery_section").schema).filter((n) => n.startsWith("show_p")), ["show_p50"]);
  assert.deepEqual(fields(section(schema, "pv_section").schema).filter((n) => n.startsWith("show_pv_")), ["show_pv_p50"]);
  assert.deepEqual(keys(spec({}, MEDIAN_AVAIL())), ["p50", "pv_p50"]);
  assert.deepEqual(keys(spec({})), ["p10", "p50", "p90", "pv_p10", "pv_p50", "pv_p90"]);
});

test("Test 6: PV in kW on the right, on the left when the battery is off", () => {
  const s = spec({});
  assert.ok(s.series.filter((x) => x.section === "pv").every((x) => x.scale === "kW"));
  assert.equal(s.pvSide, "right");
  assert.equal(spec({ show_battery: false }).pvSide, "left");
});

test("Test 7: y-axis range with validation (min below max)", () => {
  assert.deepEqual(spec({ y_min: 10, y_max: 90 }).yRange, [10, 90]);
  assert.equal(L.validateConfig({ y_min: 50, y_max: 50 }), "yError");
  assert.equal(L.validateConfig({ y_min: 10, y_max: 90 }), null);
  // invalid: the card scales automatically until it is fixed (since 0.7.1)
  // (the automatic minimum is 0 % with the reserve shown, since 0.8.3)
  assert.deepEqual(spec({ y_min: 60, y_max: 40 }).yRange, [0, null]);
  const battery = section(L.editorSchema(SOLCAST_AVAIL()), "battery_section").schema;
  const min = battery.find((f) => f.name === "y_min").selector.number;
  const max = battery.find((f) => f.name === "y_max").selector.number;
  assert.deepEqual([min.min, min.max, max.min, max.max], [0, 99, 1, 100]);
  assert.deepEqual(plain(L.percentSplits(10, 90)), [10, 30, 50, 70, 90]);
  assert.deepEqual(plain(L.percentSplits(0, 100)), [0, 20, 40, 60, 80, 100]);
});

test("Test 8: the card asks for no fixed height, so nothing overlaps it", () => {
  // "auto" since 0.8.2: still the height it needs unless rows are chosen
  const options = new Card().getGridOptions();
  assert.equal(options.rows, "auto");
});

// Bugfixes 0.5.1 (agreed 10 Dec 2026)

test("Fix 1: colour fields use HA's colour list (ui_color), which works with a mouse", () => {
  const schema = L.editorSchema(SOLCAST_AVAIL());
  for (const [name, key] of [["battery_section", "battery_color"], ["pv_section", "pv_color"]]) {
    const field = section(schema, name).schema.find((f) => f.name === key);
    assert.deepEqual(plain(field.selector), { ui_color: {} });
  }
  // a theme colour name is drawn in that theme's colour
  const resolve = (name) => ({ green: "#43a047", "deep-purple": "#6e41ab" })[name];
  const s = spec({ battery_color: "green", pv_color: "deep-purple" }, SOLCAST_AVAIL(), {
    battery: "#039be5",
    pv: "#ffa600",
    resolve,
  });
  for (const x of s.series) assert.equal(x.color, x.section === "pv" ? "#6e41ab" : "#43a047");
  // colours from 0.5.0 ([r, g, b]) and YAML colours keep working
  assert.equal(L.colorOf([1, 2, 3], "#000", resolve), "rgb(1, 2, 3)");
  assert.equal(L.colorOf("#123456", "#000", resolve), "#123456");
});

// Version 0.6.0 (agreed 10 Dec 2026)

test("0.6 title: HA's card header, 'Strom Prognose' by default", () => {
  assert.equal(L.TEXT.de.title, "Strom Prognose");
  assert.equal(L.TEXT.en.title, "Power forecast");
});

test("0.6 colours: an HA colour name never becomes the bright CSS colour", () => {
  // the theme does not answer (yet): HA's own value, not CSS "lime"
  assert.equal(L.colorOf("lime", "#000"), "#cddc39");
  assert.equal(L.colorOf("lime", "#000", () => undefined), "#cddc39");
  assert.equal(L.colorOf("lime", "#000", () => "#abcdef"), "#abcdef");
  for (const name of ["red", "green", "yellow", "deep-purple", "blue-grey", "primary"]) assert.ok(L.THEME_COLORS[name]);
});

test("0.6 reserve area: between discharge limit and emergency discharge limit, switchable", () => {
  const s = spec({});
  assert.deepEqual(s.reserve, { range: [10, 19], color: "#009688" });
  assert.equal(spec({ reserve_color: "red" }).reserve.color, "#f44336");
  assert.equal(spec({ show_reserve: false }).reserve, null);
  // the old switch of the dashed line still hides it
  assert.equal(spec({ show_reserve: undefined, show_limit: false }).reserve, null);
  // equal limits (both 0 % after setup): no area
  assert.equal(spec({}, SOLCAST_AVAIL(), undefined, { empty: 0, reserve: 0 }).reserve, null);
  // the dashed line is gone
  assert.equal(s.limit, undefined);
});

test("0.6 basis: curves on the real or on the usable state of charge", () => {
  const real = spec({});
  const usable = spec({ soc_basis: "usable" });
  assert.equal(real.usable, false);
  assert.equal(usable.usable, true);
  const col = (s, key) => s.data[s.series.findIndex((x) => x.key === key) + 1];
  col(real, "p50").forEach((v, i) => {
    assert.ok(Math.abs(col(usable, "p50")[i] - Math.max(((v - 10) * 10) / 9, 0)) < 1e-9);
  });
  // PV stays in kW
  assert.deepEqual(col(usable, "pv_p50"), col(real, "pv_p50"));
  // the area moves to 0 .. 10 %
  assert.deepEqual(usable.reserve.range, [0, 10]);
  assert.equal(L.usableSoc(55, 10), 50);
  assert.equal(L.usableSoc(5, 10), 0);
  // in the editor, right after the colour
  const battery = section(L.editorSchema(SOLCAST_AVAIL()), "battery_section").schema;
  const basis = battery.find((f) => f.name === "soc_basis");
  assert.deepEqual(plain(basis.selector.select.options.map((o) => o.value)), ["real", "usable"]);
});

test("0.6 axis: the left axis has the battery colour", () => {
  assert.equal(spec({}).batteryColor, "#039be5");
  assert.equal(spec({ battery_color: "lime" }).batteryColor, "#cddc39");
});

// Version 0.6.1 (agreed 10 Dec 2026)

// Version 0.6.2 (agreed 10 Dec 2026)

test("0.6.2 defaults of a new card", () => {
  // (PV and reserve off by default since 0.8.3)
  const s = lines(plain(L.chartSeries(visible({}), { show_pv: true, show_reserve: true }, SOLCAST_AVAIL(), { battery: "#039be5", pv: "#ffa600" }, LIMITS)));
  // battery green, all forecasts (P90 since 0.8.4) on the usable state of charge; PV orange, P50
  assert.deepEqual(keys(s), ["p10", "p50", "p90", "pv_p50"]);
  assert.equal(s.usable, true);
  for (const x of s.series) assert.equal(x.color, x.section === "pv" ? "#ff9800" : "#4caf50");
  // reserve area (yellow since 0.8.3), only when discharge limit < emergency discharge limit
  assert.deepEqual(s.reserve, { range: [0, 10], color: "#ffeb3b" });
  const equal = plain(L.chartSeries(visible({}), { show_reserve: true }, SOLCAST_AVAIL(), {}, { empty: 19, reserve: 19 }));
  assert.equal(equal.reserve, null);
  assert.equal(L.hoursAhead({}), 48);
  const d = L.DEFAULTS;
  assert.deepEqual(
    [d.battery_color, d.soc_basis, d.show_p10, d.show_p50, d.show_p90, d.show_reserve, d.reserve_color],
    ["green", "usable", true, true, true, false, "yellow"], // optimistic on since 0.8.4
  );
  assert.deepEqual([d.show_pv, d.pv_color, d.show_pv_p10, d.show_pv_p50, d.show_pv_p90], [false, "orange", false, true, false]);
  // without a discharge limit from the integration, "usable" draws the real values
  const noLimits = plain(L.chartSeries(visible({}), {}, SOLCAST_AVAIL(), {}, {}));
  assert.equal(noLimits.usable, false);
});

test("0.6.2 names: forecasts and the reserve switch", () => {
  const de = L.TEXT.de;
  assert.deepEqual(
    [de.show_p10, de.show_p50, de.show_p90],
    // renamed in 0.7.2
    ["Prognose vorsichtig (90 % Sicherheit)", "Prognose mittel (50 % Sicherheit)", "Prognose optimistisch (10 % Sicherheit)"],
  );
  assert.deepEqual([de.show_pv_p10, de.show_pv_p50, de.show_pv_p90], [de.show_p10, de.show_p50, de.show_p90]);
  assert.equal(de.show_reserve, "Notstrom-Reserve");
  assert.equal(de.title, "Strom Prognose");
});

// Version 0.7.1 (agreed 11 Dec 2026)

test("0.7.1 title: an empty title shows no header, like HA's own cards", () => {
  for (const title of [undefined, "", "  "]) {
    const header = { header: "old" };
    const card = new Card();
    card._shell = () => {};
    card.shadowRoot = {
      querySelector: (sel) => (sel === "ha-card" ? header : { innerHTML: "" }),
    };
    card._config = title === undefined ? {} : { title };
    card._hass = { language: "de" };
    card._destroyChart = () => {};
    card._render();
    assert.equal(header.header, undefined);
  }
});

test("0.7.1 lines: P10 solid, P50 dashed, P90 dotted, for PV (the battery has no lines since 0.8.3)", () => {
  const s = spec({});
  for (const x of s.series.filter((x) => x.section === "pv")) {
    assert.equal(x.width, 1.5);
    assert.equal(JSON.stringify(x.dash), JSON.stringify(L.DASH[x.quantile]));
  }
  assert.equal(L.DASH.p10, undefined);
  assert.ok(L.DASH.p50[0] > L.DASH.p90[0]); // dashes longer than dots
});

test("0.7.1 areas: PV has none (battery: one area per curve since 0.8.3)", () => {
  const full = plain(L.chartSeries(visible({}), ALL, SOLCAST_AVAIL(), {}, LIMITS));
  assert.ok(full.series.filter((x) => x.fillOnly).every((x) => x.section === "battery"));
});

test("0.7.1 reserve colour: named 'Farbe Notstrom-Reserve', yellow (Gelb) by default since 0.8.3", () => {
  assert.equal(L.TEXT.de.reserve_color, "Farbe Notstrom-Reserve");
  assert.equal(L.DEFAULTS.reserve_color, "yellow");
  assert.equal(L.THEME_COLORS.teal, "#009688");
});

test("0.7.1 axes: empty limits scale automatically, battery and PV", () => {
  // battery: the automatic minimum (0 % with the reserve shown, since 0.8.3)
  assert.deepEqual(spec({}).yRange, [0, null]);
  assert.deepEqual(spec({}).pvRange, [null, null]);
  assert.deepEqual(spec({ y_min: 20 }).yRange, [20, null]);
  assert.deepEqual(spec({ pv_y_max: "" }).pvRange, [null, null]);
  assert.deepEqual(spec({ pv_y_min: 1, pv_y_max: 6 }).pvRange, [1, 6]);
  assert.deepEqual(spec({ pv_y_min: 8, pv_y_max: 5 }).pvRange, [null, null]);
  assert.equal(L.validateConfig({ pv_y_min: 8, pv_y_max: 5 }), "pvYError");
  assert.equal(L.validateConfig({ pv_y_min: 12 }), null);
  // automatic: % in steps of 20 within 0-100, kW from 0 with room on top
  assert.deepEqual(plain(L.axisRange([null, null], 23, 87, "%")), [0, 100]);
  assert.deepEqual(plain(L.axisRange([null, null], 47, 70, "%")), [40, 80]);
  assert.deepEqual(plain(L.axisRange([null, null], 0, 100, "%")), [0, 100]);
  assert.deepEqual(plain(L.axisRange([30, null], 23, 87, "%")), [30, 100]);
  assert.deepEqual(plain(L.axisRange([null, null], 0, 6.3, "kW")), [0, 7]);
  assert.deepEqual(plain(L.axisRange([null, null], 0, 2, "kW")), [0, 2.5]);
  assert.deepEqual(plain(L.axisRange([null, null], 0, 0, "kW")), [0, 0.5]);
  assert.deepEqual(plain(L.axisRange([null, 4], 0, 6.3, "kW")), [0, 4]);
  // the editor no longer refills a cleared field
  for (const key of ["y_min", "y_max", "pv_y_min", "pv_y_max"]) assert.equal(L.DEFAULTS[key], undefined);
});

test("0.7.1 new card: title and axis limits filled in, PV maximum = max. PV power", () => {
  const hass = {
    language: "de",
    entities: { "sensor.f": { entity_id: "sensor.f", platform: "simple_pv", translation_key: "soc_forecast" } },
    states: { "sensor.f": { attributes: { pv_max_power: 8.5 } } },
  };
  assert.deepEqual(plain(Card.getStubConfig(hass)), {
    entity: "sensor.f",
    title: "Strom Prognose",
    history: { days: 0, hours: 12, minutes: 0 },
    forecast: { days: 2, hours: 0, minutes: 0 },
    y_max: 100,
    pv_y_min: 0,
    pv_y_max: 8.5,
  });
  assert.equal(Card.getStubConfig({ language: "en", entities: {}, states: {} }).pv_y_max, 10);
});

test("0.7.1 empty card: drawn again when the dashboard attaches it again", () => {
  const card = new Card();
  let renders = 0;
  card._render = () => {
    renders += 1;
  };
  card._entityId = () => "sensor.f";
  card.setConfig({});
  const hass = { language: "de", states: { "sensor.f": { last_updated: "1" } } };
  card.hass = hass;
  card.hass = hass; // unchanged state: no new drawing
  assert.equal(renders, 1);
  card._destroyChart = () => {};
  card.disconnectedCallback(); // view change: the chart is removed
  card.connectedCallback(); // back: drawn again without a new state
  assert.equal(renders, 2);
});

// Version 0.7.2 (agreed 11 Dec 2026)

test("0.7.2 legend: 'Batterie (%)' and 'Photovoltaik (kW)' without P10/P50/P90", () => {
  const de = L.TEXT.de;
  const items = plain(L.legendItems(spec({ soc_basis: "usable" }), de));
  assert.deepEqual(items.map((i) => i.label), ["Batterie (%)", "Photovoltaik (kW)", "Notstrom-Reserve"]);
  assert.deepEqual(plain(L.legendItems(spec({ soc_basis: "real" }), de)).map((i) => i.label)[0], "Batterie (%)");
  assert.deepEqual(plain(L.legendItems(spec({ show_battery: false }), L.TEXT.en)).map((i) => i.label), ["Photovoltaics (kW)"]);
});

test("0.7.2 lines: variant C, dashes 10/8 px, dots 7 px apart", () => {
  assert.deepEqual(plain(L.DASH.p50), [10, 8]);
  assert.deepEqual(plain(L.DASH.p90), [1.5, 7]);
});

test("0.7.2 names: cautious/medium/optimistic with certainty, in editor and tooltip", () => {
  const de = L.TEXT.de;
  assert.deepEqual([de.show_pv_p10, de.show_pv_p50, de.show_pv_p90], [de.show_p10, de.show_p50, de.show_p90]);
  assert.equal(L.TEXT.en.show_p50, "Forecast medium (50% certainty)");
  const s = spec({});
  const labels = s.series.map((x) => L.curveLabel(x, de));
  assert.deepEqual(labels, [
    "Batterie, vorsichtig",
    "Batterie, mittel",
    "Batterie, optimistisch",
    "Photovoltaik, vorsichtig",
    "Photovoltaik, mittel",
    "Photovoltaik, optimistisch",
  ]);
});

// Version 0.8.0: look back and now line (agreed 11 Dec 2026)

const H = 3600e3;
const SOC_HISTORY = [
  { s: "40", lu: (NOW - 30 * H) / 1000 },
  { s: "55", lu: (NOW - 20 * H) / 1000 },
  { s: "unavailable", lu: (NOW - 10 * H) / 1000 },
  { s: "60", lu: (NOW - 5 * H) / 1000 },
];

test("0.8.0 days back and ahead: the older day fields still work (editor fields since 0.8.7: durations)", () => {
  assert.equal(L.hoursBack({ history_days: 1 }), 24);
  assert.equal(L.hoursBack({ history_days: 0 }), 0);
  assert.equal(L.hoursBack({ history_days: 2 }), 48);
  assert.equal(L.validateConfig({ days: 0, history_days: 0 }), "daysError");
  assert.equal(L.validateConfig({ days: 0 }), null);
  assert.equal(L.visiblePoints(SOLCAST, { days: 0 }, NOW).length, 0);
});

test("0.8.0 history: state changes in 5-minute steps, the last value holds, invalid ones left out", () => {
  const samples = plain(L.historySamples(SOC_HISTORY));
  assert.deepEqual(samples.map((x) => x[1]), [40, 55, 60]);
  // the full format works as well; W become kW
  const full = plain(L.historySamples([{ state: "1500", last_updated: new Date(NOW).toISOString() }], L.kwFactor("W")));
  assert.deepEqual(full, [[NOW, 1.5]]);
  const steps = plain(L.resample(samples, NOW - 24 * H, NOW));
  assert.equal(steps.length, 24 * 12 + 1);
  assert.equal(steps[0][1], 40); // valid since 30 h before
  assert.equal(steps[4 * 12][1], 55); // changed 20 h before
  assert.equal(steps.at(-1)[1], 60);
  // before the first change there is no value
  assert.equal(plain(L.resample(samples, NOW - 40 * H, NOW))[0][1], null);
});

test("0.8.0 look back: measured battery and PV before now, forecast from now on", () => {
  const pv = L.historySamples([{ s: "2000", lu: (NOW - 2 * H) / 1000 }], L.kwFactor("W"));
  const history = L.historyPoints(L.historySamples(SOC_HISTORY), pv, { history_days: 1 }, NOW);
  assert.equal(history[0].ts, NOW - 24 * H);
  // before now, and since 0.8.6 one point at now itself, where the forecast starts
  assert.ok(history.slice(0, -1).every((p) => p.ts < NOW));
  assert.equal(history.at(-1).ts, NOW);
  assert.equal(history.at(-1).h_pv, 2);
  assert.equal(L.historyPoints(L.historySamples(SOC_HISTORY), pv, { history_days: 0 }, NOW).length, 0);

  const s = plain(L.chartSeries(visible({}), { ...ALL }, SOLCAST_AVAIL(), { battery: "#039be5", pv: "#ffa600" }, LIMITS, history, NOW));
  const measured = lines(s).series.filter((x) => x.quantile === "measured");
  assert.deepEqual(measured.map((x) => x.key), ["h_soc", "h_pv"]);
  // same colour as the forecast, solid
  assert.deepEqual(measured.map((x) => x.color), ["#039be5", "#ffa600"]);
  assert.ok(measured.every((x) => x.dash === undefined));
  // x values: the look back, then the forecast
  assert.equal(s.data[0][0], (NOW - 24 * H) / 1000);
  assert.equal(s.data[0].at(-1), visible({}).at(-1).ts / 1000);
  // now line in red
  assert.equal(s.now, NOW / 1000);
  assert.equal(s.nowColor, "#f44336");
  assert.equal(L.curveLabel(measured[0], L.TEXT.de), "Batterie, gemessen");
  assert.equal(L.curveLabel(measured[1], L.TEXT.de), "Photovoltaik, gemessen");
});

test("0.8.0 areas: battery look back and forecast filled, never into the emergency reserve", () => {
  const history = L.historyPoints(L.historySamples([{ s: "15", lu: (NOW - 30 * H) / 1000 }]), [], {}, NOW);
  const s = plain(L.chartSeries(visible({}), { ...ALL, soc_basis: "real" }, SOLCAST_AVAIL(), {}, LIMITS, history, NOW));
  const areas = s.series.filter((x) => x.fillOnly);
  assert.deepEqual(areas.map((x) => x.key), ["h_soc", "p10", "p50", "p90"]);
  assert.ok(areas.every((x) => x.floor === 19 && x.section === "battery"));
  // the measured 15 % lies inside the reserve: the area stays at its top
  const column = s.data[s.series.findIndex((x) => x.fillOnly && x.key === "h_soc") + 1];
  assert.ok(column.filter((v) => v !== null).every((v) => v === 19));
  // since 0.8.1 the area also stops there while the reserve area is hidden
  const plainArea = plain(L.chartSeries(visible({}), { ...ALL, show_reserve: false }, SOLCAST_AVAIL(), {}, LIMITS));
  assert.ok(plainArea.series.filter((x) => x.fillOnly).every((x) => x.floor === 19));
  // PV has no area
  assert.ok(s.series.filter((x) => x.fillOnly).every((x) => x.section === "battery"));
});

// Version 0.8.1 (agreed 11 Dec 2026), legend changed for 0.8.3

const ON = { show_pv: true, show_reserve: true };
const configured = (config = ON) => plain(L.chartSeries(visible({}), config, SOLCAST_AVAIL(), {}, LIMITS));
const tapped = (keys, config = ON) => plain(L.chartSeries(visible({}), L.legendConfig(config, new Set(keys)), SOLCAST_AVAIL(), {}, LIMITS));
const legend = (keys = [], config = ON) => plain(L.legendItems(configured(L.allSections(config)), L.TEXT.de, tapped(keys, config)));

test("0.8.1 legend: a tap on 'Batterie (%)' hides all battery curves, areas and the reserve", () => {
  const s = tapped(["battery"]);
  assert.ok(s.series.every((x) => x.section === "pv"));
  assert.equal(s.reserve, null);
  // the kW axis moves to the left, as with the switch in the settings
  assert.equal(s.pvSide, "left");
  assert.deepEqual(s, configured({ ...ON, show_battery: false }));
});

test("0.8.1 legend: a tap on 'Photovoltaik (kW)' hides all PV curves", () => {
  const s = tapped(["pv"]);
  assert.ok(s.series.every((x) => x.section === "battery"));
  assert.equal(s.pv, false);
  assert.deepEqual(s, configured({ ...ON, show_pv: false }));
});

test("0.8.1 legend: a tap on 'Notstrom-Reserve' hides only the reserve area", () => {
  const s = tapped(["reserve"]);
  assert.equal(s.reserve, null);
  assert.deepEqual(s.series, configured().series);
});

test("0.8.1 legend: a second tap shows exactly what the settings show", () => {
  const card = new Card();
  let renders = 0;
  card._render = () => {
    renders += 1;
  };
  card._toggleLegend("battery");
  assert.deepEqual([...card._toggled], ["battery"]);
  card._toggleLegend("battery");
  assert.equal(card._toggled.size, 0);
  card._toggleLegend("unknown");
  assert.equal(renders, 2);
  // what the settings switched off stays off
  const s = tapped([], { ...ON, show_p50: false });
  assert.deepEqual(s, configured({ ...ON, show_p50: false }));
});

test("0.8.1 legend: hidden entries stay in the legend, greyed out; the settings are not changed", () => {
  const items = legend(["battery"]);
  assert.deepEqual(items.map((i) => [i.key, i.label, i.hidden]), [
    ["battery", "Batterie (%)", true],
    ["pv", "Photovoltaik (kW)", false],
    // without the battery the reserve is hidden as well
    ["reserve", "Notstrom-Reserve", true],
  ]);
  assert.deepEqual(legend(["reserve"]).map((i) => i.hidden), [false, false, true]);
  const config = { show_battery: true };
  L.legendConfig(config, new Set(["battery", "pv", "reserve"]));
  assert.deepEqual(config, { show_battery: true });
});

test("0.8.1 legend: everything hidden leaves an empty chart with the legend", () => {
  const history = L.historyPoints(L.historySamples(SOC_HISTORY), [], {}, NOW);
  const s = plain(L.chartSeries(visible({}), L.legendConfig(ON, new Set(["battery", "pv"])), SOLCAST_AVAIL(), {}, LIMITS, history, NOW));
  assert.equal(s.series.length, 0);
  assert.equal(s.now, NOW / 1000);
  assert.equal(legend(["battery", "pv"]).length, 3);
});

test("0.8.1 areas: usable basis, reserve 0-10 %: battery areas end at 10 %, never inside the reserve", () => {
  const history = L.historyPoints(L.historySamples(SOC_HISTORY), [], {}, NOW);
  const low = visible({}).map((p) => ({ ...p, p10: 12, p50: 15 }));
  for (const config of [{ show_reserve: true }, {}]) {
    const s = plain(L.chartSeries(low, { soc_basis: "usable", ...config }, L.availability(low), {}, LIMITS, history, NOW));
    const areas = s.series.map((x, i) => [x, s.data[i + 1]]).filter(([x]) => x.fillOnly);
    assert.deepEqual(areas.map(([x]) => x.key), ["h_soc", "p10", "p50", "p90"]);
    for (const [x, column] of areas) {
      assert.equal(x.floor, 10);
      assert.ok(column.every((v) => v === null || v >= 10));
    }
  }
  assert.deepEqual(configured({ ...ON, soc_basis: "usable" }).reserve.range, [0, 10]);
});

// Version 0.8.2 (agreed 12 Dec 2026)

test("0.8.2 order, changed for 0.8.4: PV is drawn in front of the battery areas", () => {
  const history = L.historyPoints(L.historySamples(SOC_HISTORY), [], {}, NOW);
  const s = plain(L.chartSeries(visible({}), { show_pv: true, show_pv_p10: true }, SOLCAST_AVAIL(), {}, LIMITS, history, NOW));
  const order = s.series.map((x) => `${x.section}${x.fillOnly ? " area" : ""}`);
  // (one area per battery curve since 0.8.3)
  assert.deepEqual(order, ["battery area", "battery area", "battery area", "battery area", "battery", "battery", "battery", "battery", "pv", "pv"]);
});

test("0.8.2 now line: labelled 'Jetzt' (en: 'Now')", () => {
  assert.equal(L.TEXT.de.now, "Jetzt");
  assert.equal(L.TEXT.en.now, "Now");
});

test("0.8.2 curves: all battery and PV curves smooth, forecast and measured", () => {
  const history = L.historyPoints(L.historySamples(SOC_HISTORY), [], {}, NOW);
  const s = plain(L.chartSeries(visible({}), { show_pv_p10: true }, SOLCAST_AVAIL(), {}, LIMITS, history, NOW));
  assert.ok(s.series.length > 4);
  for (const x of s.series) assert.equal(x.smooth, true, x.key);
});

test("0.8.2 measured: a jump becomes a smooth 30-minute transition, gaps stay gaps", () => {
  const steps = [0, 0, 0, 0, 7, 7, 7, 7].map((v, i) => [i * 300e3, v]);
  const smooth = plain(L.smoothSteps(steps)).map(([, v]) => v);
  // the window shrinks towards both ends (since 0.8.6): the ends stay measured
  assert.deepEqual(smooth, [0, 0, 7 / 5, 3, 4, 28 / 5, 7, 7]);
  assert.deepEqual(plain(L.smoothSteps([[0, null], [1, 2], [2, 4]])), [[0, null], [1, 3], [2, 4]]);
  // a constant value stays exactly the same
  assert.ok(plain(L.smoothSteps(steps.map(([t]) => [t, 15]))).every(([, v]) => v === 15));
});

test("0.8.2 height: automatic by default; rows from the Layout tab make the chart fill the card", () => {
  const card = new Card();
  const options = card.getGridOptions();
  assert.deepEqual([options.rows, options.min_rows, options.columns, options.min_columns], ["auto", 3, 12, 6]);
  card.setConfig({});
  assert.equal(card._fixedHeight(), false);
  assert.equal(card._chartHeight({ clientHeight: 500 }), 240);
  card.setConfig({ grid_options: { rows: "auto" } });
  assert.equal(card._fixedHeight(), false);
  card.setConfig({ grid_options: { rows: 8 } });
  assert.equal(card._fixedHeight(), true);
  assert.equal(card._chartHeight({ clientHeight: 330 }), 330);
  // never smaller than 80 px
  assert.equal(card._chartHeight({ clientHeight: 20 }), 80);
});

// Version 0.8.3 (agreed 16 Dec 2026)

test("0.8.3 axis minimum: 0 % without a reserve or with the reserve shown", () => {
  const low = visible({}).map((p) => ({ ...p, p10: 30, p50: 40 }));
  const min = (config, limits = LIMITS, points = low) =>
    plain(L.chartSeries(points, config, L.availability(points), {}, limits)).yRange[0];
  assert.equal(min({ show_reserve: true }), 0);
  assert.equal(min({ show_reserve: true, soc_basis: "real" }), 0);
  assert.equal(min({}, {}), 0); // no reserve defined
  assert.equal(min({}, { empty: 0, reserve: 0 }), 0);
});

test("0.8.3 axis minimum: top of the reserve while it is hidden, 0 % once a curve goes below", () => {
  const high = visible({}).map((p) => ({ ...p, p10: 30, p50: 40 }));
  const min = (config, points) => plain(L.chartSeries(points, config, L.availability(points), {}, LIMITS)).yRange[0];
  assert.equal(min({}, high), 10); // usable: reserve 0-10 %
  assert.equal(min({ soc_basis: "real" }, high), 19);
  // the cautious curve reaches 19 % real = 10 % usable: still the top
  const atTop = high.map((p, i) => ({ ...p, p10: i === 5 ? 19 : 30 }));
  assert.equal(min({}, atTop), 10);
  // it goes into the reserve: the whole range from 0 %
  const below = high.map((p, i) => ({ ...p, p10: i === 5 ? 15 : 30 }));
  assert.equal(min({}, below), 0);
  // a curve that is switched off does not count
  assert.equal(min({ show_p10: false }, below), 10);
  // measured values count as well
  const history = L.historyPoints(L.historySamples([{ s: "12", lu: (NOW - 30 * H) / 1000 }]), [], {}, NOW);
  assert.equal(plain(L.chartSeries(high, {}, L.availability(high), {}, LIMITS, history, NOW)).yRange[0], 0);
  // hidden in the legend counts like switched off; a fixed minimum wins
  assert.equal(plain(L.chartSeries(high, L.legendConfig({ show_reserve: true }, new Set(["reserve"])), L.availability(high), {}, LIMITS)).yRange[0], 10);
  assert.equal(min({ y_min: 5 }, high), 5);
  assert.equal(L.autoMinimum({ show_reserve: false }, [0, 10], 10.01), 10);
  assert.equal(L.autoMinimum({ show_reserve: false }, [0, 10], 9), 0);
});

test("0.8.3 defaults of a new card: PV off, reserve off and yellow, all battery forecasts on (0.8.4), minimum empty", () => {
  const d = L.DEFAULTS;
  assert.deepEqual([d.show_pv, d.show_reserve, d.reserve_color, d.show_p10, d.show_p50, d.show_p90], [false, false, "yellow", true, true, true]);
  assert.equal(L.NEW_CARD_AXES.y_min, undefined);
  assert.equal(L.NEW_CARD_AXES.y_max, 100);
});

test("0.8.3 'Standard wiederherstellen': settings of a new card, title, entity and layout stay", () => {
  const old = {
    type: "custom:simple-pv-forecast-card", entity: "sensor.f", title: "Mein Akku", grid_options: { rows: 8 },
    visibility: [{ condition: "screen" }], days: 7, history_days: 2, y_min: 0, y_max: 80, show_pv: true,
    battery_color: "red", show_p90: true, reserve_color: "teal", pv_y_max: 3, show_limit: false,
  };
  const r = plain(L.restoredConfig(old, 8.5));
  assert.deepEqual(r, {
    type: "custom:simple-pv-forecast-card", entity: "sensor.f", title: "Mein Akku", grid_options: { rows: 8 },
    visibility: [{ condition: "screen" }], history: { days: 0, hours: 12, minutes: 0 }, forecast: { days: 2, hours: 0, minutes: 0 }, ...plain(L.DEFAULTS), y_max: 100, pv_y_min: 0, pv_y_max: 8.5,
  });
  assert.equal("y_min" in r, false);
  assert.equal(L.restoredConfig({}, NaN).pv_y_max, 10);
  assert.equal(L.TEXT.de.restore, "Standard wiederherstellen");
  assert.equal(L.TEXT.en.restore, "Restore defaults");
});

test("0.8.3 legend: battery, PV and reserve always listed; what is off in the settings greyed, a tap shows it", () => {
  // new card: PV and reserve off
  assert.deepEqual(legend([], {}).map((i) => [i.key, i.hidden]), [["battery", false], ["pv", true], ["reserve", true]]);
  const s = tapped(["pv", "reserve"], {});
  assert.ok(s.series.some((x) => x.section === "pv"));
  assert.deepEqual(s.reserve.range, [0, 10]);
  assert.deepEqual(legend(["pv", "reserve"], {}).map((i) => i.hidden), [false, false, false]);
  // without a reserve from the integration no reserve entry
  const noReserve = plain(L.legendItems(plain(L.chartSeries(visible({}), L.allSections({}), SOLCAST_AVAIL(), {}, {})), L.TEXT.de));
  assert.deepEqual(noReserve.map((i) => i.key), ["battery", "pv"]);
  // the battery entry shows an area
  assert.equal(legend([], {})[0].area, true);
});

test("0.8.3 fan: battery as areas only, each down to the next lower curve, with its own opacity", () => {
  const history = L.historyPoints(L.historySamples(SOC_HISTORY), [], {}, NOW);
  const s = plain(L.chartSeries(visible({}), { show_p90: true }, SOLCAST_AVAIL(), {}, LIMITS, history, NOW));
  const areas = s.series.filter((x) => x.fillOnly);
  assert.deepEqual(areas.map((x) => [x.key, x.below, x.opacity]), [
    ["h_soc", null, 1],
    ["p10", null, 0.9],
    ["p50", "p10", 0.5],
    ["p90", "p50", 0.1],
  ]);
  // no line on top: the battery values stay for the tooltip, without a stroke
  const batteryLines = s.series.filter((x) => x.section === "battery" && !x.fillOnly);
  assert.ok(batteryLines.every((x) => x.noLine && x.width === 0 && x.dash === undefined));
  // with cautious off, medium reaches down to the reserve
  const noP10 = plain(L.chartSeries(visible({}), { show_p10: false, show_p90: true }, SOLCAST_AVAIL(), {}, LIMITS));
  assert.deepEqual(noP10.series.filter((x) => x.fillOnly).map((x) => [x.key, x.below]), [["p50", null], ["p90", "p50"]]);
  // PV keeps its lines
  const pv = plain(L.chartSeries(visible({}), { show_pv: true }, SOLCAST_AVAIL(), {}, LIMITS)).series.filter((x) => x.section === "pv");
  assert.ok(pv.every((x) => x.width === 1.5 && !x.noLine));
});

test("0.8.3 axis labels: from the reserve top 10 % no crowded 90 % and 100 %", () => {
  assert.deepEqual(plain(L.percentSplits(10, 100)), [10, 30, 50, 70, 100]);
  assert.deepEqual(plain(L.percentSplits(0, 100)), [0, 20, 40, 60, 80, 100]);
});

// Version 0.8.4 (agreed 16 Dec 2026)

test("0.8.4 defaults: two days ahead, the full battery fan", () => {
  assert.equal(L.hoursAhead({}), 48);
  const s = plain(L.chartSeries(visible({}), {}, SOLCAST_AVAIL(), {}, LIMITS));
  assert.deepEqual(s.series.filter((x) => x.fillOnly).map((x) => x.key), ["p10", "p50", "p90"]);
  assert.equal(L.hoursAhead(L.restoredConfig({}, 5)), 48);
});

test("0.8.4 legend: a hidden entry is greyed (text and symbol), not struck through", () => {
  const src = readFileSync(SOURCE, "utf8");
  const off = src.split("\n").filter((l) => l.includes(".legend button.off"));
  assert.ok(off.length >= 3);
  assert.ok(off.every((l) => !l.includes("line-through") && l.includes("--disabled-text-color")));
});

// Version 0.8.6: measured and forecast curves meet at now (agreed 16 Dec 2026)

const MIN = 60e3;

test("0.8.6 now: measured and all forecast curves meet at the current state of charge", () => {
  // charging: 30 % an hour ago, 40 % half an hour ago, now 42.2 % (since 2 minutes)
  const soc = [[NOW - 60 * MIN, 30], [NOW - 30 * MIN, 40]];
  const live = { soc: [NOW - 2 * MIN, 42.2] };
  // forecast calculated 40 s ago: its first point says 41.9 %
  const raw = visible({}).map((p, i) => (i === 0 ? { ...p, ts: NOW - 40e3, p10: 41.9, p50: 41.9, p90: 41.9 } : p));
  const points = L.anchoredForecast(raw, NOW, live);
  const history = L.historyPoints(soc, [], {}, NOW, live);
  assert.equal(history.at(-1).ts, NOW);
  assert.equal(history.at(-1).h_soc, 42.2);
  assert.equal(points[0].ts, NOW);
  assert.deepEqual([points[0].p10, points[0].p50, points[0].p90], [42.2, 42.2, 42.2]);
  const s = plain(L.chartSeries(points, { soc_basis: "real" }, L.availability(points), {}, LIMITS, history, NOW));
  const at = s.data[0].indexOf(NOW / 1000);
  assert.ok(at > 0);
  // exactly one x value at now, all battery series there with 42.2 %
  assert.equal(s.data[0].filter((x) => x === NOW / 1000).length, 1);
  const lines = s.series.map((x, i) => [x, s.data[i + 1][at]]).filter(([x]) => !x.fillOnly && x.section === "battery");
  assert.deepEqual(lines.map(([x, v]) => [x.key, v]), [["h_soc", 42.2], ["p10", 42.2], ["p50", 42.2], ["p90", 42.2]]);
});

test("0.8.6 now: no gap when the forecast was calculated before the last 5-minute step", () => {
  // page loaded at 13:40:10, forecast calculated at 13:39:50
  const now = Date.parse("2026-12-16T13:40:10+01:00");
  const raw = [
    { time: new Date(now - 20e3).toISOString(), p10: 40, p50: 40, p90: 40, pv_p10: 1, pv_p50: 1, pv_p90: 1 },
    { time: new Date(Date.parse("2026-12-16T14:00:00+01:00")).toISOString(), p10: 45, p50: 46, p90: 47, pv_p10: 1, pv_p50: 1, pv_p90: 1 },
  ];
  const points = L.anchoredForecast(L.visiblePoints(raw, { days: 1 }, now), now, {});
  const history = L.historyPoints([[now - 3 * H, 39]], [], {}, now, {});
  const s = plain(L.chartSeries(points, { soc_basis: "real" }, L.availability(points), {}, LIMITS, history, now));
  const p50 = s.series.findIndex((x) => x.key === "p50" && !x.fillOnly) + 1;
  // the forecast has a value at now (from the point 20 s before) and at 14:00
  const xs = s.data[0];
  assert.equal(s.data[p50][xs.indexOf(now / 1000)], 40);
  assert.equal(s.data[p50][xs.indexOf(Date.parse("2026-12-16T14:00:00+01:00") / 1000)], 46);
  // the last 5-minute step 13:40:00 lies before now and has the measured value
  assert.ok(xs.includes(Date.parse("2026-12-16T13:40:00+01:00") / 1000));
});

test("0.8.6 now: values that changed after the last history fetch are used", () => {
  // history fetched with 30 % up to now; the sensor shows 35 % since 12 minutes
  const history = L.historyPoints([[NOW - 2 * H, 30]], [], {}, NOW, { soc: [NOW - 12 * MIN, 35] });
  const steps = history.filter((p) => p.ts >= NOW - 5 * MIN);
  assert.ok(steps.every((p) => p.h_soc > 33));
  assert.equal(history.at(-1).h_soc, 35);
  // a live value older than the history does not go back in time
  const old = L.historyPoints([[NOW - 2 * H, 30], [NOW - H, 31]], [], {}, NOW, { soc: [NOW - 90 * MIN, 31] });
  assert.equal(old.at(-1).h_soc, 31);
});

test("0.8.6 now: live states, PV in kW; unavailable states are left out", () => {
  const at = new Date(NOW).toISOString();
  assert.deepEqual(plain(L.liveSample({ state: "42.5", last_changed: at })), [NOW, 42.5]);
  assert.deepEqual(plain(L.liveSample({ state: "1500", last_changed: at }, L.kwFactor("W"))), [NOW, 1.5]);
  assert.equal(L.liveSample({ state: "unavailable", last_changed: at }), null);
  assert.equal(L.liveSample(undefined), null);
  // without a live state the forecast still starts at now, with its own values
  const points = L.anchoredForecast(visible({}).map((p) => ({ ...p, ts: p.ts - 30e3 })), NOW, {});
  assert.equal(points[0].ts, NOW);
  assert.equal(points[0].p50, 50);
});

// Version 0.8.7: look back and ahead in days and hours (agreed 16 Dec 2026)

test("0.8.7 editor: 'Rückschau' and 'Vorschau' as HA duration fields with days", () => {
  const de = L.TEXT.de;
  assert.deepEqual([de.history, de.forecast], ["Rückschau", "Vorschau"]);
  const schema = L.editorSchema(SOLCAST_AVAIL());
  for (const name of ["history", "forecast"]) assert.deepEqual(plain(section(schema, name).selector), { duration: { enable_day: true } });
});

test("0.8.7 defaults: 0 days 12 hours back, 2 days 0 hours ahead", () => {
  assert.equal(L.hoursBack({}), 12);
  assert.equal(L.hoursAhead({}), 48);
  assert.deepEqual(plain(L.DEFAULT_HISTORY), { days: 0, hours: 12, minutes: 0 });
  assert.deepEqual(plain(L.DEFAULT_FORECAST), { days: 2, hours: 0, minutes: 0 });
  const restored = plain(L.restoredConfig({ history_days: 3, days: 5 }, 5));
  assert.deepEqual([restored.history, restored.forecast], [plain(L.DEFAULT_HISTORY), plain(L.DEFAULT_FORECAST)]);
  assert.equal("history_days" in restored || "days" in restored, false);
});

test("0.8.7 durations: days, hours and minutes count; at most 30 days; both 0 is an error", () => {
  assert.equal(L.hoursBack({ history: { days: 1, hours: 6 } }), 30);
  assert.equal(L.hoursAhead({ forecast: { days: 0, hours: 5, minutes: 30 } }), 5.5);
  assert.equal(L.hoursAhead({ forecast: { days: 40 } }), 30 * 24);
  // the duration wins over the older fields
  assert.equal(L.hoursAhead({ forecast: { hours: 6 }, days: 3 }), 6);
  assert.equal(L.validateConfig({ history: { hours: 0 }, forecast: { days: 0 } }), "daysError");
  assert.equal(L.visiblePoints(SOLCAST, { forecast: { hours: 6 } }, NOW).at(-1).ts, NOW + 6 * H);
  const back = L.historyPoints(L.historySamples(SOC_HISTORY), [], { history: { hours: 12 } }, NOW);
  assert.equal(back[0].ts, NOW - 12 * H);
});

test("0.8.7 older cards: the editor shows their days as durations and saves durations only", () => {
  const data = plain(L.editorData({ history_days: 1, days: 3 }));
  assert.deepEqual([data.history, data.forecast], [{ days: 1, hours: 0, minutes: 0 }, { days: 3, hours: 0, minutes: 0 }]);
  assert.deepEqual(plain(L.editorData({ hours: 30 })).forecast, { days: 1, hours: 6, minutes: 0 });
  const saved = plain(L.withDurations({ ...data, hours: 30 }));
  assert.equal("history_days" in saved || "days" in saved || "hours" in saved, false);
  assert.deepEqual(plain(L.toDuration(12)), { days: 0, hours: 12, minutes: 0 });
});

// Version 0.8.8: full look back after a reload (agreed 16 Dec 2026)

// Like uPlot: setData(data, true) only queues the new time range, a redraw()
// before that commits keeps the old one; setScale applies at once.
function fakeChart(min, max) {
  return {
    scales: { x: { min, max } },
    calls: [],
    setData(data, reset) {
      this.calls.push("setData");
      this.data = data;
      this.pending = reset ? { min: data[0][0], max: data[0].at(-1) } : undefined;
    },
    redraw() {
      this.calls.push("redraw");
      this.pending = undefined;
    },
    setScale(key, range) {
      this.calls.push("setScale");
      this.scales[key] = { ...range };
    },
    commit() {
      if (this.pending) this.scales.x = this.pending;
      this.pending = undefined;
    },
  };
}
const HOUR_S = 3600;
const range5 = (from, to) => [Array.from({ length: (to - from) / 300 + 1 }, (_, i) => from + i * 300)];

test("0.8.8 history arriving after the first draw shows the whole look back", () => {
  const u = fakeChart(-1 * HOUR_S, 48 * HOUR_S); // first draw: only the live sample, 1 h back
  L.refreshChart(u, range5(-12 * HOUR_S, 48 * HOUR_S), false);
  u.commit();
  assert.deepEqual(plain(u.scales.x), { min: -12 * HOUR_S, max: 48 * HOUR_S });
  assert.ok(!u.calls.includes("redraw"));
});

test("0.8.8 without zoom the time range follows the data on every update", () => {
  const u = fakeChart(-12 * HOUR_S, 48 * HOUR_S);
  L.refreshChart(u, range5(-12 * HOUR_S + 300, 48 * HOUR_S + 300), false);
  u.commit();
  assert.deepEqual(plain(u.scales.x), { min: -12 * HOUR_S + 300, max: 48 * HOUR_S + 300 });
});

test("0.8.8 a zoom stays while new data arrives", () => {
  const u = fakeChart(0, 6 * HOUR_S);
  L.refreshChart(u, range5(-12 * HOUR_S, 48 * HOUR_S), true);
  u.commit();
  assert.deepEqual(plain(u.scales.x), { min: 0, max: 6 * HOUR_S });
});

// Version 0.8.9: the chart moves on while the page stays open (agreed 20 Dec 2026)

test("0.8.9 the 'now' line and the reserve use the newest data, not those of the first draw", () => {
  const first = { series: [], data: [[0]], now: 0 };
  const later = { series: [], data: [[600]], now: 600 };
  const drawn = [];
  const card = {
    _hass: { language: "de" },
    shadowRoot: { querySelector: () => ({ clientWidth: 500 }) },
    _drawReserve: (u, spec) => drawn.push(["reserve", spec.now]),
    _drawExtras: (u, spec) => drawn.push(["now", spec.now]),
    _tooltip: () => {},
    _chartHeight: () => 300,
  };
  const options = Card.prototype._options.call(card, first, L.TEXT.de, {});
  card._spec = later; // what each update stores before setData
  options.hooks.drawClear[0]({});
  options.hooks.draw[0]({});
  assert.deepEqual(drawn, [
    ["reserve", 600],
    ["now", 600],
  ]);
});

// Version 0.9.1: card picker entry (agreed 22 Dec 2026)

test("0.9.1 the card is called 'SimplePV', the description follows the language", () => {
  assert.deepEqual(plain(L.cardInfo("de")), { name: "SimplePV", description: "Ladezustand- und PV-Prognose" });
  assert.deepEqual(plain(L.cardInfo("de-CH")), { name: "SimplePV", description: "Ladezustand- und PV-Prognose" });
  assert.deepEqual(plain(L.cardInfo("en")), { name: "SimplePV", description: "State of charge and PV forecast" });
  assert.equal(L.cardInfo(undefined).name, "SimplePV");
});

test("0.9.1 the card picker gets the entry when the card loads", () => {
  const registry = new Map();
  const context = {
    HTMLElement: class {},
    customElements: { get: (n) => registry.get(n), define: (n, c) => registry.set(n, c) },
    window: {},
    document: { documentElement: { lang: "de" } },
    Intl, Date, Number, Math, String, JSON,
  };
  vm.runInNewContext(readFileSync(SOURCE, "utf8"), context);
  const entry = context.window.customCards.find((c) => c.type === "simple-pv-forecast-card");
  assert.equal(entry.name, "SimplePV");
  assert.equal(entry.description, "Ladezustand- und PV-Prognose");
});
