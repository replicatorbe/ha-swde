"""Relire le site sans attendre."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SwdeConfigEntry, SwdeCoordinator
from .entity import SwdeEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: SwdeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Crée le bouton."""
    async_add_entities([RefreshButton(entry.runtime_data)])


class RefreshButton(SwdeEntity, ButtonEntity):
    """Demande une lecture immédiate."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SwdeCoordinator) -> None:
        """Prépare le bouton."""
        super().__init__(coordinator, "refresh")

    async def async_press(self) -> None:
        """Relit le site."""
        await self.coordinator.async_refresh_now()
