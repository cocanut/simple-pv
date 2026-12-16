"""Battery forecast entities with a Solcast-like forecast in a test HA."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.simple_pv.const import DOMAIN

CONFIG = {
    "battery_soc": "sensor.soc",
    "battery_capacity": 10.0,
    "battery_charge_power": "sensor.charge",
    "battery_discharge_power": "sensor.discharge",
    "grid_import_power": "sensor.grid_import",
    "grid_export_power": "sensor.grid_export",
    "consumption_power": "sensor.house",
    "forecast_p50": "sensor.solcast_today",
}


def detailed(day: datetime) -> list[dict[str, object]]:
    """3 kW (P10 2 kW, P90 4 kW) from 10:00 to 18:00."""
    return [
        {
            "period_start": (day + timedelta(minutes=30 * i)).isoformat(),
            "pv_estimate": 3.0,
            "pv_estimate10": 2.0,
            "pv_estimate90": 4.0,
        }
        for i in range(16)
    ]


@pytest.fixture
async def setup(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    start = dt_util.as_local(datetime(2026, 6, 1, 8, 0, tzinfo=dt_util.UTC))
    freezer.move_to(start)  # 10:00 local
    solcast = MockConfigEntry(domain="solcast_solar")
    solcast.add_to_hass(hass)
    registry = er.async_get(hass)
    for day in ("today", "tomorrow"):
        registry.async_get_or_create(
            "sensor",
            "solcast_solar",
            day,
            config_entry=solcast,
            suggested_object_id=f"solcast_{day}",
        )
    hass.states.async_set("sensor.soc", "50", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.charge", "2500", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.discharge", "0", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.grid_import", "0", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.grid_export", "0", {"unit_of_measurement": "W"})
    hass.states.async_set(
        "sensor.solcast_today", "24", {"detailedForecast": detailed(start)}
    )
    hass.states.async_set(
        "sensor.solcast_tomorrow",
        "24",
        {"detailedForecast": detailed(start + timedelta(days=1))},
    )
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("setup")
async def test_reserve_today_uses_p10_and_fallback_load(hass: HomeAssistant) -> None:
    # No statistics yet: load 500 W x 1.25. P10 2 kW -> 1.375 kW net,
    # x 0.95 x 0.5 h x 16 slots = 10.45 kWh, minus 5 kWh missing.
    state = hass.states.get("sensor.simplepv_forecast_reserve_today")
    assert state is not None
    assert float(state.state) == pytest.approx(5.45, abs=0.01)


@pytest.mark.usefixtures("setup")
async def test_full_at_from_charging_power(hass: HomeAssistant) -> None:
    state = hass.states.get("sensor.simplepv_battery_full_at")
    assert state is not None
    assert dt_util.parse_datetime(state.state) == datetime(
        2026, 6, 1, 10, 0, tzinfo=dt_util.UTC
    )  # 120 minutes after 08:00 UTC


@pytest.mark.usefixtures("setup")
async def test_curve_and_tomorrow(hass: HomeAssistant) -> None:
    forecast = hass.states.get("sensor.simplepv_forecast_state_of_charge_forecast")
    assert forecast is not None
    assert forecast.attributes["quantiles_available"] is True
    curve = forecast.attributes["forecast"]
    # now, then the end of every slot from 10:00 today to midnight after
    # tomorrow (28 + 48 slots)
    assert len(curve) == 77
    # Agreed 10 Dec 2026: with quantiles all three curves and the PV forecast
    keys = {"time", "p10", "p50", "p90", "pv_p10", "pv_p50", "pv_p90"}
    assert all(set(p) == keys for p in curve)
    assert all(p["p10"] <= p["p50"] <= p["p90"] for p in curve)
    # PV forecast in kW per 30-minute slot, 0 at night
    assert (curve[0]["pv_p10"], curve[0]["pv_p50"], curve[0]["pv_p90"]) == (2, 3, 4)
    assert curve[-1]["pv_p50"] == 0
    # The state is the current state of charge, the curve is the attribute
    assert float(forecast.state) == 50.0

    tomorrow = hass.states.get("binary_sensor.simplepv_forecast_battery_full_tomorrow")
    assert tomorrow is not None
    assert tomorrow.state == "on"
    reserve = hass.states.get("sensor.simplepv_forecast_reserve_tomorrow")
    assert reserve is not None
    assert float(reserve.state) > 0


@pytest.mark.usefixtures("setup")
async def test_settings_change_the_result(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        "select",
        "select_option",
        {
            "entity_id": "select.simplepv_forecast_quantile_for_the_control",
            "option": "p50",
        },
        blocking=True,
    )
    await hass.async_block_till_done()
    state = hass.states.get("sensor.simplepv_forecast_reserve_today")
    assert state is not None
    # P50 3 kW -> 2.375 kW net x 0.95 x 0.5 x 16 = 18.05, minus 5
    assert float(state.state) == pytest.approx(13.05, abs=0.01)


@pytest.mark.usefixtures("setup")
async def test_surely_full_switches_on_after_five_minutes(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    sensor = "binary_sensor.simplepv_forecast_battery_surely_full"
    state = hass.states.get(sensor)
    assert state is not None
    assert state.state == "off"
    for _ in range(6):
        freezer.tick(timedelta(minutes=1))
        entry = hass.config_entries.async_entries(DOMAIN)[0]
        await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(sensor)
    assert state is not None
    assert state.state == "on"


async def set_number(hass: HomeAssistant, entity_id: str, value: float) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
    )
    await hass.async_block_till_done()


def value(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


RESERVE = "sensor.simplepv_forecast_reserve_today"
STATUS = "sensor.simplepv_forecast_inputs"


@pytest.mark.usefixtures("setup")
async def test_fallback_load_is_a_setting(hass: HomeAssistant) -> None:
    # 1000 W x 1.25 -> P10 2 kW leaves 0.75 kW x 0.95 x 0.5 x 16 = 5.7, minus 5
    await set_number(
        hass, "number.simplepv_forecast_fallback_load_without_profile", 1000
    )
    assert float(value(hass, RESERVE)) == pytest.approx(0.7, abs=0.01)


@pytest.mark.usefixtures("setup")
async def test_curve_load_factors_are_settings(hass: HomeAssistant) -> None:
    sensor = "sensor.simplepv_forecast_state_of_charge_forecast"
    before = hass.states.get(sensor).attributes["forecast"][4]["p10"]  # type: ignore[union-attr]
    await set_number(hass, "number.simplepv_forecast_load_factor_curve_p10", 2.0)
    after = hass.states.get(sensor).attributes["forecast"][4]["p10"]  # type: ignore[union-attr]
    assert after < before


@pytest.mark.usefixtures("setup")
async def test_status_ok(hass: HomeAssistant) -> None:
    assert value(hass, STATUS) == "ok"


async def refresh(hass: HomeAssistant) -> None:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


@pytest.mark.usefixtures("setup")
@pytest.mark.parametrize(
    ("soc", "problem"),
    [
        ("unavailable", "unavailable"),
        ("unknown", "unavailable"),
        ("abc", "not_a_number"),
        ("150", "out_of_range"),
        ("nan", "not_a_number"),
    ],
)
async def test_bad_soc_makes_values_unknown(
    hass: HomeAssistant, soc: str, problem: str
) -> None:
    hass.states.async_set("sensor.soc", soc)
    await refresh(hass)
    assert value(hass, RESERVE) == "unknown"
    assert (
        value(hass, "binary_sensor.simplepv_forecast_battery_surely_full") == "unknown"
    )
    assert value(hass, STATUS) == "problem"
    status = hass.states.get(STATUS)
    assert status is not None
    assert status.attributes["problems"] == {"sensor.soc": problem}
    # and it recovers
    hass.states.async_set("sensor.soc", "50")
    await refresh(hass)
    assert value(hass, STATUS) == "ok"
    assert value(hass, RESERVE) != "unknown"


@pytest.mark.usefixtures("setup")
async def test_removed_power_sensor_only_affects_its_value(hass: HomeAssistant) -> None:
    hass.states.async_remove("sensor.charge")
    await refresh(hass)
    assert value(hass, "sensor.simplepv_battery_full_at") == "unknown"
    assert value(hass, RESERVE) != "unknown"
    status = hass.states.get(STATUS)
    assert status is not None
    assert status.attributes["problems"] == {"sensor.charge": "missing"}


@pytest.mark.usefixtures("setup")
async def test_negative_and_kw_power_values(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.charge", "-300", {"unit_of_measurement": "W"})
    await refresh(hass)
    assert value(hass, "sensor.simplepv_battery_full_at") == "unknown"
    hass.states.async_set("sensor.charge", "2.5", {"unit_of_measurement": "kW"})
    await refresh(hass)
    assert value(hass, "sensor.simplepv_battery_full_at") != "unknown"


@pytest.mark.usefixtures("setup")
async def test_forecast_outage_uses_last_forecast_for_one_hour(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    for day in ("today", "tomorrow"):
        hass.states.async_set(f"sensor.solcast_{day}", "unavailable")
    freezer.tick(timedelta(minutes=30))
    await refresh(hass)
    assert value(hass, RESERVE) != "unknown"
    status = hass.states.get(STATUS)
    assert status is not None
    assert status.attributes["problems"] == {"sensor.solcast_today": "stale_forecast"}

    freezer.tick(timedelta(minutes=31))
    await refresh(hass)
    assert value(hass, RESERVE) == "unknown"
    status = hass.states.get(STATUS)
    assert status is not None
    assert status.attributes["problems"] == {"sensor.solcast_today": "no_forecast"}


@pytest.mark.usefixtures("setup")
async def test_broken_forecast_entries_are_skipped(hass: HomeAssistant) -> None:
    hass.states.async_set(
        "sensor.solcast_today",
        "24",
        {"detailedForecast": ["garbage", {"period_start": "x"}, {"pv_estimate": "y"}]},
    )
    hass.states.async_set("sensor.solcast_tomorrow", "24", {"detailedForecast": None})
    await refresh(hass)
    assert value(hass, STATUS) == "problem"  # falls back to the last forecast


@pytest.mark.usefixtures("setup")
async def test_soc_forecast_state_is_current_soc_and_steady(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Agreed 7 Dec 2026: the state follows the SoC sensor and does not
    flutter within a 30-minute slot while the SoC stays the same."""
    entity_id = "sensor.simplepv_forecast_state_of_charge_forecast"
    values = []
    for _ in range(4):
        freezer.tick(timedelta(minutes=7))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        state = hass.states.get(entity_id)
        assert state is not None
        values.append(float(state.state))
    assert values == [50.0] * 4

    hass.states.async_set("sensor.soc", "21", {"unit_of_measurement": "%"})
    freezer.tick(timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert float(state.state) == 21.0


FORECAST = "sensor.simplepv_forecast_state_of_charge_forecast"


async def _use_forecast_sensor(hass: HomeAssistant, entity_id: str) -> None:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "forecast_p50": entity_id}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("setup")
async def test_any_solcast_sensor_finds_the_detailed_forecast(
    hass: HomeAssistant,
) -> None:
    """Test A (10 Dec 2026): "remaining today" has only sums, but the other
    sensors of the same Solcast entry carry the 30-minute curve with P10/P90."""
    solcast = hass.config_entries.async_entries("solcast_solar")[0]
    er.async_get(hass).async_get_or_create(
        "sensor",
        "solcast_solar",
        "remaining",
        config_entry=solcast,
        suggested_object_id="solcast_remaining_today",
    )
    hass.states.async_set(
        "sensor.solcast_remaining_today",
        "12",
        {"estimate": 12, "estimate10": 8, "estimate90": 15},
    )
    await _use_forecast_sensor(hass, "sensor.solcast_remaining_today")
    state = hass.states.get(FORECAST)
    assert state is not None
    assert state.attributes["quantiles_available"] is True
    assert state.attributes["forecast"][0]["pv_p10"] == 2


