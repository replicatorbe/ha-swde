"""Incident en cours, et erreur de lecture du site."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SwdeConfigEntry, SwdeCoordinator
from .entity import SwdeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: SwdeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Crée les deux capteurs."""
    async_add_entities([IncidentSensor(entry.runtime_data), ReadErrorSensor(entry.runtime_data)])


class IncidentSensor(SwdeEntity, BinarySensorEntity):
    """Allumé dès qu'un incident est en cours."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: SwdeCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "incident")

    @property
    def available(self) -> bool:
        """Indisponible quand le site est muet depuis trop longtemps."""
        return self.coordinator.reliable

    @property
    def is_on(self) -> bool:
        """Au moins un incident."""
        return bool(self.coordinator.data.incidents)


class ReadErrorSensor(SwdeEntity, BinarySensorEntity):
    """Allumé tant que la dernière lecture du site a échoué."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SwdeCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "read_error")

    @property
    def is_on(self) -> bool:
        """La dernière lecture a échoué."""
        return self.coordinator.data.error is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La cause, et depuis quand."""
        return {"message": self.coordinator.data.error, "since": self.coordinator.data.error_since}
