"""Switches of the surplus loads (settings, not the loads themselves)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_LOAD_LEARN
from .coordinator import SimplePvConfigEntry
from .entity import LoadEntity
from .surplus_control import load_subentries


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SimplePvConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add "learn rated power" for each surplus load."""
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
