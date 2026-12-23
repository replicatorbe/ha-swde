"""Accès à swde.be."""

from __future__ import annotations

import asyncio
from urllib.parse import urlsplit

import aiohttp

from .const import PROJECT, VERSION
from .parser import BASE_URL, INCIDENT_PATH, WORKS_URL, Incident

HEADERS = {
    "User-Agent": f"ha-swde/{VERSION} (+{PROJECT})",
    "Accept": "text/html",
    "Accept-Language": "fr-BE,fr;q=0.9",
}
# Le site met parfois plus de dix secondes à répondre.
TIMEOUT = aiohttp.ClientTimeout(total=20)


class SwdeError(Exception):
    """swde.be n'a pas répondu correctement."""


class SwdeClient:
    """Télécharge les pages publiques des incidents."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Garde la session web de Home Assistant."""
        self._session = session

    async def search(self, postcode: str) -> str:
        """La page de recherche d'un code postal."""
        return await self._get(f"{WORKS_URL}?text={postcode}")

    async def detail(self, incident: Incident) -> str:
        """La page d'un incident."""
        path = urlsplit(incident.url).path
        if not path.startswith(INCIDENT_PATH):
            raise SwdeError(f"adresse inattendue : {path}")
        return await self._get(BASE_URL + path)

    async def _get(self, url: str) -> str:
        """Une panne de réseau est souvent passagère : un second essai suit aussitôt."""
        for last in (False, True):
            try:
                async with self._session.get(url, headers=HEADERS, timeout=TIMEOUT) as response:
                    if response.status != 200:
                        raise SwdeError(f"réponse HTTP {response.status}")
                    return await response.text()
            except (aiohttp.ClientError, TimeoutError) as err:
                if last:
                    raise SwdeError(str(err) or "délai dépassé") from err
                await asyncio.sleep(0)
        raise AssertionError  # la boucle rend ou lève toujours
