"""Incidents du réseau d'eau de la SWDE (Société wallonne des eaux)."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import SwdeConfigEntry, SwdeCoordinator, memory

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.EVENT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: SwdeConfigEntry) -> bool:
    """Lit une première fois le code postal, puis crée ses entités."""
    coordinator = SwdeCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SwdeConfigEntry) -> bool:
    """Retire les entités."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: SwdeConfigEntry) -> None:
    """Efface la mémoire des incidents avec le code postal."""
    await memory(hass, entry.entry_id).async_remove()
