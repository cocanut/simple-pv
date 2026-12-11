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

test("Days: default is three days (since 0.6.2), the old hours option still works", () => {
  assert.equal(L.hoursAhead({}), 72);
  assert.equal(L.hoursAhead({ hours: 30 }), 30);
  assert.equal(L.hoursAhead({ hours: 30, days: 4 }), 96);
  assert.equal(L.hoursAhead({ days: 20 }), 7 * 24);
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
const ALL = {
  show_p90: true, show_pv_p10: true, show_pv_p90: true, soc_basis: "real", battery_color: null, pv_color: null,
};
const spec = (config, avail = SOLCAST_AVAIL(), colors = { battery: "#039be5", pv: "#ffa600" }, limits = LIMITS) =>
  plain(L.chartSeries(visible({}), { ...ALL, ...config }, avail, colors, limits));
const keys = (s) => s.series.map((x) => x.key);

test("Test 1: editor order title, days, battery, photovoltaics; no entity picker", () => {
  const schema = L.editorSchema(SOLCAST_AVAIL());
  assert.deepEqual(fields(schema), ["title", "days", "battery_section", "pv_section"]);
  assert.deepEqual(fields(section(schema, "battery_section").schema), [
    "show_battery", "battery_color", "soc_basis", "show_p10", "show_p50", "show_p90", "show_reserve", "reserve_color",
    "y_min", "y_max",
  ]);
  assert.deepEqual(fields(section(schema, "pv_section").schema), [
    "show_pv", "pv_color", "show_pv_p10", "show_pv_p50", "show_pv_p90", "pv_y_min", "pv_y_max",
  ]);
  assert.ok(section(schema, "battery_section").flatten);
  const days = section(schema, "days");
  assert.deepEqual([days.selector.number.min, days.selector.number.max], [1, 7]);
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
  assert.equal(s.series.find((x) => x.area).color, "rgb(10, 20, 30)");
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
  assert.deepEqual(spec({ y_min: 60, y_max: 40 }).yRange, [null, null]);
  const battery = section(L.editorSchema(SOLCAST_AVAIL()), "battery_section").schema;
  const min = battery.find((f) => f.name === "y_min").selector.number;
  const max = battery.find((f) => f.name === "y_max").selector.number;
  assert.deepEqual([min.min, min.max, max.min, max.max], [0, 99, 1, 100]);
  assert.deepEqual(plain(L.percentSplits(10, 90)), [10, 30, 50, 70, 90]);
  assert.deepEqual(plain(L.percentSplits(0, 100)), [0, 20, 40, 60, 80, 100]);
});

test("Test 8: the card asks for no fixed height, so nothing overlaps it", () => {
  const options = new Card().getGridOptions();
  assert.equal(options.rows, undefined);
  assert.equal(options.min_rows, undefined);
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
  assert.equal(spec({ show_limit: false }).reserve, null);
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
  const s = plain(L.chartSeries(visible({}), {}, SOLCAST_AVAIL(), { battery: "#039be5", pv: "#ffa600" }, LIMITS));
  // battery green, P10 and P50 on the usable state of charge; PV orange, P50
  assert.deepEqual(keys(s), ["p10", "p50", "pv_p50"]);
  assert.equal(s.usable, true);
  for (const x of s.series) assert.equal(x.color, x.section === "pv" ? "#ff9800" : "#4caf50");
  // reserve area (teal since 0.7.1), only when discharge limit < emergency discharge limit
  assert.deepEqual(s.reserve, { range: [0, 10], color: "#009688" });
  const equal = plain(L.chartSeries(visible({}), {}, SOLCAST_AVAIL(), {}, { empty: 19, reserve: 19 }));
  assert.equal(equal.reserve, null);
  assert.equal(L.hoursAhead({}), 72);
  const d = L.DEFAULTS;
  assert.deepEqual(
    [d.battery_color, d.soc_basis, d.show_p10, d.show_p50, d.show_p90, d.reserve_color],
    ["green", "usable", true, true, false, "teal"],
  );
  assert.deepEqual([d.pv_color, d.show_pv_p10, d.show_pv_p50, d.show_pv_p90], ["orange", false, true, false]);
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

test("0.7.1 lines: P10 solid, P50 dashed, P90 dotted, for battery and PV", () => {
  const s = spec({});
  for (const x of s.series) {
    assert.equal(x.width, 1.5);
    assert.equal(JSON.stringify(x.dash), JSON.stringify(L.DASH[x.quantile]));
  }
  assert.equal(L.DASH.p10, undefined);
  assert.ok(L.DASH.p50[0] > L.DASH.p90[0]); // dashes longer than dots
});

test("0.7.1 areas: battery under the most conservative curve that is on, PV none", () => {
  const area = (config) => spec({ show_pv: true, ...config }).series.filter((x) => x.area).map((x) => x.key);
  assert.deepEqual(area({}), ["p10"]);
  assert.deepEqual(area({ show_p10: false }), ["p50"]);
  assert.deepEqual(area({ show_p10: false, show_p50: false }), ["p90"]);
  assert.deepEqual(area({ show_p50: false, show_p90: false }), ["p10"]);
  assert.deepEqual(area({ show_battery: false }), []);
  assert.equal(spec({}).bands, undefined);
});

test("0.7.1 reserve colour: named 'Farbe Notstrom-Reserve', teal (Türkisblau) by default", () => {
  assert.equal(L.TEXT.de.reserve_color, "Farbe Notstrom-Reserve");
  assert.equal(L.DEFAULTS.reserve_color, "teal");
  assert.equal(L.THEME_COLORS.teal, "#009688");
});

test("0.7.1 axes: empty limits scale automatically, battery and PV", () => {
  assert.deepEqual(spec({}).yRange, [null, null]);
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
    days: 3,
    y_min: 0,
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
