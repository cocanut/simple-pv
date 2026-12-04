"""Tests for the setup wizard (config flow)."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.simple_pv.const import DOMAIN, NAME

BATTERY_GRID = {
    "battery_soc": "sensor.battery_soc",
    "battery_capacity": 9.6,
    "battery_charge_power": "sensor.battery_charge",
    "battery_discharge_power": "sensor.battery_discharge",
    "grid_import_power": "sensor.grid_import",
    "grid_export_power": "sensor.grid_export",
    "consumption_power": "sensor.house_power",
}


async def test_full_flow_with_median_forecast_only(hass: HomeAssistant) -> None:
    """Two steps create one entry; P10 and P90 may be left out."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], BATTERY_GRID
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "forecast"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"forecast_p50": "sensor.forecast_today"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NAME
    assert result["data"] == {**BATTERY_GRID, "forecast_p50": "sensor.forecast_today"}


async def test_flow_with_all_quantiles(hass: HomeAssistant) -> None:
    """P10 and P90 are stored when given."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], BATTERY_GRID
    )
    forecast = {
        "forecast_p50": "sensor.p50",
        "forecast_p10": "sensor.p10",
        "forecast_p90": "sensor.p90",
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], forecast)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {**BATTERY_GRID, **forecast}


async def test_only_one_instance(hass: HomeAssistant) -> None:
    """A second setup is refused."""
    MockConfigEntry(domain=DOMAIN, data={}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_setup_and_unload(hass: HomeAssistant) -> None:
    """The entry loads and unloads cleanly."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={**BATTERY_GRID, "forecast_p50": "sensor.forecast"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.NOT_LOADED
