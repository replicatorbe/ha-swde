"""Lecture régulière d'un code postal, et mémoire des incidents déjà vus."""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import SwdeClient, SwdeError
from .const import (
    CONF_INTERVAL,
    CONF_POSTCODE,
    DEFAULT_INTERVAL,
    DETAIL_TTL,
    DOMAIN,
    EVENT_NEW,
    EVENT_RESOLVED,
    MANUAL_DELAY,
    MAX_FAILURES,
    RETRY_DELAY,
)
from .parser import Incident, LayoutError, parse_active, parse_detail

_LOGGER = logging.getLogger(__name__)

type SwdeConfigEntry = ConfigEntry[SwdeCoordinator]


@dataclass(slots=True)
class SwdeData:
    """Ce que la dernière lecture a appris."""

    incidents: list[Incident] = field(default_factory=list)
    checked_at: datetime | None = None
    error: str | None = None
    error_since: datetime | None = None


def memory(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Les incidents déjà annoncés, gardés d'un démarrage à l'autre."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


class SwdeCoordinator(DataUpdateCoordinator[SwdeData]):
    """Une lecture commune à toutes les entités d'un code postal."""

    config_entry: SwdeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SwdeConfigEntry) -> None:
        """Prépare la lecture du code postal de cette entrée."""
        self.postcode: str = entry.data[CONF_POSTCODE]
        self._interval = timedelta(minutes=entry.options.get(CONF_INTERVAL, DEFAULT_INTERVAL))
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=f"SWDE {self.postcode}", update_interval=self._interval
        )
        self._client = SwdeClient(async_get_clientsession(hass))
        self._store = memory(hass, entry.entry_id)
        self._seen: dict[int, dict[str, Any]] | None = None
        self._details: dict[str, tuple[datetime, Incident]] = {}
        self._failures = 0
        self._attempted_at: datetime | None = None
        # Annonces en attente de l'entité « événement ».
        self.changes: deque[tuple[str, dict[str, Any]]] = deque(maxlen=50)

    @property
    def reliable(self) -> bool:
        """Faux quand le site est muet depuis trop longtemps pour croire l'état connu."""
        return self.last_update_success and self._failures < MAX_FAILURES

    async def _async_setup(self) -> None:
        if (stored := await self._store.async_load()) is not None:
            self._seen = {int(key): value for key, value in stored["seen"].items()}

    async def async_refresh_now(self) -> None:
        """Lecture demandée à la main, sans marteler le site."""
        if self._attempted_at and dt_util.utcnow() - self._attempted_at < MANUAL_DELAY:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="too_soon")
        await self.async_refresh()
        if self.data.error:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="read_failed",
                translation_placeholders={"error": self.data.error},
            )

    async def _async_update_data(self) -> SwdeData:
        self._attempted_at = now = dt_util.utcnow()
        try:
            html = await self._client.search(self.postcode)
            active = await self.hass.async_add_executor_job(parse_active, html)
        except (SwdeError, LayoutError) as err:
            return self._failed(str(err), now)

        incidents, complete = [], True
        for listed in active:
            detailed = await self._detailed(listed, now)
            complete = complete and detailed is not None and detailed.id is not None
            incidents.append(detailed or listed)
        self._details = {key: value for key, value in self._details.items() if key in {i.url for i in incidents}}
        # Le plus récent d'abord ; l'adresse départage, pour un ordre stable.
        incidents.sort(key=lambda i: i.url)
        incidents.sort(key=lambda i: i.start.timestamp() if i.start else 0, reverse=True)

        await self._compare(incidents, complete)
        if self._failures >= MAX_FAILURES:
            _LOGGER.info("SWDE %s : lecture rétablie après %s échecs", self.postcode, self._failures)
        self._failures = 0
        self.update_interval = self._interval
        return SwdeData(incidents=incidents, checked_at=now)

    def _failed(self, message: str, now: datetime) -> SwdeData:
        """Un échec isolé garde l'état connu ; seul le troisième d'affilée est signalé."""
        if self.data is None:
            raise UpdateFailed(message)
        self._failures += 1
        self.update_interval = max(RETRY_DELAY, self._interval)
        level = logging.WARNING if self._failures == MAX_FAILURES else logging.DEBUG
        _LOGGER.log(level, "SWDE %s : lecture en échec (%s fois de suite) : %s", self.postcode, self._failures, message)
        return SwdeData(
            incidents=self.data.incidents,
            checked_at=self.data.checked_at,
            error=message,
            error_since=self.data.error_since or now,
        )

    async def _detailed(self, listed: Incident, now: datetime) -> Incident | None:
        known = self._details.get(listed.url)
        if known and now - known[0] < DETAIL_TTL:
            return known[1]
        try:
            html = await self._client.detail(listed)
            detailed = await self.hass.async_add_executor_job(parse_detail, html, listed)
        except (SwdeError, LayoutError) as err:
            _LOGGER.debug("SWDE %s : détail illisible, %s : %s", self.postcode, listed.url, err)
            return known[1] if known else None
        self._details[listed.url] = (now, detailed)
        return detailed

    async def _compare(self, incidents: list[Incident], complete: bool) -> None:
        """Relève les incidents apparus et disparus depuis la lecture précédente."""
        # Sans son détail, un incident n'est pas encore annoncé : il le sera
        # à la lecture suivante, avec sa fin prévue.
        current = {i.id: i.as_dict() for i in incidents if i.id is not None and i.url in self._details}
        if self._seen is None:
            # Première lecture : ce qui est déjà en cours n'est pas une nouvelle.
            self._seen = {i.id: i.as_dict() for i in incidents if i.id is not None}
            await self._save()
            return
        before = dict(self._seen)
        new = [data for key, data in current.items() if key not in before]
        # Un incident mal lu est peut-être l'un de ceux qu'on croit disparus.
        gone = [key for key in before if key not in current] if complete else []
        self._seen = {key: data for key, data in (before | current).items() if key not in gone}
        if self._seen != before:
            await self._save()
        self.changes.extend((EVENT_NEW, data) for data in new)
        self.changes.extend((EVENT_RESOLVED, before[key]) for key in gone)

    async def _save(self) -> None:
        await self._store.async_save({"seen": {str(key): value for key, value in (self._seen or {}).items()}})
