"""Base commune des entités."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SwdeCoordinator
from .parser import WORKS_URL


class SwdeEntity(CoordinatorEntity[SwdeCoordinator]):
    """Une entité rattachée à un code postal."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SwdeCoordinator, key: str) -> None:
        """Nomme l'entité d'après sa clé de traduction."""
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.postcode}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.postcode)},
            entry_type=DeviceEntryType.SERVICE,
            manufacturer="SWDE",
            name=f"SWDE {coordinator.postcode}",
            configuration_url=f"{WORKS_URL}?text={coordinator.postcode}",
        )
