"""Settings as number entities."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberEntityDescription,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, ENTRY_SETTINGS, Group, Setting
from .coordinator import SimplePvConfigEntry, SimplePvCoordinator
from .entity import SimplePvEntity


@dataclass(frozen=True, kw_only=True)
class SettingDescription(NumberEntityDescription):
    """Number entity bound to a setting."""

    setting: Setting
    group: Group


NUMBERS: tuple[SettingDescription, ...] = (
    SettingDescription(
        key=Setting.CAPACITY,
        setting=Setting.CAPACITY,
        group=Group.BATTERY,
        native_min_value=0.5,
        native_max_value=200,
        native_step=0.01,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    SettingDescription(
        key=Setting.LOAD_FACTOR,
        setting=Setting.LOAD_FACTOR,
        group=Group.FORECAST,
        native_min_value=0.5,
        native_max_value=2.0,
        native_step=0.05,
    ),
    SettingDescription(
        key=Setting.RESERVE_BUFFER,
        setting=Setting.RESERVE_BUFFER,
        group=Group.FORECAST,
        native_min_value=0,
        native_max_value=10,
        native_step=0.1,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    SettingDescription(
        key=Setting.RESERVE_HYSTERESIS,
        setting=Setting.RESERVE_HYSTERESIS,
        group=Group.FORECAST,
        native_min_value=0,
        native_max_value=10,
        native_step=0.1,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    SettingDescription(
        key=Setting.FULL_SOC,
        setting=Setting.FULL_SOC,
        group=Group.FORECAST,
        native_min_value=80,
        native_max_value=100,
        native_step=1,
        native_unit_of_measurement=PERCENTAGE,
    ),
    SettingDescription(
        key=Setting.FALLBACK_LOAD,
        setting=Setting.FALLBACK_LOAD,
        group=Group.FORECAST,
        native_min_value=0,
        native_max_value=10000,
        native_step=10,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    SettingDescription(
        key=Setting.CURVE_FACTOR_P10,
        setting=Setting.CURVE_FACTOR_P10,
        group=Group.FORECAST,
        native_min_value=0.5,
        native_max_value=2.0,
        native_step=0.05,
    ),
    SettingDescription(
        key=Setting.CURVE_FACTOR_P50,
        setting=Setting.CURVE_FACTOR_P50,
        group=Group.FORECAST,
        native_min_value=0.5,
        native_max_value=2.0,
        native_step=0.05,
    ),
    SettingDescription(
        key=Setting.CURVE_FACTOR_P90,
        setting=Setting.CURVE_FACTOR_P90,
        group=Group.FORECAST,
        native_min_value=0.5,
        native_max_value=2.0,
        native_step=0.05,
    ),
    SettingDescription(
        key=Setting.CHARGE_EFFICIENCY,
        setting=Setting.CHARGE_EFFICIENCY,
        group=Group.BATTERY,
        native_min_value=50,
        native_max_value=100,
        native_step=1,
        native_unit_of_measurement=PERCENTAGE,
    ),
    SettingDescription(
        key=Setting.DISCHARGE_EFFICIENCY,
        setting=Setting.DISCHARGE_EFFICIENCY,
        group=Group.BATTERY,
        native_min_value=50,
        native_max_value=100,
        native_step=1,
        native_unit_of_measurement=PERCENTAGE,
    ),
    SettingDescription(
        key=Setting.MAX_CHARGE_POWER,
        setting=Setting.MAX_CHARGE_POWER,
        group=Group.BATTERY,
        native_min_value=0.1,
        native_max_value=50,
        native_step=0.1,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
    ),
    SettingDescription(
        key=Setting.MAX_DISCHARGE_POWER,
        setting=Setting.MAX_DISCHARGE_POWER,
        group=Group.BATTERY,
        native_min_value=0.1,
        native_max_value=50,
        native_step=0.1,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
    ),
    SettingDescription(
        key=Setting.MIN_SOC,
        setting=Setting.MIN_SOC,
        group=Group.BATTERY,
        native_min_value=0,
        native_max_value=50,
        native_step=1,
        native_unit_of_measurement=PERCENTAGE,
    ),
    SettingDescription(
        key=Setting.PV_MAX_POWER,
        setting=Setting.PV_MAX_POWER,
        group=Group.FORECAST,
        native_min_value=0.1,
        native_max_value=200,
        native_step=0.1,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
    ),
    SettingDescription(
        key=Setting.EMPTY_SOC,
        setting=Setting.EMPTY_SOC,
        group=Group.BATTERY,
        native_min_value=0,
        native_max_value=50,
        native_step=1,
        native_unit_of_measurement=PERCENTAGE,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SimplePvConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the setting numbers."""
    coordinator = entry.runtime_data
    async_add_entities(SettingNumber(coordinator, d) for d in NUMBERS)


class SettingNumber(SimplePvEntity, RestoreNumber):
    """A setting that survives restarts."""

    entity_description: SettingDescription
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(
        self, coordinator: SimplePvCoordinator, description: SettingDescription
    ) -> None:
        """Bind the description."""
        super().__init__(coordinator, description.key, description.group)
        self.entity_description = description

    async def async_added_to_hass(self) -> None:
        """Restore the last value and hand it to the coordinator.

        Wizard settings are not restored: the config entry holds them.
        """
        await super().async_added_to_hass()
        setting = self.entity_description.setting
        if setting in ENTRY_SETTINGS:
            return
        last = await self.async_get_last_number_data()
        if last is None or last.native_value is None:
            return
        value = last.native_value
        if value != self.coordinator.settings[setting]:
            await self.coordinator.async_set_setting(setting, value)

    @property
    def native_value(self) -> float:
        """Return the current setting."""
        return float(self.coordinator.settings[self.entity_description.setting])

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting.

        The discharge limit stays at or below the emergency discharge limit.
        """
        setting = self.entity_description.setting
        settings = {**self.coordinator.settings, setting: value}
        if float(settings[Setting.EMPTY_SOC]) > float(settings[Setting.MIN_SOC]):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="empty_above_reserve"
            )
        await self.coordinator.async_set_setting(setting, value)
        self.async_write_ha_state()
