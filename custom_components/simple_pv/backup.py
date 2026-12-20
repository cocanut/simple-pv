"""Backup platform: the learning archive is complete in every backup.

While Home Assistant copies /config, SimplePV keeps new archive entries in
memory and writes them afterwards, so the file in the backup is consistent
and nothing is lost.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant

from .const import DOMAIN

if TYPE_CHECKING:
    from .archive import LearningArchive


def _archives(hass: HomeAssistant) -> list[LearningArchive]:
    return [
        entry.runtime_data.learning
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
    ]


async def async_pre_backup(hass: HomeAssistant) -> None:
    """Pause writing to the archive."""
    for archive in _archives(hass):
        await archive.async_pause()


async def async_post_backup(hass: HomeAssistant) -> None:
    """Write what waited during the backup."""
    for archive in _archives(hass):
        await archive.async_resume()
