"""Config flow for the Simple PV integration."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_SOC,
    CONF_CONSUMPTION_POWER,
    CONF_FORECAST_P10,
    CONF_FORECAST_P50,
    CONF_FORECAST_P90,
    CONF_GRID_EXPORT_POWER,
    CONF_GRID_IMPORT_POWER,
    DEFAULT_BATTERY_CAPACITY_KWH,
    DOMAIN,
    NAME,
)


def _sensor(device_class: SensorDeviceClass | None = None) -> selector.EntitySelector:
    """Return a selector for one sensor entity, optionally by device class."""
    config = selector.EntitySelectorConfig(domain="sensor")
    if device_class is not None:
        config = selector.EntitySelectorConfig(
            domain="sensor", device_class=device_class.value
        )
    return selector.EntitySelector(config)


BATTERY_GRID_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BATTERY_SOC): _sensor(SensorDeviceClass.BATTERY),
        vol.Required(
            CONF_BATTERY_CAPACITY, default=DEFAULT_BATTERY_CAPACITY_KWH
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0.5,
                max=200,
                step=0.1,
                unit_of_measurement="kWh",
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
        vol.Required(CONF_BATTERY_CHARGE_POWER): _sensor(SensorDeviceClass.POWER),
        vol.Required(CONF_BATTERY_DISCHARGE_POWER): _sensor(SensorDeviceClass.POWER),
        vol.Required(CONF_GRID_IMPORT_POWER): _sensor(SensorDeviceClass.POWER),
        vol.Required(CONF_GRID_EXPORT_POWER): _sensor(SensorDeviceClass.POWER),
        vol.Required(CONF_CONSUMPTION_POWER): _sensor(SensorDeviceClass.POWER),
    }
)

FORECAST_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_FORECAST_P50): _sensor(),
        vol.Optional(CONF_FORECAST_P10): _sensor(),
        vol.Optional(CONF_FORECAST_P90): _sensor(),
    }
)


class SimplePvConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Simple PV in two steps: battery and grid, then PV forecast."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with empty collected data."""
        self._data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the battery and grid measurements."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_forecast()
        return self.async_show_form(step_id="user", data_schema=BATTERY_GRID_SCHEMA)

    async def async_step_forecast(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the PV forecast (median required, quantiles optional)."""
        if user_input is not None:
            self._data.update(user_input)
            return self.async_create_entry(title=NAME, data=self._data)
        return self.async_show_form(step_id="forecast", data_schema=FORECAST_SCHEMA)
