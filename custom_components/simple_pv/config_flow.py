"""Setup wizard and "Configure" dialog for the SimplePV integration."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_EMPTY_SOC,
    CONF_BATTERY_MIN_SOC,
    CONF_BATTERY_SOC,
    CONF_BRIGHT_SKY,
    CONF_CONSUMPTION_POWER,
    CONF_FEED_IN_LIMIT,
    CONF_FORECAST_P10,
    CONF_FORECAST_P50,
    CONF_FORECAST_P90,
    CONF_GRID_EXPORT_POWER,
    CONF_GRID_IMPORT_POWER,
    CONF_LOAD_LEARN,
    CONF_LOAD_MIN_PAUSE,
    CONF_LOAD_MIN_RUN,
    CONF_LOAD_MODE,
    CONF_LOAD_POWER,
    CONF_LOAD_PRIORITY,
    CONF_LOAD_RATED,
    CONF_LOAD_SWITCH,
    CONF_LOAD_THRESHOLD,
    CONF_PV_MAX_POWER,
    CONF_PV_POWER,
    CONF_RESIDENTS,
    CONF_WEATHER,
    CONF_WIFI_PRESENCE,
    DEFAULT_BATTERY_CAPACITY_KWH,
    DEFAULT_BATTERY_EMPTY_SOC,
    DEFAULT_BATTERY_MIN_SOC,
    DEFAULT_PV_MAX_POWER,
    DOMAIN,
    FORECAST_INTEGRATIONS,
    LOAD_DEFAULTS,
    LOAD_MODES,
    NAME,
    SUBENTRY_LOAD,
)
from .forecast_source import async_read_forecast
from .surplus_control import load_config, load_subentries, next_priority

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
        vol.Optional(CONF_PV_POWER): _sensor(SensorDeviceClass.POWER),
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
        # empty = no limit, 0 = zero feed-in (agreed 20 Dec 2026)
        vol.Optional(CONF_FEED_IN_LIMIT): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=200,
                step=0.1,
                unit_of_measurement="kW",
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
    }
)

# What the learning archive collects besides the forecast (all optional)
LEARNING_KEYS = (CONF_WEATHER, CONF_BRIGHT_SKY, CONF_RESIDENTS, CONF_WIFI_PRESENCE)
LEARNING_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_WEATHER): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="weather")
        ),
        vol.Required(CONF_BRIGHT_SKY, default=False): selector.BooleanSelector(),
        vol.Optional(CONF_RESIDENTS): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="person", multiple=True)
        ),
        vol.Required(CONF_WIFI_PRESENCE, default=False): selector.BooleanSelector(),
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

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Offer "Add surplus load"."""
        return {SUBENTRY_LOAD: SurplusLoadFlow}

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


