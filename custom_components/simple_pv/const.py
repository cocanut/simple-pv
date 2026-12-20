"""Constants for the Simple PV integration."""

from __future__ import annotations

from datetime import timedelta
from enum import StrEnum
from typing import Any, Final

from .core.models import Quantile

DOMAIN: Final = "simple_pv"
# Display name, a working title. Change it here, in manifest.json and hacs.json.
NAME: Final = "SimplePV"

# Battery and grid measurements (config entry data keys)
CONF_BATTERY_SOC: Final = "battery_soc"
# Total (nominal) capacity; the state of charge sensor refers to it
CONF_BATTERY_CAPACITY: Final = "battery_capacity"
# Emergency discharge limit: state of charge at which the inverter stops
# discharging in daily use, including any emergency reserve (for example 19 %).
# The key keeps its old name so existing setups keep their value.
CONF_BATTERY_MIN_SOC: Final = "battery_min_soc"
# Discharge limit: the part the BMS always keeps (Growatt ARK: 10 %); never
# above the emergency discharge limit. Base of the usable state of charge.
CONF_BATTERY_EMPTY_SOC: Final = "battery_empty_soc"
CONF_BATTERY_CHARGE_POWER: Final = "battery_charge_power"
CONF_BATTERY_DISCHARGE_POWER: Final = "battery_discharge_power"
CONF_GRID_IMPORT_POWER: Final = "grid_import_power"
CONF_GRID_EXPORT_POWER: Final = "grid_export_power"
# Household consumption without controllable loads, for the load profile
CONF_CONSUMPTION_POWER: Final = "consumption_power"

# PV forecast: one median forecast is required, the quantiles are optional
CONF_FORECAST_P50: Final = "forecast_p50"
CONF_FORECAST_P10: Final = "forecast_p10"
CONF_FORECAST_P90: Final = "forecast_p90"
# Highest PV power of the system: top of the card's kW axis
CONF_PV_MAX_POWER: Final = "pv_max_power"
# Measured PV power (optional): the card's look back
CONF_PV_POWER: Final = "pv_power"
# Feed-in limit in kW (optional): empty = none, 0 = zero feed-in. Marks
# curtailed slots, so the learning does not take them for bad weather.
CONF_FEED_IN_LIMIT: Final = "feed_in_limit"

# Learning data (step "Learning" of "Configure", all optional)
CONF_WEATHER: Final = "weather_entity"
CONF_BRIGHT_SKY: Final = "bright_sky"
CONF_RESIDENTS: Final = "residents"
CONF_WIFI_PRESENCE: Final = "wifi_presence"
# The archive, apart from the HA database and part of every backup
ARCHIVE_FILE: Final = (".storage", DOMAIN, "archive.db")
BRIGHT_SKY_URL: Final = "https://api.brightsky.dev/weather"
DEFAULT_ARCHIVE_YEARS: Final = 5

# Surplus loads: one config subentry per load ("Add surplus load")
SUBENTRY_LOAD: Final = "surplus_load"
CONF_LOAD_SWITCH: Final = "switch"
CONF_LOAD_POWER: Final = "power_sensor"
CONF_LOAD_PRIORITY: Final = "priority"
CONF_LOAD_RATED: Final = "rated_power"
CONF_LOAD_LEARN: Final = "learn_rated_power"
CONF_LOAD_MODE: Final = "mode"
CONF_LOAD_MIN_RUN: Final = "min_run"
CONF_LOAD_MIN_PAUSE: Final = "min_pause"
CONF_LOAD_THRESHOLD: Final = "run_threshold"
LOAD_MODES: Final = ("manual", "auto")
# Defaults agreed 11 Dec 2026: manual until the YAML package is switched off
LOAD_DEFAULTS: Final[dict[str, Any]] = {
    CONF_LOAD_RATED: 2000.0,
    CONF_LOAD_LEARN: True,
    CONF_LOAD_MODE: "manual",
    CONF_LOAD_MIN_RUN: 10.0,
    CONF_LOAD_MIN_PAUSE: 5.0,
    CONF_LOAD_THRESHOLD: 100.0,
}
# Measurements kept for learning the rated power (one per minute)
LEARN_SAMPLES: Final = 60

# Integrations whose sensors SimplePV can read a forecast from
FORECAST_INTEGRATIONS: Final = (
    "solcast_solar",
    "forecast_solar",
    "open_meteo_solar_forecast",
)

DEFAULT_BATTERY_CAPACITY_KWH: Final = 10.0
DEFAULT_BATTERY_MIN_SOC: Final = 0.0
DEFAULT_BATTERY_EMPTY_SOC: Final = 0.0
DEFAULT_PV_MAX_POWER: Final = 10.0

# Load profile: hourly means of the last 14 days, reloaded every hour
PROFILE_DAYS: Final = 14
PROFILE_REFRESH: Final = timedelta(hours=1)

# "Battery surely full" switches on after 5 and off after 2 minutes
SURELY_FULL_ON_DELAY: Final = timedelta(minutes=5)
SURELY_FULL_OFF_DELAY: Final = timedelta(minutes=2)

