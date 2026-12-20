"""Settings as number entities."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
    RestoreNumber,
)
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CONF_LOAD_MIN_PAUSE,
    CONF_LOAD_MIN_RUN,
    CONF_LOAD_PRIORITY,
    CONF_LOAD_RATED,
    CONF_LOAD_THRESHOLD,
    CONF_WIFI_PRESENCE,
    DOMAIN,
    ENTRY_SETTINGS,
    Group,
    Setting,
)
from .coordinator import SimplePvConfigEntry, SimplePvCoordinator
from .entity import LoadEntity, SimplePvEntity
from .surplus_control import load_subentries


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
        key=Setting.ARCHIVE_YEARS,
        setting=Setting.ARCHIVE_YEARS,
        group=Group.LEARNING,
        native_min_value=1,
        native_max_value=20,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.YEARS,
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
    *(
        SettingDescription(
            key=setting,
            setting=setting,
            group=Group.SURPLUS,
            native_min_value=minimum,
            native_max_value=maximum,
            native_step=step,
            native_unit_of_measurement=unit,
        )
        for setting, minimum, maximum, step, unit in (
            (Setting.SURPLUS_ON_BUFFER, 0, 5000, 10, UnitOfPower.WATT),
            (Setting.SURPLUS_ON_DELAY, 0, 60, 1, UnitOfTime.MINUTES),
            (Setting.SURPLUS_ON_INTERVAL, 0, 60, 1, UnitOfTime.MINUTES),
            (Setting.SURPLUS_SWITCH_INTERVAL, 1, 60, 1, UnitOfTime.MINUTES),
            (Setting.SURPLUS_DISCHARGE_LIMIT, 0, 5000, 10, UnitOfPower.WATT),
            (Setting.SURPLUS_DISCHARGE_DELAY, 0, 60, 1, UnitOfTime.MINUTES),
            (Setting.SURPLUS_IMPORT_LIMIT, 0, 5000, 10, UnitOfPower.WATT),
            (Setting.SURPLUS_IMPORT_DELAY, 0, 60, 1, UnitOfTime.MINUTES),
            (Setting.SURPLUS_LOW, 0, 5000, 10, UnitOfPower.WATT),
            (Setting.SURPLUS_LOW_DELAY, 0, 60, 1, UnitOfTime.MINUTES),
            (Setting.SURPLUS_SMART_DELAY, 0, 60, 1, UnitOfTime.MINUTES),
        )
    ),
)

# Settings of each surplus load, stored in its subentry
LOAD_NUMBERS: tuple[NumberEntityDescription, ...] = (
    NumberEntityDescription(
        key=CONF_LOAD_PRIORITY, native_min_value=1, native_max_value=99, native_step=1
    ),
    NumberEntityDescription(
        key=CONF_LOAD_RATED,
        native_min_value=0,
        native_max_value=50000,
        native_step=10,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    NumberEntityDescription(
        key=CONF_LOAD_THRESHOLD,
        native_min_value=0,
        native_max_value=5000,
        native_step=10,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    NumberEntityDescription(
        key=CONF_LOAD_MIN_RUN,
        native_min_value=0,
        native_max_value=240,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    NumberEntityDescription(
        key=CONF_LOAD_MIN_PAUSE,
        native_min_value=0,
        native_max_value=240,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.MINUTES,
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
    if coordinator.config.get(CONF_WIFI_PRESENCE):
        async_add_entities(
            [GuestsNumber(coordinator, "guests_confirmed", Group.LEARNING)]
        )
    for sid, subentry in load_subentries(entry).items():
        async_add_entities(
            (LoadNumber(coordinator, subentry, d) for d in LOAD_NUMBERS),
            config_subentry_id=sid,
        )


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


class LoadNumber(LoadEntity, NumberEntity):
    """A setting of one surplus load."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: SimplePvCoordinator,
        subentry: ConfigSubentry,
        description: NumberEntityDescription,
    ) -> None:
        """Bind the description."""
        super().__init__(coordinator, subentry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float:
        """Return the stored value (a learned rated power included)."""
        return float(self.conf[self.entity_description.key])

    async def async_set_native_value(self, value: float) -> None:
        """Store the value in the load's settings."""
        key = self.entity_description.key
        stored = int(value) if key == CONF_LOAD_PRIORITY else value
        await self.async_set_conf(key, stored)


class GuestsNumber(SimplePvEntity, NumberEntity):
    """Number of guests: shows the one in use, setting it confirms it.

    Without a confirmation it shows the estimate from the Wi-Fi devices. A
    confirmed number holds until it is changed or no guest device has been
    home for 12 hours (agreed 20 Dec 2026).
    """

    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = 30
    _attr_native_step = 1

    @property
    def native_value(self) -> float:
        """Return the number of guests in use."""
        return float(self.coordinator.learning.book.guests)

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return whether the user confirmed it and the estimate."""
        book = self.coordinator.learning.book
        return {"confirmed": book.confirmed is not None, "estimated": book.estimated}

    async def async_set_native_value(self, value: float) -> None:
        """Confirm the real number of guests."""
        await self.coordinator.learning.async_confirm_guests(int(value))
        self.coordinator.async_update_listeners()
