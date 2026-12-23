"""Nombre d'incidents, et détail du plus récent."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import MAX_LENGTH_STATE_STATE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SwdeConfigEntry, SwdeCoordinator
from .entity import SwdeEntity
from .parser import Incident

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class LatestDescription(SensorEntityDescription):
    """Une information de l'incident le plus récent."""

    value: Callable[[Incident], str | datetime | None]


LATEST = (
    LatestDescription(key="latest_incident", value=lambda i: i.title),
    LatestDescription(key="disturbance", value=lambda i: ", ".join(i.disturbances)),
    LatestDescription(key="start", device_class=SensorDeviceClass.TIMESTAMP, value=lambda i: i.start),
    LatestDescription(key="expected_end", device_class=SensorDeviceClass.TIMESTAMP, value=lambda i: i.end),
    LatestDescription(key="localities", value=lambda i: ", ".join(i.localities)),
    LatestDescription(key="streets", value=lambda i: ", ".join(i.streets)),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: SwdeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Crée les capteurs."""
    coordinator = entry.runtime_data
    async_add_entities(
        [CountSensor(coordinator), LastCheckSensor(coordinator), *(LatestSensor(coordinator, d) for d in LATEST)]
    )


class CountSensor(SwdeEntity, SensorEntity):
    """Nombre d'incidents en cours, avec la liste complète en attribut."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"incidents"})

    def __init__(self, coordinator: SwdeCoordinator) -> None:
        """Prépare le compteur."""
        super().__init__(coordinator, "incidents")

    @property
    def available(self) -> bool:
        """Indisponible quand le site est muet depuis trop longtemps."""
        return self.coordinator.reliable

    @property
    def native_value(self) -> int:
        """Le nombre d'incidents."""
        return len(self.coordinator.data.incidents)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Tous les incidents, le plus récent d'abord."""
        return {"incidents": [incident.as_dict() for incident in self.coordinator.data.incidents]}


class LatestSensor(SwdeEntity, SensorEntity):
    """Une information de l'incident le plus récent."""

    entity_description: LatestDescription

    def __init__(self, coordinator: SwdeCoordinator, description: LatestDescription) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Indisponible quand le site est muet depuis trop longtemps."""
        return self.coordinator.reliable

    @property
    def native_value(self) -> str | datetime | None:
        """La valeur, ou rien sans incident."""
        if not self.coordinator.data.incidents:
            return None
        value = self.entity_description.value(self.coordinator.data.incidents[0])
        if isinstance(value, str) and len(value) > MAX_LENGTH_STATE_STATE:
            return value[: MAX_LENGTH_STATE_STATE - 1] + "…"
        return value or None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Le lien et le résumé accompagnent le titre."""
        if self.entity_description.key != "latest_incident" or not self.coordinator.data.incidents:
            return None
        incident = self.coordinator.data.incidents[0]
        return {"url": incident.url, "summary": incident.summary}


class LastCheckSensor(SwdeEntity, SensorEntity):
    """Date de la dernière lecture réussie."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SwdeCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "last_check")

    @property
    def native_value(self) -> datetime | None:
        """La date de lecture."""
        return self.coordinator.data.checked_at
