"""Base entity for Simple PV."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME, Group
from .coordinator import SimplePvCoordinator


class SimplePvEntity(CoordinatorEntity[SimplePvCoordinator]):
    """Entity of one Simple PV device (battery, forecast, ...)."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SimplePvCoordinator, key: str, group: Group
    ) -> None:
        """Set unique ID, translation key and device."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{group}")},
            translation_key=group,
            translation_placeholders={"name": NAME},
            entry_type=DeviceEntryType.SERVICE,
        )