@pytest.mark.usefixtures("setup")
async def test_status_names_a_forecast_without_quantiles(hass: HomeAssistant) -> None:
    """Test B (10 Dec 2026): without P10/P90 the inputs sensor says so, as a
    hint (a median-only source such as Forecast.Solar is not an error)."""
    status = hass.states.get(STATUS)
    assert status is not None
    assert status.attributes["hints"] == {}

    for day, offset in (("today", 0), ("tomorrow", 1)):
        start = dt_util.now() + timedelta(days=offset)
        hass.states.async_set(
            f"sensor.solcast_{day}",
            "24",
            {
                "detailedForecast": [
                    {**e, "pv_estimate10": None, "pv_estimate90": None}
                    for e in detailed(start)
                ]
            },
        )
    await refresh(hass)
    status = hass.states.get(STATUS)
    assert status is not None
    assert status.state == "ok"
    assert status.attributes["hints"] == {"sensor.solcast_today": "no_quantiles"}


@pytest.mark.usefixtures("setup")
async def test_same_solcast_sensor_for_p10_p50_p90_keeps_the_quantiles(
    hass: HomeAssistant,
) -> None:
    """Bugfix 0.5.1 (10 Dec 2026): with the same Solcast sensor chosen for P10,
    P50 and P90, the PV curves P10/P50/P90 must stay different. A P10 source
    gives its own P10 values (pv_estimate10), a P90 source its P90 values."""
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            "forecast_p10": "sensor.solcast_today",
            "forecast_p90": "sensor.solcast_today",
        },
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(FORECAST)
    assert state is not None
    first = state.attributes["forecast"][0]
    assert (first["pv_p10"], first["pv_p50"], first["pv_p90"]) == (2, 3, 4)