# Keep the last good PV forecast this long if the source becomes unavailable
FORECAST_HOLD: Final = timedelta(hours=1)


class Group(StrEnum):
    """Devices that group the entities in Home Assistant."""

    BATTERY = "battery"
    FORECAST = "forecast"
    SURPLUS = "surplus"
    LEARNING = "learning"


class Setting(StrEnum):
    """Settings shown as number and select entities."""

    CAPACITY = "battery_capacity"
    CONTROL_QUANTILE = "control_quantile"
    LOAD_FACTOR = "load_factor"
    RESERVE_BUFFER = "reserve_buffer"
    RESERVE_HYSTERESIS = "reserve_hysteresis"
    FULL_SOC = "full_soc"
    FALLBACK_LOAD = "fallback_load"
    CURVE_FACTOR_P10 = "curve_factor_p10"
    CURVE_FACTOR_P50 = "curve_factor_p50"
    CURVE_FACTOR_P90 = "curve_factor_p90"
    CHARGE_EFFICIENCY = "charge_efficiency"
    DISCHARGE_EFFICIENCY = "discharge_efficiency"
    MAX_CHARGE_POWER = "max_charge_power"
    MAX_DISCHARGE_POWER = "max_discharge_power"
    MIN_SOC = "battery_min_soc"
    EMPTY_SOC = "battery_empty_soc"
    PV_MAX_POWER = "pv_max_power"
    ARCHIVE_YEARS = "archive_years"
    # surplus control (central)
    SURPLUS_ON_BUFFER = "surplus_on_buffer"
    SURPLUS_ON_DELAY = "surplus_on_delay"
    SURPLUS_ON_INTERVAL = "surplus_on_interval"
    SURPLUS_SWITCH_INTERVAL = "surplus_switch_interval"
    SURPLUS_DISCHARGE_LIMIT = "surplus_discharge_limit"
    SURPLUS_DISCHARGE_DELAY = "surplus_discharge_delay"
    SURPLUS_IMPORT_LIMIT = "surplus_import_limit"
    SURPLUS_IMPORT_DELAY = "surplus_import_delay"
    SURPLUS_LOW = "surplus_low"
    SURPLUS_LOW_DELAY = "surplus_low_delay"
    SURPLUS_STRATEGY = "surplus_strategy"
    SURPLUS_SMART_DELAY = "surplus_smart_delay"


DEFAULT_SETTINGS: Final[dict[Setting, Any]] = {
    Setting.CONTROL_QUANTILE: Quantile.P10.value,
    Setting.LOAD_FACTOR: 1.25,
    Setting.RESERVE_BUFFER: 1.0,
    Setting.RESERVE_HYSTERESIS: 0.5,
    Setting.FULL_SOC: 98.0,
    Setting.FALLBACK_LOAD: 500.0,
    Setting.CURVE_FACTOR_P10: 1.2,
    Setting.CURVE_FACTOR_P50: 1.0,
    Setting.CURVE_FACTOR_P90: 0.8,
    Setting.CHARGE_EFFICIENCY: 95.0,
    Setting.DISCHARGE_EFFICIENCY: 95.0,
    Setting.MAX_CHARGE_POWER: 5.0,
    Setting.MAX_DISCHARGE_POWER: 5.0,
    Setting.MIN_SOC: 0.0,
    Setting.EMPTY_SOC: 0.0,
    Setting.PV_MAX_POWER: 10.0,
    Setting.ARCHIVE_YEARS: float(DEFAULT_ARCHIVE_YEARS),
    Setting.SURPLUS_ON_BUFFER: 200.0,
    Setting.SURPLUS_ON_DELAY: 3.0,
    Setting.SURPLUS_ON_INTERVAL: 3.0,
    Setting.SURPLUS_SWITCH_INTERVAL: 1.0,
    Setting.SURPLUS_DISCHARGE_LIMIT: 100.0,
    Setting.SURPLUS_DISCHARGE_DELAY: 1.0,
    Setting.SURPLUS_IMPORT_LIMIT: 100.0,
    Setting.SURPLUS_IMPORT_DELAY: 1.0,
    Setting.SURPLUS_LOW: 50.0,
    Setting.SURPLUS_LOW_DELAY: 3.0,
    Setting.SURPLUS_STRATEGY: "strict",
    Setting.SURPLUS_SMART_DELAY: 5.0,
}

# Settings that come from the setup wizard: stored in the config entry, so
# "Configure" and the number entities always show the same value
ENTRY_SETTINGS: Final[dict[Setting, str]] = {
    Setting.CAPACITY: CONF_BATTERY_CAPACITY,
    Setting.MIN_SOC: CONF_BATTERY_MIN_SOC,
    Setting.EMPTY_SOC: CONF_BATTERY_EMPTY_SOC,
    Setting.PV_MAX_POWER: CONF_PV_MAX_POWER,
}

CURVE_FACTORS: Final = {
    Quantile.P10: Setting.CURVE_FACTOR_P10,
    Quantile.P50: Setting.CURVE_FACTOR_P50,
    Quantile.P90: Setting.CURVE_FACTOR_P90,
}
