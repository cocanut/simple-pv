"""Device names without the integration's name (agreed 20 Dec 2026, 0.8.9).

Under Settings > Devices & services > SimplePV the devices are just
"Batterie", "Prognose" and "Überschuss". Entity IDs stay as before, also for
new installs, so automations and dashboards keep working.
"""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.simple_pv.const import DOMAIN

from .test_discharge_limits import CONFIG

TRANSLATIONS = Path(__file__).parents[1] / "custom_components/simple_pv/translations"


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    hass.states.async_set("sensor.soc", "55", {"unit_of_measurement": "%"})
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_devices_are_named_without_simplepv(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert sorted(d.name for d in devices) == [
        "Battery",
        "Forecast",
        "Learning",
        "Surplus",
    ]


def test_german_device_names() -> None:
    de = json.loads((TRANSLATIONS / "de.json").read_text(encoding="utf-8"))
    names = {k: v["name"] for k, v in de["device"].items()}
    assert names == {
        "battery": "Batterie",
        "forecast": "Prognose",
        "surplus": "Überschuss",
        "learning": "Lernen",
    }


async def test_entity_ids_stay_as_before(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    ids = {
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    assert all(i.split(".")[1].startswith("simplepv_") for i in ids), ids
    for entity_id in (
        "sensor.simplepv_battery_usable_state_of_charge",
        "number.simplepv_battery_total_capacity",
        "sensor.simplepv_forecast_state_of_charge_forecast",
        "select.simplepv_forecast_quantile_for_the_control",
        "binary_sensor.simplepv_forecast_battery_surely_full",
        "sensor.simplepv_surplus_control_free_power",
    ):
        assert entity_id in ids, entity_id
