"""Surplus loads in Home Assistant (agreed 11 Dec 2026, version 0.7.0).

- A load is added with "Add surplus load" (a config subentry). The setup
  stays slim: the defaults fit, rarely needed values are in "Advanced".
- Default mode is manual: SimplePV never switches, it only recommends. This
  way it can run next to the YAML package pv_ueberschuss_steuerung.
- In mode auto SimplePV switches the load by the rules of core/surplus.py.
- Without a power sensor SimplePV counts the rated power while the switch
  is on.
- The rated power is learned from the power sensor while the load runs.
- At sunset every load in mode auto is switched off.
- "Battery surely full" refers to the usable state of charge once a
  discharge limit is set (98 % usable instead of 98 % real).
- The central values are entities of the device "SimplePV Surplus control".
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)

from custom_components.simple_pv.const import DOMAIN, SUBENTRY_LOAD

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

HEATER = {
    "switch": "input_boolean.heater",
    "power_sensor": "sensor.heater_power",
    "priority": 1,
    "rated_power": 2000.0,
    "learn_rated_power": True,
    "mode": "auto",
    "min_run": 10.0,
    "min_pause": 5.0,
    "run_threshold": 100.0,
}

FREE = "sensor.simplepv_surplus_control_free_power"


def _load(title: str, **data: Any) -> ConfigSubentryData:
    return ConfigSubentryData(
        data={**HEATER, **data},
        subentry_type=SUBENTRY_LOAD,
        title=title,
        unique_id=None,
    )


def _measure(
    hass: HomeAssistant,
    *,
    export: float = 0,
    grid: float = 0,
    charge: float = 0,
    discharge: float = 0,
) -> None:
    for entity_id, value in (
        ("sensor.grid_export", export),
        ("sensor.grid_import", grid),
        ("sensor.charge", charge),
        ("sensor.discharge", discharge),
    ):
        hass.states.async_set(entity_id, str(value), {"unit_of_measurement": "W"})


async def _start(
    hass: HomeAssistant, *loads: ConfigSubentryData, **config: Any
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, data={**CONFIG, **config}, subentries_data=list(loads)
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _minutes(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, count: int
) -> None:
    """Let the given number of minutes pass, one calculation per minute."""
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    for _ in range(count):
        freezer.tick(timedelta(minutes=1))
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()


def _state(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


@pytest.fixture
def calls(hass: HomeAssistant) -> dict[str, list[ServiceCall]]:
    """Record turn_on and turn_off of the loads instead of switching."""
    return {
        "on": async_mock_service(hass, "input_boolean", "turn_on"),
        "off": async_mock_service(hass, "input_boolean", "turn_off"),
    }


@pytest.fixture
def morning(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """10:00 with 3 kW export, heater off since an hour, 0 W."""
    freezer.move_to(datetime(2026, 6, 1, 8, 0, tzinfo=dt_util.UTC))
    hass.states.async_set("sensor.soc", "60", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.house", "400", {"unit_of_measurement": "W"})
    _measure(hass, export=3000)
    hass.states.async_set("sensor.heater_power", "0", {"unit_of_measurement": "W"})
    hass.states.async_set("input_boolean.heater", "off")
    freezer.tick(timedelta(hours=1))


# ------------------------------------------------------------------ setup


def _suggested(schema: dict[Any, Any]) -> dict[str, Any]:
    return {
        str(key): key.description["suggested_value"]
        for key in schema
        if key.description and "suggested_value" in key.description
    }


async def test_add_surplus_load_with_defaults(hass: HomeAssistant) -> None:
    """Name and switch are enough; mode is manual, priority the next one."""
    entry = await _start(hass, _load("Heater"))
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_LOAD), context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    schema = result["data_schema"].schema  # type: ignore[union-attr]
    suggested = _suggested(schema)
    assert suggested["priority"] == 2
    assert suggested["mode"] == "manual"
    assert suggested["rated_power"] == 2000.0
    assert suggested["run_threshold"] == 100.0
    advanced = next(v for k, v in schema.items() if str(k) == "advanced")
    assert advanced.options == {"collapsed": True}
    assert _suggested(advanced.schema.schema) == {
        "learn_rated_power": True,
        "min_run": 10.0,
        "min_pause": 5.0,
    }

    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Heizstab",
            "switch": "switch.immersion",
            "priority": 2,
            "rated_power": 2000,
            "mode": "manual",
            "run_threshold": 100,
            "advanced": {"learn_rated_power": True, "min_run": 10, "min_pause": 5},
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    load = next(s for s in entry.subentries.values() if s.title == "Heizstab")
    assert load.data["power_sensor"] is None
    assert load.data["mode"] == "manual"
    assert load.data["min_run"] == 10
    # the new load's entities exist without restarting Home Assistant
    assert _state(hass, "select.heizstab_mode") == "manual"
    assert _state(hass, "number.heizstab_priority") == "2.0"
    assert _state(hass, "switch.heizstab_learn_rated_power") == "on"
    assert hass.states.get("sensor.heizstab_reason") is not None
    assert hass.states.get("binary_sensor.heizstab_switch_on_recommendation")


async def test_a_switch_belongs_to_one_load_only(hass: HomeAssistant) -> None:
    entry = await _start(hass, _load("Heater"))
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_LOAD), context={"source": "user"}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Again",
            "switch": "input_boolean.heater",
            "priority": 2,
            "rated_power": 2000,
            "mode": "manual",
            "run_threshold": 100,
            "advanced": {"learn_rated_power": True, "min_run": 10, "min_pause": 5},
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"switch": "switch_taken"}


async def test_change_a_load(hass: HomeAssistant) -> None:
    """Reconfigure shows the stored values and keeps the load's entities."""
    entry = await _start(hass, _load("Heater"))
    load = next(iter(entry.subentries.values()))
    result = await entry.start_subentry_reconfigure_flow(hass, load.subentry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Heater",
            "switch": "input_boolean.heater",
            "power_sensor": "sensor.heater_power",
            "priority": 3,
            "rated_power": 1500,
            "mode": "manual",
            "run_threshold": 50,
            "advanced": {"learn_rated_power": False, "min_run": 20, "min_pause": 5},
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.subentries[load.subentry_id].data["rated_power"] == 1500
    assert _state(hass, "number.heater_rated_power") == "1500.0"
    assert _state(hass, "number.heater_minimum_run_time") == "20.0"
    assert _state(hass, "switch.heater_learn_rated_power") == "off"


async def test_central_settings_on_the_surplus_control_device(
    hass: HomeAssistant,
) -> None:
    """Values from the YAML package as defaults."""
    await _start(hass)
    device = "simplepv_surplus_control"
    for key, value in (
        ("switch_on_buffer", "200.0"),
        ("switch_on_delay", "3.0"),
        ("switch_on_at_most_every", "3.0"),
        ("minimum_time_between_switchings", "1.0"),
        ("off_at_battery_discharge_above", "100.0"),
        ("off_at_battery_discharge_after", "1.0"),
        ("off_at_grid_import_above", "100.0"),
        ("off_at_grid_import_after", "1.0"),
        ("off_at_free_power_below", "50.0"),
        ("off_at_too_little_free_power_after", "3.0"),
        ("smart_prioritization_delay", "5.0"),
    ):
        assert _state(hass, f"number.{device}_{key}") == value
    assert _state(hass, f"select.{device}_prioritization") == "strict"
    assert hass.states.get(FREE) is not None


@pytest.mark.usefixtures("morning")
async def test_free_power(hass: HomeAssistant) -> None:
    """Export minus battery discharge minus grid import."""
    _measure(hass, export=1200, discharge=200, grid=100)
    await _start(hass)
    assert _state(hass, FREE) == "900"


# ---------------------------------------------------------------- control


@pytest.mark.usefixtures("morning")
async def test_auto_load_is_switched_on_after_three_minutes(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    calls: dict[str, list[ServiceCall]],
) -> None:
    await _start(hass, _load("Heater"))
    await _minutes(hass, freezer, 2)
    assert calls["on"] == []
    assert _state(hass, "sensor.heater_reason") == "waiting"
    await _minutes(hass, freezer, 1)
    assert [c.data["entity_id"] for c in calls["on"]] == ["input_boolean.heater"]
    assert _state(hass, "binary_sensor.heater_switch_on_recommendation") == "on"


@pytest.mark.usefixtures("morning")
async def test_manual_load_is_never_switched(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    calls: dict[str, list[ServiceCall]],
) -> None:
    """Default mode: only a recommendation, the switch is left alone."""
    hass.states.async_set("input_boolean.heater", "on")
    hass.states.async_set("sensor.heater_power", "2000", {"unit_of_measurement": "W"})
    await _start(hass, _load("Heater", mode="manual"))
    _measure(hass, grid=1500)  # would switch an auto load off at once
    await _minutes(hass, freezer, 15)
    assert calls["on"] == calls["off"] == []
    assert _state(hass, "sensor.heater_reason") == "grid"
    assert _state(hass, "binary_sensor.heater_switch_on_recommendation") == "off"
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await entry.runtime_data.async_sunset()
    await hass.async_block_till_done()
    assert calls["off"] == []


@pytest.mark.usefixtures("morning")
async def test_auto_load_is_switched_off_on_grid_import(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    calls: dict[str, list[ServiceCall]],
) -> None:
    hass.states.async_set("input_boolean.heater", "on")
    hass.states.async_set("sensor.heater_power", "2000", {"unit_of_measurement": "W"})
    await _start(hass, _load("Heater"))
    _measure(hass, grid=1500)
    await _minutes(hass, freezer, 2)
    assert [c.data["entity_id"] for c in calls["off"]] == ["input_boolean.heater"]
    assert _state(hass, "sensor.heater_reason") == "grid"


@pytest.mark.usefixtures("morning")
async def test_without_power_sensor_the_rated_power_counts(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    calls: dict[str, list[ServiceCall]],
) -> None:
    """Agreed 11 Dec 2026: no sensor, so the rated power is used.

    Off: it needs rated power + buffer (2000 + 200 W) of free power.
    On: it counts as running (never "idle") and nothing is learned.
    """
    load = _load("Heater", power_sensor=None)
    _measure(hass, export=2150)
    await _start(hass, load)
    await _minutes(hass, freezer, 5)
    assert calls["on"] == []
    assert _state(hass, "sensor.heater_reason") == "not_enough"

    _measure(hass, export=2250)
    await _minutes(hass, freezer, 4)  # 3 minutes from the first one that fits
    assert len(calls["on"]) == 1

    hass.states.async_set("input_boolean.heater", "on")
    _measure(hass, export=300)
    await _minutes(hass, freezer, 15)
    assert _state(hass, "sensor.heater_reason") == "running"
    assert _state(hass, "number.heater_rated_power") == "2000.0"


@pytest.mark.usefixtures("morning")
async def test_sunset_switches_auto_loads_off(
    hass: HomeAssistant, calls: dict[str, list[ServiceCall]]
) -> None:
    hass.states.async_set("input_boolean.heater", "on")
    hass.states.async_set("input_boolean.heating", "on")
    await _start(
        hass,
        _load("Heater"),
        _load("Heating", switch="input_boolean.heating", mode="manual", priority=2),
    )
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await entry.runtime_data.async_sunset()
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in calls["off"]] == ["input_boolean.heater"]
    assert _state(hass, "sensor.heater_reason") == "sunset"


