"""Settings as select entities."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_LOAD_MODE, DEFAULT_SETTINGS, LOAD_MODES, Group, Setting
from .coordinator import SimplePvConfigEntry, SimplePvCoordinator
from .core.models import Quantile
from .core.surplus import Strategy
from .entity import LoadEntity, SimplePvEntity
from .surplus_control import load_subentries


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SimplePvConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the setting selects and the mode of each surplus load."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            SettingSelect(
                coordinator,
                Setting.CONTROL_QUANTILE,
                Group.FORECAST,
                [q.value for q in Quantile],
            ),
            SettingSelect(
                coordinator,
                Setting.SURPLUS_STRATEGY,
                Group.SURPLUS,
                [s.value for s in Strategy],
            ),
        ]
    )
    for sid, subentry in load_subentries(entry).items():
        async_add_entities(
            [LoadModeSelect(coordinator, subentry, CONF_LOAD_MODE)],
            config_subentry_id=sid,
        )


class SettingSelect(SimplePvEntity, SelectEntity, RestoreEntity):
    """A choice that survives restarts (quantile, priority strategy)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: SimplePvCoordinator,
        setting: Setting,
        group: Group,
        options: list[str],
    ) -> None:
        """Offer the options."""
        super().__init__(coordinator, setting, group)
        self._setting = setting
        self._attr_options = options

    async def async_added_to_hass(self) -> None:
        """Restore the last choice."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        value = (
            last.state
            if last and last.state in self._attr_options
            else DEFAULT_SETTINGS[self._setting]
        )
        if value != self.coordinator.settings[self._setting]:
            await self.coordinator.async_set_setting(self._setting, value)

    @property
    def current_option(self) -> str:
        """Return the current choice."""
        return str(self.coordinator.settings[self._setting])

    async def async_select_option(self, option: str) -> None:
        """Change the choice."""
        await self.coordinator.async_set_setting(self._setting, option)
        self.async_write_ha_state()


class LoadModeSelect(LoadEntity, SelectEntity):
    """Manual: SimplePV only recommends. Auto: SimplePV switches the load."""

    def __init__(
        self, coordinator: SimplePvCoordinator, subentry: ConfigSubentry, key: str
    ) -> None:
        """Offer manual and auto."""
        super().__init__(coordinator, subentry, key)
        self._attr_options = list(LOAD_MODES)

    @property
    def current_option(self) -> str:
        """Return the load's mode."""
        return str(self.conf[CONF_LOAD_MODE])

    async def async_select_option(self, option: str) -> None:
        """Change the mode; manual leaves the switch as it is."""
        await self.async_set_conf(CONF_LOAD_MODE, option)
