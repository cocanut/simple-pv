// Tests for the battery forecast card (agreed 8 Dec 2026). Run: node --test tests/js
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
  };
  vm.runInNewContext(readFileSync(SOURCE, "utf8"), context);
  return registry.get("simple-pv-forecast-card");
}

const NOW = Date.parse("2026-12-08T22:00:00+01:00");
// 7 days of 30-minute points from now
const WEEK = Array.from({ length: 7 * 48 }, (_, i) => ({
  time: new Date(NOW + i * 1800e3).toISOString(),
  p50: 50,
}));

function card(config) {
  const Card = loadCard();
  const c = new Card();
  c.setConfig(config);
  return c;
}

test("Test 1: three days show exactly now to now + 72 h", () => {
  const shown = card({ days: 3 })._visiblePoints(WEEK, NOW);
  assert.equal(shown[0].ts, NOW);
  assert.equal(shown.at(-1).ts, NOW + 72 * 3600e3);
  assert.equal(shown.length, 3 * 48 + 1);
});

test("Test 1: default is two days, the old hours option still works", () => {
  assert.equal(card({})._hoursAhead(), 48);
  assert.equal(card({ hours: 30 })._hoursAhead(), 30);
  assert.equal(card({ hours: 30, days: 4 })._hoursAhead(), 96);
  assert.equal(card({ days: 20 })._hoursAhead(), 7 * 24);
});

test("Test 2: a shorter forecast ends at its last point without errors", () => {
  const twoDays = WEEK.slice(0, 2 * 48);
  const shown = card({ days: 7 })._visiblePoints(twoDays, NOW);
  assert.equal(shown.length, twoDays.length);
  assert.equal(shown.at(-1).time, twoDays.at(-1).time);
  assert.equal(card({ days: 7 })._visiblePoints(undefined, NOW).length, 0);
});

test("Test 3: the visual editor offers the days field (1 to 7)", () => {
  const Card = loadCard();
  const form = Card.getConfigForm();
  const days = form.schema.find((f) => f.name === "days");
  assert.ok(days);
  assert.equal(days.selector.number.min, 1);
  assert.equal(days.selector.number.max, 7);
  assert.equal(form.computeLabel(days, { language: "de" }), "Tage");
  assert.equal(form.computeLabel(days, { language: "en" }), "Days");
  // A value set in the editor arrives through setConfig
  assert.equal(card({ days: 5 })._hoursAhead(), 120);
});