@pytest.mark.usefixtures("morning")
async def test_rated_power_is_learned_while_running(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    calls: dict[str, list[ServiceCall]],
) -> None:
    """Median of the measured power while running, in 10 W steps."""
    hass.states.async_set("input_boolean.heater", "on")
    hass.states.async_set("sensor.heater_power", "1847", {"unit_of_measurement": "W"})
    _measure(hass, export=500)
    entry = await _start(hass, _load("Heater", mode="manual"))
    await _minutes(hass, freezer, 12)
    assert _state(hass, "number.heater_rated_power") == "1850.0"
    load = next(iter(entry.subentries.values()))
    assert load.data["rated_power"] == 1850.0


@pytest.mark.usefixtures("morning")
async def test_learning_can_be_switched_off(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hass.states.async_set("input_boolean.heater", "on")
    hass.states.async_set("sensor.heater_power", "1847", {"unit_of_measurement": "W"})
    await _start(hass, _load("Heater", mode="manual", learn_rated_power=False))
    await _minutes(hass, freezer, 12)
    assert _state(hass, "number.heater_rated_power") == "2000.0"


@pytest.mark.usefixtures("morning")
async def test_load_settings_change_without_restart(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    calls: dict[str, list[ServiceCall]],
) -> None:
    """Mode and values are entities; changing them applies the next minute."""
    entry = await _start(hass, _load("Heater", mode="manual"))
    registry = er.async_get(hass)
    before = registry.async_get("select.heater_mode")
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.heater_mode", "option": "auto"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert next(iter(entry.subentries.values())).data["mode"] == "auto"
    assert registry.async_get("select.heater_mode") == before
    await _minutes(hass, freezer, 3)
    assert len(calls["on"]) == 1


# ------------------------------------------------------------ surely full


async def test_surely_full_uses_the_usable_state_of_charge(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """98 % refers to the usable state of charge once a discharge limit is
    set: 98.1 % real is only 97.9 % usable with a limit of 10 %."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(datetime(2026, 6, 1, 19, 0, tzinfo=dt_util.UTC))
    solcast = MockConfigEntry(domain="solcast_solar")
    solcast.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "sensor",
        "solcast_solar",
        "today",
        config_entry=solcast,
        suggested_object_id="solcast_today",
    )
    night = dt_util.now().replace(minute=0, second=0, microsecond=0)
    hass.states.async_set(
        "sensor.solcast_today",
        "0",
        {
            "detailedForecast": [
                {
                    "period_start": (night + timedelta(minutes=30 * i)).isoformat(),
                    "pv_estimate": 0.0,
                }
                for i in range(10)
            ]
        },
    )
    hass.states.async_set("sensor.soc", "98.1", {"unit_of_measurement": "%"})
    _measure(hass)
    await _start(hass, battery_min_soc=19.0, battery_empty_soc=10.0)
    full = "binary_sensor.simplepv_forecast_battery_surely_full"
    await _minutes(hass, freezer, 6)
    assert _state(hass, full) == "off"

    hass.states.async_set("sensor.soc", "98.3", {"unit_of_measurement": "%"})
    await _minutes(hass, freezer, 6)
    assert _state(hass, full) == "on"
