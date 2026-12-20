"""Base entity for Simple PV."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigSubentry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DOMAIN, NAME, Group
from .coordinator import SimplePvCoordinator
from .surplus_control import LoadStatus, load_config

# Devices are just "Battery", "Forecast", "Surplus" since 0.8.9. Entity IDs
# of new installs stay as before, from the old English device names: e.g.
# sensor.simplepv_battery_usable_state_of_charge. HA never renames existing IDs.
ID_PREFIX: dict[str, str] = {
    "battery": f"{NAME} battery",
    "forecast": f"{NAME} forecast",
    "surplus": f"{NAME} surplus control",
    "learning": f"{NAME} learning",
}
# Read once at import (HA imports integrations outside the event loop)
_EN = json.loads(
    (Path(__file__).parent / "translations" / "en.json").read_text(encoding="utf-8")
)


def object_id(platform: str, group: str, key: str) -> str:
    """Object ID as HA built it from the old device name and the English name."""
    name = _EN.get("entity", {}).get(platform, {}).get(key, {}).get("name", key)
    return slugify(f"{ID_PREFIX[group]} {name}")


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
        platform = type(self).__module__.rsplit(".", 1)[-1]
        self.entity_id = f"{platform}.{object_id(platform, group, key)}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{group}")},
            translation_key=group,
            entry_type=DeviceEntryType.SERVICE,
        )


class LoadEntity(CoordinatorEntity[SimplePvCoordinator]):
    """Entity of one surplus load; its device carries the load's name."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SimplePvCoordinator, subentry: ConfigSubentry, key: str
    ) -> None:
        """Set unique ID, translation key and the load's device."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self.subentry_id = subentry.subentry_id
        self._attr_unique_id = f"{entry_id}_{subentry.subentry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{subentry.subentry_id}")},
            name=subentry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        """Unavailable for the moment between removing the load and reload."""
        return (
            super().available
            and self.subentry_id in self.coordinator.config_entry.subentries
        )

    @property
    def subentry(self) -> ConfigSubentry:
        """The load's subentry as it is now."""
        return self.coordinator.config_entry.subentries[self.subentry_id]

    @property
    def conf(self) -> dict[str, Any]:
        """The load's settings."""
        return load_config(self.subentry)

    @property
    def status(self) -> LoadStatus:
        """Recommendation and reason of the last minute."""
        return self.coordinator.data.loads.get(self.subentry_id, LoadStatus())

    async def async_set_conf(self, key: str, value: Any) -> None:
        """Store one setting of the load and recalculate."""
        subentry = self.subentry
        self.hass.config_entries.async_update_subentry(
            self.coordinator.config_entry,
            subentry,
            data={**subentry.data, key: value},
        )
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()
