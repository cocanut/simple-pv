"""Setup wizard and "Configure" dialog for the SimplePV integration."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_EMPTY_SOC,
    CONF_BATTERY_MIN_SOC,
    CONF_BATTERY_SOC,
    CONF_CONSUMPTION_POWER,
    CONF_FORECAST_P10,
    CONF_FORECAST_P50,
    CONF_FORECAST_P90,
    CONF_GRID_EXPORT_POWER,
    CONF_GRID_IMPORT_POWER,
    CONF_PV_MAX_POWER,
    DEFAULT_BATTERY_CAPACITY_KWH,
    DEFAULT_BATTERY_EMPTY_SOC,
    DEFAULT_BATTERY_MIN_SOC,
    DEFAULT_PV_MAX_POWER,
    DOMAIN,
    FORECAST_INTEGRATIONS,
    NAME,
)
from .forecast_source import async_read_forecast

FORECAST_KEYS = (CONF_FORECAST_P50, CONF_FORECAST_P10, CONF_FORECAST_P90)


def _sensor(device_class: SensorDeviceClass | None = None) -> selector.EntitySelector:
    """Return a selector for one sensor entity, optionally by device class."""
    config = selector.EntitySelectorConfig(domain="sensor")
    if device_class is not None:
        config = selector.EntitySelectorConfig(
            domain="sensor", device_class=device_class.value
        )
    return selector.EntitySelector(config)


def _forecast_sensor() -> selector.EntitySelector:
    """Return a selector that only offers sensors of forecast integrations."""
    return selector.EntitySelector(
        selector.EntitySelectorConfig(
            filter=[
                selector.EntityWithDeviceFilterSelectorConfig(
                    integration=integration, domain="sensor"
                )
                for integration in FORECAST_INTEGRATIONS
            ]
        )
    )


def _percent() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            max=50,
            step=1,
            unit_of_measurement="%",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _battery_errors(user_input: dict[str, Any]) -> dict[str, str]:
    """Refuse a discharge limit above the emergency discharge limit."""
    empty = user_input.get(CONF_BATTERY_EMPTY_SOC, DEFAULT_BATTERY_EMPTY_SOC)
    reserve = user_input.get(CONF_BATTERY_MIN_SOC, DEFAULT_BATTERY_MIN_SOC)
    if float(empty) > float(reserve):
        return {CONF_BATTERY_EMPTY_SOC: "empty_above_reserve"}
    return {}


BATTERY_GRID_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BATTERY_SOC): _sensor(SensorDeviceClass.BATTERY),
        vol.Required(
            CONF_BATTERY_CAPACITY, default=DEFAULT_BATTERY_CAPACITY_KWH
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0.5,
                max=200,
                step=0.01,
                unit_of_measurement="kWh",
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
        vol.Required(CONF_BATTERY_MIN_SOC, default=DEFAULT_BATTERY_MIN_SOC): _percent(),
        vol.Required(
            CONF_BATTERY_EMPTY_SOC, default=DEFAULT_BATTERY_EMPTY_SOC
        ): _percent(),
        vol.Required(CONF_BATTERY_CHARGE_POWER): _sensor(SensorDeviceClass.POWER),
        vol.Required(CONF_BATTERY_DISCHARGE_POWER): _sensor(SensorDeviceClass.POWER),
        vol.Required(CONF_GRID_IMPORT_POWER): _sensor(SensorDeviceClass.POWER),
        vol.Required(CONF_GRID_EXPORT_POWER): _sensor(SensorDeviceClass.POWER),
        vol.Required(CONF_CONSUMPTION_POWER): _sensor(SensorDeviceClass.POWER),
    }
)

FORECAST_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_FORECAST_P50): _forecast_sensor(),
        vol.Optional(CONF_FORECAST_P10): _forecast_sensor(),
        vol.Optional(CONF_FORECAST_P90): _forecast_sensor(),
        vol.Required(
            CONF_PV_MAX_POWER, default=DEFAULT_PV_MAX_POWER
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0.1,
                max=200,
                step=0.1,
                unit_of_measurement="kW",
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
    }
)


async def _forecast_errors(
    hass: HomeAssistant, user_input: dict[str, Any]
) -> dict[str, str]:
    """Return an error for each chosen sensor without a readable forecast."""
    errors: dict[str, str] = {}
    for key in FORECAST_KEYS:
        entity_id = user_input.get(key)
        if entity_id and not await async_read_forecast(hass, entity_id):
            errors[key] = "no_forecast"
    return errors


class SimplePvConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up SimplePV in two steps: battery and grid, then PV forecast."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with empty collected data."""
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SimplePvOptionsFlow:
        """Offer "Configure" to change the wizard's answers later."""
        return SimplePvOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the battery and grid measurements."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _battery_errors(user_input)
            if not errors:
                self._data.update(user_input)
                return await self.async_step_forecast()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                BATTERY_GRID_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    async def async_step_forecast(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the PV forecast (median required, quantiles optional)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _forecast_errors(self.hass, user_input)
            if not errors:
                self._data.update(user_input)
                return self.async_create_entry(title=NAME, data=self._data)
        return self.async_show_form(
            step_id="forecast",
            data_schema=self.add_suggested_values_to_schema(
                FORECAST_SCHEMA, user_input or {}
            ),
            errors=errors,
        )


class SimplePvOptionsFlow(OptionsFlowWithReload):
    """Change sensors, battery and forecast after setup ("Configure")."""

    def __init__(self) -> None:
        """Start with empty collected data."""
        self._data: dict[str, Any] = {}

    @property
    def _current(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Battery and grid, prefilled with the current values."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _battery_errors(user_input)
            if not errors:
                self._data.update(user_input)
                return await self.async_step_forecast()
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                BATTERY_GRID_SCHEMA, user_input or self._current
            ),
            errors=errors,
        )

    async def async_step_forecast(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """PV forecast, prefilled; an emptied P10 or P90 field is removed."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _forecast_errors(self.hass, user_input)
            if not errors:
                for key in FORECAST_KEYS:
                    self._data[key] = user_input.get(key)
                self._data[CONF_PV_MAX_POWER] = user_input.get(
                    CONF_PV_MAX_POWER, DEFAULT_PV_MAX_POWER
                )
                return self.async_create_entry(data=self._data)
        return self.async_show_form(
            step_id="forecast",
            data_schema=self.add_suggested_values_to_schema(
                FORECAST_SCHEMA,
                user_input
                or {CONF_PV_MAX_POWER: DEFAULT_PV_MAX_POWER, **self._current},
            ),
            errors=errors,
        )
