"""Discharge limit, emergency discharge limit and usable state of charge
(agreed 10 Dec 2026, version 0.6.0).

- "Notstrom-Entladegrenze" (key battery_min_soc): the inverter stops
  discharging there in daily use; the forecast never goes below it.
- "Entladegrenze" (key battery_empty_soc): physical limit the BMS always
  keeps (Growatt ARK: 10 %). Never above the emergency discharge limit.
- "Nutzbarer Ladezustand": state of charge without the part below the
  discharge limit, like the user's sensor.batterie_ladezustand.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.simple_pv.const import DOMAIN
from custom_components.simple_pv.core.forecast import usable_soc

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

EMERGENCY = "number.simplepv_battery_emergency_discharge_limit"
LIMIT = "number.simplepv_battery_discharge_limit"
USABLE = "sensor.simplepv_battery_usable_state_of_charge"
FORECAST = "sensor.simplepv_forecast_state_of_charge_forecast"


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    """SimplePV set up before 0.6.0: no discharge limit stored yet."""
    hass.states.async_set("sensor.soc", "55", {"unit_of_measurement": "%"})
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _value(hass: HomeAssistant, entity_id: str) -> float:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return float(state.state)


async def _set(hass: HomeAssistant, entity_id: str, value: float) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
    )
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("soc", "empty", "usable"),
    [(55, 10, 50.0), (100, 10, 100.0), (10, 10, 0.0), (5, 10, 0.0), (42, 0, 42.0)],
)
def test_usable_soc_leaves_out_the_part_below_the_discharge_limit(
    soc: float, empty: float, usable: float
) -> None:
    """Same formula as sensor.batterie_ladezustand: (SoC - 10) * 10/9."""
    assert usable_soc(soc, empty) == pytest.approx(usable)


async def test_both_limits_on_the_battery_device(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The old field keeps its value under its new name; the new field starts
    at 0 % for an existing setup."""
    assert _value(hass, EMERGENCY) == 19.0
    assert _value(hass, LIMIT) == 0.0


async def test_discharge_limit_never_above_the_emergency_limit(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Equal is allowed (no area then), above is refused, both ways round."""
    await _set(hass, LIMIT, 10)
    assert _value(hass, LIMIT) == 10.0
    await _set(hass, LIMIT, 19)
    with pytest.raises(ServiceValidationError):
        await _set(hass, LIMIT, 20)
    with pytest.raises(ServiceValidationError):
        await _set(hass, EMERGENCY, 15)
    assert (_value(hass, LIMIT), _value(hass, EMERGENCY)) == (19.0, 19.0)
    assert entry.runtime_data.config["battery_empty_soc"] == 19.0


async def test_wizard_refuses_a_discharge_limit_above_the_emergency_limit(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Also in "Configure"."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            **{k: v for k, v in CONFIG.items() if not k.startswith("forecast")},
            "battery_min_soc": 19.0,
            "battery_empty_soc": 25.0,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"battery_empty_soc": "empty_above_reserve"}


async def test_usable_state_of_charge_sensor(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """55 % real with a 10 % discharge limit is 50 % usable."""
    assert _value(hass, USABLE) == 55.0
    await _set(hass, LIMIT, 10)
    assert _value(hass, USABLE) == 50.0
    state = hass.states.get(USABLE)
    assert state is not None
    assert state.attributes["unit_of_measurement"] == "%"
    assert state.attributes["device_class"] == "battery"


async def test_forecast_names_both_limits_for_the_card(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The card draws the area between them and converts to usable SoC."""
    await _set(hass, LIMIT, 10)
    state = hass.states.get(FORECAST)
    assert state is not None
    assert state.attributes["empty_soc"] == 10.0
    assert state.attributes["reserve_soc"] == 19.0
