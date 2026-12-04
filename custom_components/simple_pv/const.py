"""Constants for the Simple PV integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "simple_pv"
# Display name, a working title. Change it here, in manifest.json and hacs.json.
NAME: Final = "OpenEMS"

# Battery and grid measurements (config entry data keys)
CONF_BATTERY_SOC: Final = "battery_soc"
CONF_BATTERY_CAPACITY: Final = "battery_capacity"
CONF_BATTERY_CHARGE_POWER: Final = "battery_charge_power"
CONF_BATTERY_DISCHARGE_POWER: Final = "battery_discharge_power"
CONF_GRID_IMPORT_POWER: Final = "grid_import_power"
CONF_GRID_EXPORT_POWER: Final = "grid_export_power"

# PV forecast: one median forecast is required, the quantiles are optional
CONF_FORECAST_P50: Final = "forecast_p50"
CONF_FORECAST_P10: Final = "forecast_p10"
CONF_FORECAST_P90: Final = "forecast_p90"

DEFAULT_BATTERY_CAPACITY_KWH: Final = 10.0
