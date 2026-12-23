"""Annonce des incidents nouveaux et résolus."""

from __future__ import annotations

from asyncio import Lock, sleep

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.start import async_at_started

from .const import EVENT_NEW, EVENT_RESOLVED
from .coordinator import SwdeConfigEntry, SwdeCoordinator
from .entity import SwdeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: SwdeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Crée l'entité événement."""
    async_add_entities([IncidentEvent(entry.runtime_data)])


class IncidentEvent(SwdeEntity, EventEntity):
    """Un événement par incident apparu ou disparu, avec tous ses détails."""

    _attr_event_types = [EVENT_NEW, EVENT_RESOLVED]

    def __init__(self, coordinator: SwdeCoordinator) -> None:
        """Prépare l'entité."""
        super().__init__(coordinator, "incident_change")
        self._lock = Lock()

    @property
    def available(self) -> bool:
        """Toujours disponible : une panne du site n'est pas un événement."""
        return True

    async def async_added_to_hass(self) -> None:
        """Attend que les automatisations soient prêtes avant la première annonce."""
        await super().async_added_to_hass()
        self.async_on_remove(async_at_started(self.hass, self._schedule))

    @callback
    def _handle_coordinator_update(self) -> None:
        if self.hass.is_running:
            self._schedule(self.hass)

    @callback
    def _schedule(self, hass: HomeAssistant) -> None:
        # Jamais tout de suite : l'entité doit d'abord avoir repris son état
        # d'avant, sans quoi la première annonce passerait pour lui.
        self.coordinator.config_entry.async_create_task(hass, self._announce(), eager_start=False)

    async def _announce(self) -> None:
        async with self._lock:
            while self.coordinator.changes:
                kind, incident = self.coordinator.changes.popleft()
                self._trigger_event(kind, incident)
                self.async_write_ha_state()
                # L'état est une date à la milliseconde : deux annonces du
                # même instant n'en feraient qu'une pour une automatisation.
                await sleep(0.01)
