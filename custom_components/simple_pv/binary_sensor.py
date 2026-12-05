"""Battery forecast binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import Group
from .coordinator import SimplePvConfigEntry
from .entity import SimplePvEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SimplePvConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            SurelyFullSensor(coordinator, "battery_surely_full", Group.FORECAST),
            FullTomorrowSensor(coordinator, "battery_full_tomorrow", Group.FORECAST),
        ]
    )


class SurelyFullSensor(SimplePvEntity, BinarySensorEntity):
    """Battery will be full today for sure, so its charging power is free."""

    @property
    def is_on(self) -> bool | None:
        """Return the debounced state (unknown without inputs)."""
        return self.coordinator.data.surely_full


class FullTomorrowSensor(SimplePvEntity, BinarySensorEntity):
    """Battery is expected to get full tomorrow."""

    @property
    def available(self) -> bool:
        """Only available while the forecast covers tomorrow."""
        return super().available and self.coordinator.data.tomorrow is not None

    @property
    def is_on(self) -> bool | None:
        """Return whether the battery gets full tomorrow."""
        tomorrow = self.coordinator.data.tomorrow
        return tomorrow.full if tomorrow else None
