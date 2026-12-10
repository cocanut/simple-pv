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
const fields = (schema) => schema.map((f) => f.name);
const visible = (config, forecast = SOLCAST) => L.visiblePoints(forecast, config, NOW);

// ---------------------------------------------------------- days (8 Dec)

test("Days: three days show exactly now to now + 72 h", () => {
  const shown = visible({ days: 3 });
  assert.equal(shown[0].ts, NOW);
  assert.equal(shown.at(-1).ts, NOW + 72 * 3600e3);
  assert.equal(shown.length, 3 * 48 + 1);
});

test("Days: default is two days, the old hours option still works", () => {
  assert.equal(L.hoursAhead({}), 48);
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

// ----------------------------------------------------- curves (10 Dec)

test("Test 1: Solcast offers switches for P10, P50, P90 and the area", () => {
  const schema = L.editorSchema(L.availability(visible({})));
  for (const name of ["show_p10", "show_p50", "show_p90", "show_band", "show_limit", "show_pv"]) {
    assert.ok(fields(schema).includes(name), name);
  }
  const days = schema.find((f) => f.name === "days");
  assert.equal(days.selector.number.min, 1);
  assert.equal(days.selector.number.max, 7);
});

test("Test 1: Forecast.Solar offers only P50 (no P10, P90 or area)", () => {
  const names = fields(L.editorSchema(L.availability(visible({}, FORECAST_SOLAR)))) ;
  assert.ok(names.includes("show_p50"));
  for (const name of ["show_p10", "show_p90", "show_band"]) assert.ok(!names.includes(name), name);
});

test("Test 2: a curve switched off is not drawn", () => {
  const points = visible({});
  const avail = L.availability(points);
  const all = L.chartSeries(points, {}, avail);
  assert.deepEqual(
    plain(all.series).map((s) => [s.key, s.line]),
    [["p10", true], ["p50", true], ["p90", true], ["pv_p50", true]],
  );
  assert.equal(all.data.length, 5);

  const noP50 = L.chartSeries(points, { show_p50: false }, avail);
  assert.ok(!noP50.series.some((s) => s.key === "p50"));
});

test("Test 2: the area stays without lines, and goes with its switch", () => {
  const points = visible({});
  const avail = L.availability(points);
  const areaOnly = L.chartSeries(points, { show_p10: false, show_p90: false }, avail);
  assert.deepEqual(
    plain(areaOnly.series).filter((s) => s.key !== "p50" && s.scale === "%").map((s) => s.line),
    [false, false],
  );
  assert.deepEqual(plain(areaOnly.band), [3, 1]); // P90 to P10 (1-based uPlot series)

  const noArea = L.chartSeries(points, { show_band: false, show_p10: false, show_p90: false }, avail);
  assert.equal(noArea.band, null);
  assert.deepEqual(plain(noArea.series).map((s) => s.key), ["p50", "pv_p50"]);
});

test("Test 3: the discharge limit can be switched off", () => {
  const points = visible({});
  const avail = L.availability(points);
  assert.equal(L.chartSeries(points, {}, avail).limit, true);
  assert.equal(L.chartSeries(points, { show_limit: false }, avail).limit, false);
});

test("Test 4: y-axis 10 to 90 %", () => {
  const points = visible({});
  const spec = L.chartSeries(points, { y_min: 10, y_max: 90 }, L.availability(points));
  assert.deepEqual(plain(spec.yRange), [10, 90]);
  assert.deepEqual(plain(L.chartSeries(points, {}, L.availability(points)).yRange), [0, 100]);
  // both ends are labelled
  assert.deepEqual(plain(L.percentSplits(10, 90)), [10, 30, 50, 70, 90]);
  assert.deepEqual(plain(L.percentSplits(0, 100)), [0, 20, 40, 60, 80, 100]);
  assert.deepEqual(plain(L.percentSplits(15, 40)), [15, 20, 25, 30, 35, 40]);
});

test("Test 5: minimum not below maximum is refused, the card uses 0 to 100 %", () => {
  assert.equal(L.validateConfig({ y_min: 50, y_max: 50 }), "yError");
  assert.equal(L.validateConfig({ y_min: 60, y_max: 40 }), "yError");
  assert.equal(L.validateConfig({ y_min: 10, y_max: 90 }), null);
  const cfg = L.normalizeConfig({ y_min: 60, y_max: 40 });
  assert.deepEqual([cfg.y_min, cfg.y_max], [0, 100]);
  const schema = L.editorSchema(L.availability(visible({})));
  const min = schema.find((f) => f.name === "y_min").selector.number;
  const max = schema.find((f) => f.name === "y_max").selector.number;
  assert.deepEqual([min.min, min.max, max.min, max.max], [0, 99, 1, 100]);
});

test("PV forecast in kW on the right axis, can be switched off", () => {
  const points = visible({});
  const avail = L.availability(points);
  const pv = L.chartSeries(points, {}, avail).series.find((s) => s.key === "pv_p50");
  assert.equal(pv.scale, "kW");
  assert.ok(!L.chartSeries(points, { show_pv: false }, avail).series.some((s) => s.key === "pv_p50"));
});

test("Colours with transparency", () => {
  assert.equal(L.alpha("#039be5", 0.2), "#039be533");
  assert.equal(L.alpha("rgb(3, 155, 229)", 0.2), "rgba(3, 155, 229,0.2)");
});
