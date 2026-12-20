"""Look back of the card: measured PV power (agreed 11 Dec 2026, 0.8.0).

- New optional field "PV power (measured)" in the wizard and in
  "Configure", step PV forecast. Without it the card shows only the
  battery's history.
- The forecast sensor names the measured entities, so the card can read
  their history.
"""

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
FORECAST = "sensor.simplepv_forecast_state_of_charge_forecast"


async def _start(hass: HomeAssistant, **config: object) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={**CONFIG, **config})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _attributes(hass: HomeAssistant) -> dict[str, object]:
    state = hass.states.get(FORECAST)
    assert state is not None
    return dict(state.attributes)


def test_pv_power_is_optional_in_the_wizard() -> None:
    assert "pv_power" not in FORECAST_SCHEMA({"forecast_p50": "sensor.x"})
    data = FORECAST_SCHEMA({"forecast_p50": "sensor.x", "pv_power": "sensor.pv"})
    assert data["pv_power"] == "sensor.pv"


async def test_existing_setup_without_pv_power(hass: HomeAssistant) -> None:
    """Setups before 0.8.0: battery history only, nothing breaks."""
    await _start(hass)
    attrs = _attributes(hass)
    assert attrs["soc_entity"] == "sensor.soc"
    assert attrs["pv_power_entity"] is None


async def test_the_card_learns_the_measured_entities(hass: HomeAssistant) -> None:
    await _start(hass, pv_power="sensor.pv")
    assert _attributes(hass)["pv_power_entity"] == "sensor.pv"


@pytest.mark.parametrize(
    ("chosen", "stored"), [("sensor.pv", "sensor.pv"), (None, None)]
)
async def test_configure_sets_and_clears_pv_power(
    hass: HomeAssistant, chosen: str | None, stored: str | None
) -> None:
    entry = await _start(hass, pv_power="sensor.old")
    hass.states.async_set(
        "sensor.solcast_today",
        "1",
        {
            "detailedForecast": [
                {"period_start": "2026-12-11T12:00:00+01:00", "pv_estimate": 1}
            ]
        },
    )
    result = await hass.config_entries.options.async_init(entry.entry_id)
    battery = {k: v for k, v in CONFIG.items() if not k.startswith("forecast")}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], battery
    )
    answer = {"forecast_p50": "sensor.solcast_today", "pv_max_power": 10}
    if chosen:
        answer["pv_power"] = chosen
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], answer
    )
    assert result["step_id"] == "learning"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.config["pv_power"] == stored
    assert _attributes(hass)["pv_power_entity"] == stored
