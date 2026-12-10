"""Settings survive restarts and updates (agreed 7 Dec 2026)."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, State
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from custom_components.simple_pv.const import DOMAIN

CONFIG = {
    "battery_soc": "sensor.soc",
    "battery_capacity": 10.24,
    "battery_min_soc": 10.0,
    "battery_charge_power": "sensor.charge",
    "battery_discharge_power": "sensor.discharge",
    "grid_import_power": "sensor.grid_import",
    "grid_export_power": "sensor.grid_export",
    "consumption_power": "sensor.house",
    "forecast_p50": "sensor.solcast_today",
}


def _number(entity_id: str, value: float) -> tuple[State, dict[str, object]]:
    return (
        State(entity_id, str(value)),
        {
            "native_value": value,
            "native_min_value": 0,
            "native_max_value": 10000,
            "native_step": 0.01,
            "native_unit_of_measurement": None,
        },
    )


async def _start(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setting_survives_restart(hass: HomeAssistant) -> None:
    """Test 1b: a changed setting comes back after a restart or an update."""
    mock_restore_cache_with_extra_data(
        hass, [_number("number.simplepv_forecast_reserve_buffer", 2.5)]
    )
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG)
    await _start(hass, entry)
    state = hass.states.get("number.simplepv_forecast_reserve_buffer")
    assert state is not None
    assert float(state.state) == 2.5


async def test_wizard_values_come_from_the_entry(hass: HomeAssistant) -> None:
    """Capacity and minimum always show what the wizard or "Configure" saved."""
    mock_restore_cache_with_extra_data(
        hass,
        [
            _number("number.simplepv_battery_total_capacity", 9.21),
            _number("number.simplepv_battery_emergency_discharge_limit", 5.0),
        ],
    )
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG)
    await _start(hass, entry)
    capacity = hass.states.get("number.simplepv_battery_total_capacity")
    minimum = hass.states.get("number.simplepv_battery_emergency_discharge_limit")
    assert capacity is not None and float(capacity.state) == 10.24
    assert minimum is not None and float(minimum.state) == 10.0
