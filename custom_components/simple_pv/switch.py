"""Switches of the surplus loads (settings, not the loads themselves)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_LOAD_LEARN, Group
from .coordinator import SimplePvConfigEntry, SimplePvCoordinator
from .entity import LoadEntity, SimplePvEntity
from .surplus_control import load_subentries


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SimplePvConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the learning switches and "learn rated power" for each load."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            ArchiveSwitch(coordinator, "archive", "enabled", default=True),
            ArchiveSwitch(coordinator, "away", "away", default=False),
        ]
    )
    for sid, subentry in load_subentries(entry).items():
        async_add_entities(
            [LearnSwitch(entry.runtime_data, subentry, CONF_LOAD_LEARN)],
            config_subentry_id=sid,
        )


class LearnSwitch(LoadEntity, SwitchEntity):
    """On: the rated power follows the measured power (needs a power sensor)."""

    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        """Return whether the rated power is learned."""
        return bool(self.conf[CONF_LOAD_LEARN])

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Learn the rated power."""
        await self.async_set_conf(CONF_LOAD_LEARN, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Keep the rated power as entered."""
        await self.async_set_conf(CONF_LOAD_LEARN, False)


class ArchiveSwitch(SimplePvEntity, SwitchEntity, RestoreEntity):
    """A switch of the learning archive that survives restarts.

    "Collect learning data" (on by default): off = nothing is stored.
    "Away": holiday; these days do not count for the normal load profile.
    """

    def __init__(
        self,
        coordinator: SimplePvCoordinator,
        key: str,
        attribute: str,
        *,
        default: bool,
    ) -> None:
        """Bind the archive attribute."""
        super().__init__(coordinator, key, Group.LEARNING)
        self._attribute = attribute
        if key == "archive":
            self._attr_entity_category = EntityCategory.CONFIG
        setattr(coordinator.learning, attribute, default)

    async def async_added_to_hass(self) -> None:
        """Restore the last state."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            setattr(self.coordinator.learning, self._attribute, last.state == "on")
        if self._attribute == "enabled":
            # collect only once the user's choice is known
            self.coordinator.learning.restored = True

    @property
    def is_on(self) -> bool:
        """Return the current state."""
        return bool(getattr(self.coordinator.learning, self._attribute))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch on."""
        setattr(self.coordinator.learning, self._attribute, True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch off."""
        setattr(self.coordinator.learning, self._attribute, False)
        self.async_write_ha_state()
