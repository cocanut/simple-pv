"""Tests for the setup wizard (config flow) and the "Configure" dialog."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.simple_pv.config_flow import BATTERY_GRID_SCHEMA, FORECAST_SCHEMA
from custom_components.simple_pv.const import DOMAIN, FORECAST_INTEGRATIONS, NAME

BATTERY_GRID = {
    "battery_soc": "sensor.battery_soc",
    "battery_capacity": 10.24,
    "battery_min_soc": 10.0,
    "battery_empty_soc": 0.0,
    "battery_charge_power": "sensor.battery_charge",
    "battery_discharge_power": "sensor.battery_discharge",
    "grid_import_power": "sensor.grid_import",
    "grid_export_power": "sensor.grid_export",
    "consumption_power": "sensor.house_power",
}


def _solcast_sensor(hass: HomeAssistant, object_id: str) -> str:
    """Add a Solcast-like sensor with a detailed forecast, return its id."""
    solcast = MockConfigEntry(domain="solcast_solar")
    solcast.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "sensor",
        "solcast_solar",
        object_id,
        config_entry=solcast,
        suggested_object_id=object_id,
    )
    start = dt_util.start_of_local_day() + timedelta(hours=10)
    forecast = [
        {
            "period_start": (start + timedelta(minutes=30 * i)).isoformat(),
            "pv_estimate": 3.0,
            "pv_estimate10": 2.0,
            "pv_estimate90": 4.0,
        }
        for i in range(4)
    ]
    entity_id = f"sensor.{object_id}"
    hass.states.async_set(entity_id, "24", {"detailedForecast": forecast})
    return entity_id


@pytest.fixture
def forecast(hass: HomeAssistant) -> str:
    return _solcast_sensor(hass, "solcast_forecast_today")


def _schema_field(schema: object, key: str) -> object:
    for marker, value in schema.schema.items():  # type: ignore[attr-defined]
        if marker == key:
            return value
    raise KeyError(key)


async def test_full_flow_with_median_forecast_only(
    hass: HomeAssistant, forecast: str
) -> None:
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
        result["flow_id"], {"forecast_p50": forecast}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NAME
    # Max. PV power: 10 kW unless changed (agreed 10 Dec 2026)
    assert result["data"] == {
        **BATTERY_GRID,
        "forecast_p50": forecast,
        "pv_max_power": 10.0,
    }


async def test_flow_with_all_quantiles(hass: HomeAssistant, forecast: str) -> None:
    """P10 and P90 are stored when given."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], BATTERY_GRID
    )
    chosen = {
        "forecast_p50": forecast,
        "forecast_p10": _solcast_sensor(hass, "low"),
        "forecast_p90": _solcast_sensor(hass, "high"),
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], chosen)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {**BATTERY_GRID, **chosen, "pv_max_power": 10.0}


def test_capacity_with_two_decimals() -> None:
    """Test 3a: 9.21 kWh is accepted and stored exactly."""
    assert BATTERY_GRID_SCHEMA({**BATTERY_GRID, "battery_capacity": 9.21})[
        "battery_capacity"
    ] == pytest.approx(9.21)
    capacity = _schema_field(BATTERY_GRID_SCHEMA, "battery_capacity")
    assert capacity.config["step"] == 0.01  # type: ignore[attr-defined]


def test_wizard_asks_for_both_discharge_limits() -> None:
    """Test 4 (changed 10 Dec 2026): the wizard asks for the emergency
    discharge limit and, right after it, the discharge limit; both 0 %."""
    data = {
        k: v
        for k, v in BATTERY_GRID.items()
        if k not in ("battery_min_soc", "battery_empty_soc")
    }
    checked = BATTERY_GRID_SCHEMA(data)
    assert (checked["battery_min_soc"], checked["battery_empty_soc"]) == (0, 0)
    keys = [str(k) for k in BATTERY_GRID_SCHEMA.schema]
    assert keys.index("battery_empty_soc") == keys.index("battery_min_soc") + 1


def test_forecast_fields_only_offer_forecast_integrations() -> None:
    """Test 3b: the dropdowns only list sensors of forecast integrations."""
    for key in ("forecast_p50", "forecast_p10", "forecast_p90"):
        config = _schema_field(FORECAST_SCHEMA, key).config  # type: ignore[attr-defined]
        integrations = {f["integration"] for f in config["filter"]}
        assert integrations == set(FORECAST_INTEGRATIONS)


async def test_sensor_without_forecast_is_refused(
    hass: HomeAssistant, forecast: str
) -> None:
    """Test 3b: a sensor without a readable forecast gives a clear error."""
    hass.states.async_set("sensor.forecast_energy_today", "24")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], BATTERY_GRID
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"forecast_p50": forecast, "forecast_p10": "sensor.forecast_energy_today"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"forecast_p10": "no_forecast"}


async def test_only_one_instance(hass: HomeAssistant) -> None:
    """A second setup is refused."""
    MockConfigEntry(domain=DOMAIN, data={}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_setup_and_unload(hass: HomeAssistant, forecast: str) -> None:
    """The entry loads and unloads cleanly."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={**BATTERY_GRID, "forecast_p50": forecast}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.NOT_LOADED


# --------------------------------------------------------------- Configure


@pytest.fixture
async def entry(hass: HomeAssistant, forecast: str) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            **BATTERY_GRID,
            "battery_capacity": 9.21,
            "forecast_p50": forecast,
            "forecast_p10": forecast,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_configure_changes_sensors_and_battery(
    hass: HomeAssistant, entry: MockConfigEntry, forecast: str
) -> None:
    """Test 1a: "Configure" changes every answer, and the values are used."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    changed = {
        **BATTERY_GRID,
        "battery_soc": "sensor.other_soc",
        "battery_capacity": 10.24,
        "battery_min_soc": 15.0,
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], changed
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "forecast"

    # P10 emptied: it is removed
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"forecast_p50": forecast}
    )
    assert result["step_id"] == "learning"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.config["battery_soc"] == "sensor.other_soc"
    assert not coordinator.config["forecast_p10"]
    assert coordinator.battery.capacity_kwh == pytest.approx(10.24)
    assert coordinator.battery.min_soc == 15.0
    assert float(
        hass.states.get("number.simplepv_battery_total_capacity").state  # type: ignore[union-attr]
    ) == pytest.approx(10.24)


async def test_configure_shows_number_entity_value(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Test 1a: a capacity changed on the device page shows up in "Configure"."""
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.simplepv_battery_total_capacity", "value": 10.24},
        blocking=True,
    )
    assert entry.runtime_data.config["battery_capacity"] == pytest.approx(10.24)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema = result["data_schema"]
    capacity = next(m for m in schema.schema if m == "battery_capacity")
    assert capacity.description["suggested_value"] == pytest.approx(10.24)
