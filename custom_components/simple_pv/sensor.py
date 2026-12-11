"""Battery forecast sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_BATTERY_SOC, CONF_PV_POWER, Group, Setting
from .coordinator import ForecastData, SimplePvConfigEntry
from .core.forecast import usable_soc
from .core.surplus import Reason
from .entity import LoadEntity, SimplePvEntity
from .surplus_control import load_subentries


@dataclass(frozen=True, kw_only=True)
class ForecastSensorDescription(SensorEntityDescription):
    """Sensor reading one value from the forecast data."""

    value: Callable[[ForecastData], float | datetime | None]
    group: Group = Group.FORECAST


def _tomorrow_reserve(data: ForecastData) -> float | None:
    return data.tomorrow.reserve_kwh if data.tomorrow else None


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
    ForecastSensorDescription(
        key="free_power",
        group=Group.SURPLUS,
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda d: None if d.free_w is None else round(d.free_w),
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
            UsableSocSensor(coordinator, "usable_soc", Group.BATTERY),
            InputStatusSensor(coordinator, "input_status", Group.FORECAST),
        ]
    )
    for sid, subentry in load_subentries(entry).items():
        async_add_entities(
            [ReasonSensor(coordinator, subentry, "reason")], config_subentry_id=sid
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
    """Current state of charge, with the forecast curve as attribute.

    The attribute ``forecast`` holds the state of charge per 30 minutes for
    the cautious (P10), expected (P50) and optimistic (P90) case, for charts.
    """

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"forecast", "load_profile"})

    @property
    def native_value(self) -> float | None:
        """Return the current state of charge (steady while it does not change)."""
        return self.coordinator.data.soc

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the curve and the learned load profile."""
        data = self.coordinator.data
        return {
            "quantiles_available": data.has_quantiles,
            "forecast": [
                {
                    "time": p.time.isoformat(),
                    **{
                        k: v
                        for k, v in asdict(p).items()
                        if k != "time" and v is not None
                    },
                }
                for p in data.curve
            ],
            "load_profile": {str(h): w for h, w in data.profile_w.items()},
            # for the card: area between them, usable state of charge
            "empty_soc": float(self.coordinator.settings[Setting.EMPTY_SOC]),
            "reserve_soc": float(self.coordinator.settings[Setting.MIN_SOC]),
            # top of the card's kW axis
            "pv_max_power": float(self.coordinator.settings[Setting.PV_MAX_POWER]),
            # measured values for the card's look back
            "soc_entity": self.coordinator.config.get(CONF_BATTERY_SOC),
            "pv_power_entity": self.coordinator.config.get(CONF_PV_POWER),
        }


class UsableSocSensor(SimplePvEntity, SensorEntity):
    """State of charge without the part below the discharge limit."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        """Return the usable state of charge."""
        soc = self.coordinator.data.soc
        if soc is None:
            return None
        return usable_soc(soc, float(self.coordinator.settings[Setting.EMPTY_SOC]))


class InputStatusSensor(SimplePvEntity, SensorEntity):
    """Diagnostic: are all inputs usable? Attribute lists the problems."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: Any, key: str, group: Group) -> None:
        """Offer the two states."""
        super().__init__(coordinator, key, group)
        self._attr_options = ["ok", "problem"]

    @property
    def native_value(self) -> str:
        """Return ok or problem."""
        return "problem" if self.coordinator.data.problems else "ok"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the problem and the hint per entity."""
        data = self.coordinator.data
        return {"problems": dict(data.problems), "hints": dict(data.hints)}


class ReasonSensor(LoadEntity, SensorEntity):
    """Why the load is (recommended) on or off this minute."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, coordinator: Any, subentry: Any, key: str) -> None:
        """Offer every reason."""
        super().__init__(coordinator, subentry, key)
        self._attr_options = [r.value for r in Reason]

    @property
    def native_value(self) -> str | None:
        """Return the reason of the last minute."""
        reason = self.status.reason
        return None if reason is None else reason.value
