"""Battery forecast sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import Group
from .coordinator import ForecastData, SimplePvConfigEntry
from .entity import SimplePvEntity


@dataclass(frozen=True, kw_only=True)
class ForecastSensorDescription(SensorEntityDescription):
    """Sensor reading one value from the forecast data."""

    value: Callable[[ForecastData], float | datetime | None]
    group: Group = Group.FORECAST


def _tomorrow_reserve(data: ForecastData) -> float | None:
    return data.tomorrow.reserve_kwh if data.tomorrow else None


def _highest_today(data: ForecastData) -> float | None:
    if not data.curve:
        return None
    today = data.curve[0].time.date()
    values = [p.p50 for p in data.curve if p.time.date() == today]
    return max(values, default=None)


SENSORS: tuple[ForecastSensorDescription, ...] = (
    ForecastSensorDescription(
        key="reserve_today",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        suggested_display_precision=2,
        value=lambda d: d.reserve_today,
    ),
    ForecastSensorDescription(
        key="reserve_tomorrow",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        suggested_display_precision=2,
        value=_tomorrow_reserve,
    ),
    ForecastSensorDescription(
        key="battery_full_at",
        group=Group.BATTERY,
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda d: d.full_at,
    ),
    ForecastSensorDescription(
        key="battery_empty_at",
        group=Group.BATTERY,
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda d: d.empty_at,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SimplePvConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the forecast sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(ForecastSensor(coordinator, d) for d in SENSORS),
            SocForecastSensor(coordinator, "soc_forecast", Group.FORECAST),
        ]
    )


class ForecastSensor(SimplePvEntity, SensorEntity):
    """A single value from the battery forecast."""

    entity_description: ForecastSensorDescription

    def __init__(
        self, coordinator: Any, description: ForecastSensorDescription
    ) -> None:
        """Bind the description."""
        super().__init__(coordinator, description.key, description.group)
        self.entity_description = description

    @property
    def native_value(self) -> float | datetime | None:
        """Return the value from the latest calculation."""
        return self.entity_description.value(self.coordinator.data)


class SocForecastSensor(SimplePvEntity, SensorEntity):
    """Highest expected state of charge today, with the full curve.

    The attribute ``forecast`` holds the state of charge per 30 minutes for
    the cautious (P10), expected (P50) and optimistic (P90) case, for charts.
    """

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"forecast", "load_profile"})

    @property
    def native_value(self) -> float | None:
        """Return the highest expected (P50) state of charge today."""
        return _highest_today(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the curve and the learned load profile."""
        data = self.coordinator.data
        return {
            "quantiles_available": data.has_quantiles,
            "forecast": [
                {
                    "time": p.time.isoformat(),
                    "p10": p.p10,
                    "p50": p.p50,
                    "p90": p.p90,
                }
                for p in data.curve
            ],
            "load_profile": {str(h): w for h, w in data.profile_w.items()},
        }
