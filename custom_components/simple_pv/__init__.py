"""Simple PV: PV surplus control, battery forecast and appliance traffic light."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_sunset
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN, ENTRY_SETTINGS
from .coordinator import SimplePvConfigEntry, SimplePvCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD_URL = f"/{DOMAIN}/simple-pv-card.js"
# Third-party chart library (uPlot, MIT), loaded by the card on demand
VENDOR_URL = f"/{DOMAIN}/vendor"

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card and load it in every dashboard."""
    integration = await async_get_integration(hass, DOMAIN)
    frontend = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                CARD_URL, str(frontend / "simple-pv-card.js"), cache_headers=False
            ),
            StaticPathConfig(VENDOR_URL, str(frontend / "vendor"), cache_headers=True),
        ]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SimplePvConfigEntry) -> bool:
    """Set up Simple PV from a config entry."""
    coordinator = SimplePvCoordinator(hass, entry)
    await coordinator.learning.async_start()
    entry.async_on_unload(coordinator.learning.async_stop)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    shape = _shape(entry)

    @callback
    def _sunset() -> None:
        entry.async_create_background_task(
            hass, coordinator.async_sunset(), f"{DOMAIN} sunset"
        )

    entry.async_on_unload(async_track_sunset(hass, _sunset))
    entry.async_on_unload(
        entry.add_update_listener(lambda h, e: _async_updated(h, e, shape))
    )
    return True


def _shape(entry: SimplePvConfigEntry) -> tuple[object, ...]:
    """Return what needs a reload when it changes: sensors, loads, names.

    Values that entities change themselves (wizard settings, load settings)
    are left out, so changing them does not restart the integration.
    """
    config = {
        k: v
        for k, v in {**entry.data, **entry.options}.items()
        if k not in ENTRY_SETTINGS.values()
    }
    loads = {sid: sub.title for sid, sub in entry.subentries.items()}
    return (sorted(config.items()), sorted(loads.items()))


async def _async_updated(
    hass: HomeAssistant, entry: SimplePvConfigEntry, shape: tuple[object, ...]
) -> None:
    """Reload after "Configure" or a load was added, renamed or removed."""
    if _shape(entry) != shape:
        hass.config_entries.async_schedule_reload(entry.entry_id)
        return
    coordinator = entry.runtime_data
    coordinator.sync_entry_settings()
    await coordinator.async_request_refresh()


async def async_unload_entry(hass: HomeAssistant, entry: SimplePvConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
