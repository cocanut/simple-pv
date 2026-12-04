"""Battery forecast entities with a Solcast-like forecast in a test HA."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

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
    state = hass.states.get("sensor.openems_forecast_reserve_today")
    assert state is not None
    assert float(state.state) == pytest.approx(5.45, abs=0.01)


@pytest.mark.usefixtures("setup")
async def test_full_at_from_charging_power(hass: HomeAssistant) -> None:
    state = hass.states.get("sensor.openems_battery_full_at")
    assert state is not None
    assert dt_util.parse_datetime(state.state) == datetime(
        2026, 6, 1, 10, 0, tzinfo=dt_util.UTC
    )  # 120 minutes after 08:00 UTC


@pytest.mark.usefixtures("setup")
async def test_curve_and_tomorrow(hass: HomeAssistant) -> None:
    forecast = hass.states.get("sensor.openems_forecast_state_of_charge")
    assert forecast is not None
    assert forecast.attributes["quantiles_available"] is True
    curve = forecast.attributes["forecast"]
    # gapless from 10:00 today to midnight after tomorrow: 28 + 48 slots
    assert len(curve) == 76
    assert all(p["p10"] <= p["p50"] <= p["p90"] for p in curve)
    assert float(forecast.state) == 100.0

    tomorrow = hass.states.get("binary_sensor.openems_forecast_battery_full_tomorrow")
    assert tomorrow is not None
    assert tomorrow.state == "on"
    reserve = hass.states.get("sensor.openems_forecast_reserve_tomorrow")
    assert reserve is not None
    assert float(reserve.state) > 0


@pytest.mark.usefixtures("setup")
async def test_settings_change_the_result(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        "select",
        "select_option",
        {
            "entity_id": "select.openems_forecast_quantile_for_the_control",
            "option": "p50",
        },
        blocking=True,
    )
    await hass.async_block_till_done()
    state = hass.states.get("sensor.openems_forecast_reserve_today")
    assert state is not None
    # P50 3 kW -> 2.375 kW net x 0.95 x 0.5 x 16 = 18.05, minus 5
    assert float(state.state) == pytest.approx(13.05, abs=0.01)


@pytest.mark.usefixtures("setup")
async def test_surely_full_switches_on_after_five_minutes(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    sensor = "binary_sensor.openems_forecast_battery_surely_full"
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
