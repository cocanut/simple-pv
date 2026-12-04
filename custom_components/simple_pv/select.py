"""Settings as select entities."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DEFAULT_SETTINGS, Group, Setting
from .coordinator import SimplePvConfigEntry, SimplePvCoordinator
from .core.models import Quantile
from .entity import SimplePvEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SimplePvConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the setting selects."""
    async_add_entities([QuantileSelect(entry.runtime_data, Setting.CONTROL_QUANTILE)])


class QuantileSelect(SimplePvEntity, SelectEntity, RestoreEntity):
    """Which forecast the reserve for the surplus control uses."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SimplePvCoordinator, key: str) -> None:
        """Offer the three quantiles."""
        super().__init__(coordinator, key, Group.FORECAST)
        self._attr_options = [q.value for q in Quantile]

    async def async_added_to_hass(self) -> None:
        """Restore the last choice."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        value = (
            last.state
            if last and last.state in self._attr_options
            else DEFAULT_SETTINGS[Setting.CONTROL_QUANTILE]
        )
        if value != self.coordinator.settings[Setting.CONTROL_QUANTILE]:
            await self.coordinator.async_set_setting(Setting.CONTROL_QUANTILE, value)

    @property
    def current_option(self) -> str:
        """Return the chosen quantile."""
        return str(self.coordinator.settings[Setting.CONTROL_QUANTILE])

    async def async_select_option(self, option: str) -> None:
        """Change the quantile."""
        await self.coordinator.async_set_setting(Setting.CONTROL_QUANTILE, option)
