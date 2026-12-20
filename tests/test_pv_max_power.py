"""Max. PV power: top of the card's kW axis (agreed 10 Dec 2026, 0.6.1)."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.simple_pv.config_flow import FORECAST_SCHEMA
from custom_components.simple_pv.const import DOMAIN

CONFIG = {
    "battery_soc": "sensor.soc",
    "battery_capacity": 10.24,
    "battery_min_soc": 19.0,
    "battery_charge_power": "sensor.charge",
    "battery_discharge_power": "sensor.discharge",
    "grid_import_power": "sensor.grid_import",
    "grid_export_power": "sensor.grid_export",
    "consumption_power": "sensor.house",
    "forecast_p50": "sensor.solcast_today",
}
NUMBER = "number.simplepv_forecast_max_pv_power"
FORECAST = "sensor.simplepv_forecast_state_of_charge_forecast"


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    """SimplePV set up before 0.6.1: no max. PV power stored yet."""
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def test_wizard_asks_for_max_pv_power_with_10_kw() -> None:
    assert FORECAST_SCHEMA({"forecast_p50": "sensor.x"})["pv_max_power"] == 10


async def test_existing_setup_gets_10_kw_and_the_card_sees_it(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    state = hass.states.get(NUMBER)
    assert state is not None
    assert float(state.state) == 10.0
    assert state.attributes["unit_of_measurement"] == "kW"
    forecast = hass.states.get(FORECAST)
    assert forecast is not None
    assert forecast.attributes["pv_max_power"] == 10.0


async def test_device_page_value_is_stored_and_shown_to_the_card(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": NUMBER, "value": 8.5}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.config["pv_max_power"] == 8.5
    assert float(hass.states.get(NUMBER).state) == 8.5  # type: ignore[union-attr]


async def test_configure_changes_max_pv_power(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    battery = {k: v for k, v in CONFIG.items() if not k.startswith("forecast")}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], battery
    )
    assert result["step_id"] == "forecast"
    pv_max = next(m for m in result["data_schema"].schema if m == "pv_max_power")
    assert pv_max.description["suggested_value"] == 10.0
    # the forecast sensor is checked; it has no forecast in this test
    hass.states.async_set(
        "sensor.solcast_today",
        "1",
        {
            "detailedForecast": [
                {"period_start": "2026-12-10T12:00:00+01:00", "pv_estimate": 1}
            ]
        },
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"forecast_p50": "sensor.solcast_today", "pv_max_power": 6.4}
    )
    assert result["step_id"] == "learning"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.config["pv_max_power"] == 6.4