async def test_curve_point_holds_the_state_of_charge_at_its_time(
    hass: HomeAssistant, setup: None, freezer: FrozenDateTimeFactory
) -> None:
    """Bug 16 Dec 2026: at 11:55 the 12:00 point showed +10 %.

    The end of a slot was shown at its start. Now the first point is the
    current state of charge at now, each further point the state of charge
    at the end of its slot; PV stays the mean of the slot from the point on.
    """
    freezer.tick(timedelta(minutes=55))  # 10:55 local
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    forecast = hass.states.get("sensor.simplepv_forecast_state_of_charge_forecast")
    assert forecast is not None
    curve = forecast.attributes["forecast"]
    now = dt_util.utcnow()
    first, second, third = curve[0], curve[1], curve[2]
    assert dt_util.parse_datetime(first["time"]) == now
    assert first["p10"] == first["p50"] == first["p90"] == 50.0
    # 11:00, five minutes later: P50 3 kW - 0.5 kW load = 2.5 kW
    # x 5/60 h x 0.95 = 0.198 kWh = +2.0 % of 10 kWh
    assert (
        dt_util.as_local(dt_util.parse_datetime(second["time"])).strftime("%H:%M")
        == "11:00"
    )
    assert second["p50"] == pytest.approx(52.0, abs=0.1)
    # 11:30, a whole slot later: + 2.5 x 0.5 x 0.95 = 1.1875 kWh = +11.9 %
    assert third["p50"] == pytest.approx(63.9, abs=0.15)
    # PV of the slot from the point on
    assert (first["pv_p50"], second["pv_p50"]) == (3, 3)
