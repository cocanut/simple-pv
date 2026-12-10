"""The card and its chart library are served by Home Assistant (10 Dec 2026)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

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


async def test_card_and_chart_library_are_served(
    hass: HomeAssistant, hass_client: Any
) -> None:
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_client()
    for path, marker in (
        ("/simple_pv/simple-pv-card.js", "simple-pv-forecast-card"),
        ("/simple_pv/vendor/uPlot.iife.min.js", "uPlot"),
        ("/simple_pv/vendor/uPlot.min.css", ".uplot"),
    ):
        response = await client.get(path)
        assert response.status == 200, path
        assert marker in await response.text()