class SimplePvOptionsFlow(OptionsFlow):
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
                for key in (*FORECAST_KEYS, CONF_PV_POWER, CONF_FEED_IN_LIMIT):
                    self._data[key] = user_input.get(key)
                self._data[CONF_PV_MAX_POWER] = user_input.get(
                    CONF_PV_MAX_POWER, DEFAULT_PV_MAX_POWER
                )
                return await self.async_step_learning()
        return self.async_show_form(
            step_id="forecast",
            data_schema=self.add_suggested_values_to_schema(
                FORECAST_SCHEMA,
                user_input
                or {CONF_PV_MAX_POWER: DEFAULT_PV_MAX_POWER, **self._current},
            ),
            errors=errors,
        )

    async def async_step_learning(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Weather, residents and Wi-Fi devices for the learning archive."""
        if user_input is not None:
            for key in LEARNING_KEYS:
                self._data[key] = user_input.get(key)
            if not self._data[CONF_RESIDENTS]:
                self._data[CONF_RESIDENTS] = None
            return self.async_create_entry(data=self._data)
        return self.async_show_form(
            step_id="learning",
            data_schema=self.add_suggested_values_to_schema(
                LEARNING_SCHEMA,
                {CONF_BRIGHT_SKY: False, CONF_WIFI_PRESENCE: False, **self._current},
            ),
        )


# ------------------------------------------------------------ surplus loads

ADVANCED = "advanced"
ADVANCED_KEYS = (CONF_LOAD_LEARN, CONF_LOAD_MIN_RUN, CONF_LOAD_MIN_PAUSE)


def _number(
    unit: str | None, maximum: float, step: float = 1, minimum: float = 0
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _load_schema() -> vol.Schema:
    """Form of one surplus load; rarely changed values in a closed section."""
    return vol.Schema(
        {
            vol.Required(CONF_NAME): selector.TextSelector(),
            vol.Required(CONF_LOAD_SWITCH): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["switch", "input_boolean"])
            ),
            vol.Optional(CONF_LOAD_POWER): _sensor(SensorDeviceClass.POWER),
            vol.Required(CONF_LOAD_PRIORITY): _number(None, 99, minimum=1),
            vol.Required(CONF_LOAD_RATED): _number("W", 50000, step=10),
            vol.Required(CONF_LOAD_MODE): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=list(LOAD_MODES),
                    translation_key=CONF_LOAD_MODE,
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Required(CONF_LOAD_THRESHOLD): _number("W", 5000, step=10),
            vol.Required(ADVANCED): section(
                vol.Schema(
                    {
                        vol.Required(CONF_LOAD_LEARN): selector.BooleanSelector(),
                        vol.Required(CONF_LOAD_MIN_RUN): _number("min", 240),
                        vol.Required(CONF_LOAD_MIN_PAUSE): _number("min", 240),
                    }
                ),
                {"collapsed": True},
            ),
        }
    )


def _form_values(conf: dict[str, Any], name: str) -> dict[str, Any]:
    """Return the stored settings of a load as the form shows them."""
    values = {k: v for k, v in conf.items() if k not in ADVANCED_KEYS}
    values[CONF_NAME] = name
    values[ADVANCED] = {k: conf[k] for k in ADVANCED_KEYS}
    return values


def _stored(user_input: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Name and settings of a load from the form."""
    data = {k: v for k, v in user_input.items() if k not in (CONF_NAME, ADVANCED)}
    data.update(user_input.get(ADVANCED, {}))
    data[CONF_LOAD_PRIORITY] = int(data[CONF_LOAD_PRIORITY])
    data.setdefault(CONF_LOAD_POWER, None)
    return str(user_input[CONF_NAME]).strip(), {**LOAD_DEFAULTS, **data}


class SurplusLoadFlow(ConfigSubentryFlow):
    """Add or change one load that runs on PV surplus."""

    def _switch_taken(self, switch: str) -> bool:
        """Return whether another load already uses this switch."""
        current = (
            self._get_reconfigure_subentry().subentry_id
            if self.source == SOURCE_RECONFIGURE
            else None
        )
        return any(
            load_config(sub)[CONF_LOAD_SWITCH] == switch
            for sid, sub in load_subentries(self._get_entry()).items()
            if sid != current
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Name, switch and power; the rest has sensible defaults."""
        errors: dict[str, str] = {}
        if user_input is not None:
            title, data = _stored(user_input)
            if self._switch_taken(data[CONF_LOAD_SWITCH]):
                errors[CONF_LOAD_SWITCH] = "switch_taken"
            else:
                return self.async_create_entry(title=title, data=data)
        defaults = {
            **LOAD_DEFAULTS,
            CONF_LOAD_PRIORITY: next_priority(self._get_entry()),
        }
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _load_schema(), user_input or _form_values(defaults, "")
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change a load; prefilled with its current settings."""
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        if user_input is not None:
            title, data = _stored(user_input)
            if self._switch_taken(data[CONF_LOAD_SWITCH]):
                errors[CONF_LOAD_SWITCH] = "switch_taken"
            else:
                return self.async_update_and_abort(
                    self._get_entry(), subentry, title=title, data=data
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _load_schema(),
                user_input or _form_values(load_config(subentry), subentry.title),
            ),
            errors=errors,
        )
